#!/usr/bin/env python3
"""Збирає свіжі промо-акції бірж і пише data/promos.json для сторінки «Промки».

Запуск:  python3 scripts/promos/parser.py            (з кореня репозиторію)
Опції:   --only Binance,Bybit   — лише вибрані біржі (для налагодження)
         --dry                  — нічого не записувати, лише вивести підсумок
"""
import argparse
import json
import os
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from geo import extract_geo  # noqa: E402


def ua_geo(g, ua_channel):
    """Пост з офіційного українського каналу біржі: акція для України, якщо умови прямо не кажуть інакше."""
    if ua_channel and g.get("ua") != "no":
        g = dict(g, ua="yes", note="Акція з офіційного українського каналу біржі.")
    return g
from sources import SOURCES, SOURCE_LINKS, load_prices, price_of  # noqa: E402
from textutil import (TYPE_UK, classify, extract_period, extract_prize,  # noqa: E402
                      extract_apr, fmt_apr, work_level, no_deposit, extract_min_cost, extract_winners, extract_per_user, extract_payouts, extract_prize_raw, fmt_usd, first_sentence, looks_like_promo, summary_uk, clean)

UTC = timezone.utc
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "promos.json")
CACHE = os.path.join(ROOT, "data", "promos-cache.json")
CAL = os.path.join(ROOT, "data", "calendar.json")
MANUAL = os.path.join(ROOT, "data", "promos-manual.json")
# поля ручного запису, які замінюють автоматично визначені
MANUAL_OVERRIDES = ("prize", "prize_usd", "summary", "excerpt", "type_uk", "free")
CAL_PAST_DAYS = 14
CAL_FUTURE_DAYS = 90

MAX_DETAILS_PER_RUN = 80      # скільки нових сторінок оголошень завантажувати за раз
KEEP_NO_DEADLINE_DAYS = 10    # акції без знайденого дедлайну показуємо стільки днів від публікації
KEEP_TG_DAYS = 7              # пости з Telegram без дедлайну
KEEP_REWARDS_DAYS = 7         # «нагороди нараховано»
MAX_AGE_DAYS = 120            # старіші за це не показуємо взагалі


def iso(dt):
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


def parse_iso(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC) if s else None


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


EVENT_KINDS = ("start", "end", "payout", "winners")


def load_manual(now):
    """Ручні записи: {id, exchange, title, url, published, start, end, type, text, override{...}}."""
    out = []
    for m in load(MANUAL, {"items": []}).get("items", []):
        try:
            out.append(dict(
                id=m["id"], exchange=m["exchange"], title=m["title"], url=m["url"],
                published=parse_iso(m.get("published")) or now,
                start=parse_iso(m.get("start")), end=parse_iso(m.get("end")),
                text=m.get("text", ""), desc=m.get("desc"), image=m.get("image"),
                force_type=m.get("type"), curated=True, no_detail=True, via="official",
                override=m.get("override") or {}))
        except Exception as e:  # noqa: BLE001
            print(f"[warn] ручна акція {m.get('id')}: {e}")
    return out


