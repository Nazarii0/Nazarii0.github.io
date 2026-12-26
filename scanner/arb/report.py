"""Скільки вийшло б, якби заходити в кожну вилку: рахує за data/history.csv.

Запуск на сервері: docker compose exec arb python -m arb.report [ставка на вилку] [банк]
Файл самостійний (лише стандартна бібліотека), тож його можна запустити й без оновлення сканера.
"""
from __future__ import annotations

import csv
import json
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

KYIV = ZoneInfo("Europe/Kyiv")
GAME = 3 * 3600          # скільки після початку матчу гроші ще зайняті
FIELDS = ["found", "lived_sec", "live", "sport", "match", "market", "profit", "suspicious", "legs", "start"]


def load(path: Path) -> list[dict]:
    """Закриті вилки. У старих рядків немає часу початку матчу: тоді start = 0."""
    out = []
    with path.open(newline="", encoding="utf-8") as f:
        for r in csv.reader(f):
            if len(r) < 9 or not r[0].isdigit():
                continue
            d = dict(zip(FIELDS, r))
            out.append({"found": int(d["found"]), "lived": int(d["lived_sec"]), "match": d["match"], "profit": float(d["profit"]),
                        "bad": d["suspicious"] == "1" or d["live"] == "1", "legs": d["legs"], "start": int(d.get("start") or 0)})
    return out


def alive(now: float) -> list[dict]:
    """Вилки, які діють просто зараз: в історії їх ще немає."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:8090/api/arbs", timeout=10) as r:
            arbs = json.load(r)["arbs"]
    except (OSError, ValueError, KeyError):
        return []
    return [{"found": a["seen"], "lived": int(now - a["seen"]), "match": f"{a['home']} - {a['away']}", "profit": a["profit"], "start": a["start"],
             "bad": a["suspicious"] or a["live"], "legs": "; ".join(f"{x['book']} {x['label']} {x['odds']}" for x in a["legs"])} for a in arbs]


def pick(rows: list[dict], since: float, until: float, wait: int) -> list[dict]:
    """По одній вилці на матч: перша, яка протрималася wait секунд. Якщо їх кілька одночасно, найвигідніша."""
    good = [r for r in rows if since <= r["found"] < until and r["lived"] >= wait and not r["bad"] and r["profit"] > 0]
    seen, out = set(), []
    for r in sorted(good, key=lambda r: (r["found"], -r["profit"])):
        if r["match"] not in seen:
            seen.add(r["match"])
            out.append(r)
    return out


def enter(picked: list[dict], stake: float, bank: float) -> list[dict]:
    """У які з них вистачило б грошей. Невідомий початок матчу: вважаємо, що гроші за цей час не повернулись."""
    busy, out = [], []
    for r in picked:
        busy = [t for t in busy if t > r["found"]]
        if (len(busy) + 1) * stake <= bank:
            busy.append(r["start"] + GAME if r["start"] else float("inf"))
            out.append(r)
    return out


def money(rows: list[dict], stake: float) -> str:
    return f"+{sum(r['profit'] for r in rows) * stake / 100:.0f} ₴"


def report(rows: list[dict], now: float, stake: float = 1000, bank: float = 5000) -> str:
    if not rows:
        return "Історія ще порожня."
    t = lambda x, f="%d.%m %H:%M": datetime.fromtimestamp(x, KYIV).strftime(f)
    midnight = datetime.fromtimestamp(now, KYIV).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    out = [f"Історія є з {t(min(r['found'] for r in rows))}, зараз {t(now)}. На вилку {stake:.0f} ₴, банк {bank:.0f} ₴."]
    for title, a, b in ((f"ВЧОРА, {t(midnight - 3600, '%d.%m')}", midnight - 86400, midnight), ("ОСТАННІ 24 ГОДИНИ", now - 86400, now + 1)):
        out.append(f"\n{title}")
        for wait in (60, 120, 300):
            p = pick(rows, a, b, wait)
            e = enter(p, stake, bank)
            out.append(f"  прожили від {wait // 60} хв: вилок {len(p)}, вистачило б грошей на {len(e)}: {money(e, stake)}  (якби банк був без меж: {money(p, stake)})")
    p = pick(rows, now - 86400, now + 1, 120)
    if p:
        out.append("\nВилки за 24 години, що прожили від 2 хв (* = вистачило б грошей):")
        e = enter(p, stake, bank)
        out += [f"  {'*' if r in e else ' '} {t(r['found'], '%H:%M')}  {r['profit']:.2f}%  {r['lived'] / 60:.0f} хв  {r['match']}  [{r['legs']}]" for r in p[:40]]
    return "\n".join(out)


if __name__ == "__main__":
    args = [float(x) for x in sys.argv[1:3]]
    moment, file = time.time(), Path("data/history.csv")
    print(report((load(file) if file.exists() else []) + alive(moment), moment, *args))