def build_events(items, now, prev_events, failed):
    """Події календаря: старт і фінал акцій, нарахування нагород, оголошення переможців."""
    lo, hi = now - timedelta(days=CAL_PAST_DAYS), now + timedelta(days=CAL_FUTURE_DAYS)
    ev = []

    def add(it, kind, at, approx=False):
        dt = parse_iso(at)
        if not dt or not (lo <= dt <= hi):
            return
        ev.append({"id": f"{it['id']}:{kind}", "promo": it["id"], "exchange": it["exchange"], "kind": kind,
                   "at": at, "approx": approx, "title": it["title"], "type": it["type"],
                   "prize": it.get("prize"), "prize_usd_fmt": it.get("prize_usd_fmt"), "url": it["url"]})

    for it in items:
        if it["type"] == "rewards":
            add(it, "winners", it["published"])
            continue
        pub = parse_iso(it["published"])
        st = parse_iso(it.get("start"))
        # старт показуємо, лише якщо він не збігається з публікацією «вже йде»
        if st and st > pub - timedelta(hours=1):
            add(it, "start", it["start"])
        add(it, "end", it.get("deadline"))
        if it.get("payout"):
            add(it, "payout", it["payout"], it.get("payout_approx", False))
        if it.get("winners"):
            add(it, "winners", it["winners"])
    seen = {e["id"] for e in ev}
    # біржі, які зараз не відповіли, — залишаємо їхні старі події;
    # а майбутні виплати й переможців тримаємо, навіть якщо акція вже зникла зі списку біржі
    ev += [e for e in prev_events if e["id"] not in seen and lo <= parse_iso(e["at"]) <= hi and
           (e["exchange"] in failed or (e["kind"] in ("payout", "winners") and parse_iso(e["at"]) >= now))]
    ev.sort(key=lambda e: (e["at"], EVENT_KINDS.index(e["kind"])))
    return ev


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()
    only = {x.strip().lower() for x in args.only.split(",") if x.strip()}

    now = datetime.now(UTC)
    prev = load(OUT, {"items": [], "sources": {}})
    cache = load(CACHE, {})
    prev_by_ex = {}
    for it in prev.get("items", []):
        prev_by_ex.setdefault(it["exchange"], []).append(it)

    raw, status = [], {}
    for name, (fetch, _) in SOURCES.items():
        if only and name.lower() not in only:
            status[name] = prev.get("sources", {}).get(name, {})
            continue
        try:
            got = fetch()
            raw += got
            status[name] = {"ok": True, "count": len(got), "checked": iso(now), "link": SOURCE_LINKS[name]}
            print(f"[ok]   {name}: {len(got)} записів")
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            old = prev.get("sources", {}).get(name, {})
            status[name] = {"ok": False, "error": str(e)[:200], "checked": iso(now),
                            "last_ok": old.get("checked") if old.get("ok") else old.get("last_ok"),
                            "link": SOURCE_LINKS[name]}
            print(f"[fail] {name}: {e}")

    # ---- ручні акції (data/promos-manual.json): кампанії бірж, яких немає в оголошеннях
    manual = load_manual(now)
    if manual:
        print(f"[ok]   ручні акції: {len(manual)}")
    raw = manual + raw  # ручні йдуть першими, щоб перемогти автоматичний дубль з тим самим id

    import xsource
    xsource.save()
    xst = xsource._state or {}

    # «накопичувальні» джерела (Gate) і біржі, що впали, — беремо попередні записи
    keep_prev = {n for n, s in status.items() if not s.get("ok")} | {"Gate"}
    seen = {r["id"] for r in raw}
    carried = [p for n in keep_prev for p in prev_by_ex.get(n, []) if p["id"] not in seen]

    # ---- дедуплікація і фільтр «це взагалі акція?»
    uniq = {}
    for r in raw:
        if r["id"] in uniq:
            continue
        if not r.get("curated") and not looks_like_promo(r["title"], r.get("text", "")):
            continue
        uniq[r["id"]] = r
    items = list(uniq.values())

    # ---- повний текст для пошуку дедлайну (з кешем)
    need = []
    for r in items:
        c = cache.get(r["id"])
        if c and (c.get("text") or c.get("tried") or not SOURCES[r["exchange"]][1]):
            r.setdefault("text", c.get("text", ""))
            continue
        if r.get("text") or r.get("no_detail"):
            continue
        detail = SOURCES[r["exchange"]][1]
        if detail:
            need.append((r, detail))
    need.sort(key=lambda x: x[0]["published"], reverse=True)
    need = need[:MAX_DETAILS_PER_RUN]

    def load_detail(pair):
        r, fn = pair
        try:
            r["text"] = fn(r) or ""
            r["_fetched"] = True
        except Exception as e:  # noqa: BLE001
            print(f"  деталі {r['id']}: {e}")
            r["text"] = ""
            r["_detail_failed"] = True

    with ThreadPoolExecutor(6) as ex:
        list(ex.map(load_detail, need))
    print(f"Завантажено деталей: {len(need)}")

    # ---- ціни токенів для «≈ $»
    books = load_prices()

    def usd_of(raw, exchange):
        if not raw or raw[1] == "$":
            return None
        p = price_of(raw[1], books, prefer=exchange)
        if not p:
            return None
        return round(raw[0] * p[0], 2)

    # ---- нормалізація
    act_dates = load(os.path.join(os.path.dirname(OUT), "activity-dates.json"), {})
    out = []
    for r in items:
        if r.get("sticky_pub") and r["id"] in cache and cache[r["id"]].get("seen"):
            r["published"] = parse_iso(cache[r["id"]]["seen"])
        if r.get("activity_slug") and r["activity_slug"] in act_dates:
            ad = act_dates[r["activity_slug"]]
            fix = lambda v: v.replace("+00:00", "Z") if v else v
            r["start"], r["end"] = parse_iso(fix(ad.get("start"))), parse_iso(fix(ad.get("end")))
            if ad.get("title") and ad["title"].lower() not in r["title"].lower():
                r["text"] = (ad["title"] + ". " + (r.get("text") or "")).strip()
        text = r.get("text") or ""
        start, end = r.get("start"), r.get("end")
        if not end and text:
            s2, e2 = extract_period(text, r["published"])
            start = start or s2
            end = e2
        kind = r.get("force_type") or classify(r["title"], text)
        pays = extract_payouts(text, end, r["published"])
        payout = next(((dt, ap) for k, dt, ap in pays if k == "payout" and (not end or abs((dt - end).total_seconds()) > 3600)), None)
        winners = next(((dt, ap) for k, dt, ap in pays if k == "winners"), None)
        prize = extract_prize(r["title"], text)
        prize_raw = extract_prize_raw(r["title"], text)
        prize_usd = usd_of(prize_raw, r["exchange"])
        desc = r.get("desc") or first_sentence(text, r["title"])
        if desc and clean(desc).lower() == clean(r["title"]).lower():
            desc = first_sentence(text, r["title"]) if text else ""
        if not r.get("_detail_failed"):
            cache[r["id"]] = {"text": text[:6000], "seen": cache.get(r["id"], {}).get("seen") or iso(now),
                              "tried": bool(cache.get(r["id"], {}).get("tried") or r.get("_fetched"))}
        out.append({
            "id": r["id"],
            "exchange": r["exchange"],
            "title": clean(r["title"], 180),
            "type": kind,
            "type_uk": TYPE_UK[kind],
            "free": no_deposit(r["title"], text[:3000], kind),
            "min_cost": (lambda c: c and dict(c, usd=round(c["usd"], 2)))(extract_min_cost(r["title"], text)),
            "summary": summary_uk(kind, r["title"], text, prize),
            "excerpt": clean(desc, 240),
            "prize": prize,
            "prize_usd": prize_usd,
            "prize_usd_fmt": fmt_usd(prize_usd) if prize_usd and prize_raw[1] not in ("USDT", "USDC") else None,
            "start": iso(start),
            "deadline": iso(end),
            "published": iso(r["published"]),
            "url": r["url"],
            "geo": ua_geo(extract_geo(r["title"], text, r["url"]), r.get("ua_channel")),
            "ua_channel": bool(r.get("ua_channel")),
            "apr": (lambda a: dict(a, label=fmt_apr(a)) if a else None)(extract_apr(r["title"], text)),
            "payout": iso(payout[0]) if payout else None,
            "payout_approx": bool(payout and payout[1]),
            "winners": iso(winners[0]) if winners else None,
            "winners_count": extract_winners(text),
            "per_user": extract_per_user(r["title"], text),
            "via": r.get("via", "official"),
            "community": bool(r.get("community")),
            "activity_slug": r.get("activity_slug"),
            "image": r.get("image"),
            "first_seen": cache[r["id"]]["seen"] if r["id"] in cache else iso(now),
        })
        for k in MANUAL_OVERRIDES:
            if k in (r.get("override") or {}):
                out[-1][k] = r["override"][k]
    out += carried
    events = build_events(out, now, prev_events=load(CAL, {}).get("events", []),
                          failed={n for n, s in status.items() if not s.get("ok")})

    # ---- свіжість
    def fresh(it):
        pub = parse_iso(it["published"])
        dl = parse_iso(it.get("deadline"))
        if pub < now - timedelta(days=MAX_AGE_DAYS):
            return False
        if dl:
            return dl >= now
        if it["type"] == "rewards":
            return pub >= now - timedelta(days=KEEP_REWARDS_DAYS)
        days = KEEP_TG_DAYS if it.get("via") == "telegram" else KEEP_NO_DEADLINE_DAYS
        return pub >= now - timedelta(days=days)

    out = [it for it in out if fresh(it)]
    for it in out:
        it["work"] = work_level(it)
        if "free" not in it:
            it["free"] = no_deposit(it["title"], it.get("excerpt", ""), it["type"])
    for it in out:
        st, dl = parse_iso(it.get("start")), parse_iso(it.get("deadline"))
        it["status"] = ("upcoming" if st and st > now else
                        "ending" if dl and dl - now < timedelta(days=3) else "active")
    out.sort(key=lambda it: it["published"], reverse=True)

    # кеш: прибираємо записи, яких давно немає
    alive = {it["id"] for it in out} | set(uniq)
    cache = {k: v for k, v in cache.items()
             if k in alive or (parse_iso(v.get("seen")) or now) > now - timedelta(days=60)}

    data = {"generated": iso(now), "count": len(out), "sources": status, "items": out}

    by_ex = {}
    for it in out:
        by_ex[it["exchange"]] = by_ex.get(it["exchange"], 0) + 1
    with_dl = sum(1 for it in out if it.get("deadline"))
    print(f"Разом акцій: {len(out)} (з дедлайном: {with_dl}) → {by_ex}")

    if args.dry:
        for it in out[:40]:
            print(f"  {it['exchange']:8} {it['type']:11} {str(it['deadline'])[:16]:16} {it['prize'] or '':>14}  {it['title'][:80]}")
        return

    def strip_volatile(d):
        d = json.loads(json.dumps(d))
        d.pop("generated", None)
        for s in d.get("sources", {}).values():
            s.pop("checked", None)
        return d

    # маленький файл-«пульс»: коли парсер перевіряв біржі востаннє (для лічильника на сайті)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(os.path.join(os.path.dirname(OUT), "status.json"), "w", encoding="utf-8") as f:
        json.dump({"checked": iso(now), "every_min": 120, "count": len(out),
                   "ok": sum(1 for v in status.values() if v.get("ok")), "total": len(status),
                   "x_ok": xst.get("ok", 0), "x_total": xst.get("total", 0)}, f, ensure_ascii=False)

    prev_gen = parse_iso(prev.get("generated"))
    prev_cal = load(CAL, {}).get("events")
    if prev_cal == events and strip_volatile(data) == strip_volatile(prev) and prev_gen and now - prev_gen < timedelta(hours=6):
        print("Змін немає.")
        return
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(CAL, "w", encoding="utf-8") as f:
        json.dump({"generated": iso(now), "count": len(events), "events": events}, f, ensure_ascii=False, indent=1)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, separators=(",", ":"))
    print("Записано", OUT)


if __name__ == "__main__":
    main()
