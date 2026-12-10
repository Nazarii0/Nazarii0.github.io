"""Продажі токенів і токенізованих IPO прямо з майданчиків (без агрегаторів).

Усі джерела безкоштовні й без ключів, працюють із серверів GitHub:
  * Bitget  — офіційний API оголошень (api.bitget.com/api/v2/public/annoucements) + канал @Bitget_Announcements
  * Bybit   — сторінка announcements.bybit.com (JSON у __NEXT_DATA__) + канал @Bybit_Announcements
  * Gate    — офіційний WebSocket оголошень Gate (накопичуємо між запусками)
  * Kraken  — RSS блогу blog.kraken.com (Kraken Launch, xStocks IPO Access)
  * Telegram Wallet (Walt) — публічний канал @walt_news (IPO через xStocks)
  * перевірені вручну дані: data/ico-manual.json (результати алокації, ціни розміщення)

MEXC свідомо не підтримується і відкидається навіть якщо трапиться в тексті.
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts", "promos"))

from sources import http, jget, ms, telegram, detail_bitget, detail_bybit, fetch_gate  # noqa: E402
from textutil import html_to_text, clean, extract_period, find_dates  # noqa: E402

UTC = timezone.utc
NOW = datetime.now(UTC)
MANUAL = os.path.join(ROOT, "data", "ico-manual.json")

# заголовок оголошення про продаж (а не про лістинг, аірдроп чи ф'ючерси)
SALE_RX = re.compile(r"\bpre-?IPO\b|\bIPO\b|launchpad|token sale|public sale|\bIEO\b|\bICO\b|\bIDO\b|prime sale|IPO Prime|IPO Access|"
                     r"ByStarter|Gate Startup|\bStartup\b|Kraken Launch|\bLegion\b|presale|pre-sale|subscription (?:is )?(?:now )?(?:open|live)|"
                     r"allocation results?|subscribe to (?:the )?[A-Z]", re.I)
EXCL_RX = re.compile(r"launchpool|poolx|candy ?bomb|airdrop|x-?perp|perpetual|futures|pre-?market|delist|winners?\b|leverage|"
                     r"dual investment|simple earn|staking|savings|trading competition|quiz|giveaway|margin|copy trad|"
                     r"voucher|red packet|lucky draw|deposit (?:and|&) trade|share your|\bmexc\b|prediction|orbit|outcomes", re.I)
RESULT_RX = re.compile(r"allocation results?|final allocation|results? (?:of|for) (?:the )?.{0,40}(?:IPO|sale|subscription)|"
                       r"allocation (?:rate|ratio)|distribut(?:ed|ion) (?:of|has)", re.I)
# огляди й підсумки («look back at past IPOs», «recap») — не окремий продаж
RECAP_RX = re.compile(r"look back|recap|past IPOs|how far they rose|in review|weekly|digest|підсумк|огляд", re.I)
GENERIC = {"past", "the", "new", "our", "this", "next", "upcoming", "ipo", "ipos", "all", "top", "last", "more", "join"}
WINDOW_KW = re.compile(r"subscri|commit|sale|purchase|reserv|order|appl(?:y|ication)|deposit|registration|participat|window|period|round", re.I)


# ---------------------------------------------------------------- витяг полів із тексту
def _money(v):
    v = v.replace(",", "").strip()
    try:
        return float(v)
    except ValueError:
        return None


def sale_window(text, published):
    """(start, end) періоду підписки/продажу."""
    lines = [l for l in (text or "").split("\n") if l.strip()]
    for i, line in enumerate(lines[:300]):
        if not WINDOW_KW.search(line) or re.search(r"distribut|listing|trading (?:starts|opens)|refund|credited", line, re.I):
            continue
        chunk = line if len(line) > 25 else line + " " + " ".join(lines[i + 1:i + 3])
        ds = find_dates(chunk, published)
        if len(ds) >= 2 and ds[-1][0] > ds[0][0]:
            end = ds[-1][0] if ds[-1][1] else ds[-1][0] + timedelta(hours=23, minutes=59)
            return ds[0][0], end
    return extract_period(text, published)


def ticker_of(title, text=""):
    for rx in (r"\(\$?([A-Za-z][A-Za-z0-9]{1,11})\)", r"\$([A-Z][A-Z0-9]{1,10})\b", r"\b(r[A-Z]{2,8}|[A-Z]{2,8}x)\b"):
        m = re.search(rx, title) or re.search(rx, (text or "")[:600])
        if m and m.group(1).upper() not in {"UTC", "USDT", "USDC", "USD", "VIP", "IPO", "KYC", "BTC", "ETH"}:
            return m.group(1)
    return None


def name_of(title, ticker):
    t = re.sub(r"^\W+|【[^】]*】|\[[^\]]*\]", "", title).strip()
    m = re.search(r"([A-Z][\w.&'-]+(?: [A-Z][\w.&'-]+){0,2})\s+(?:Pre-?)?IPO\b", t)
    if m and m.group(1).lower() not in ("bitget", "bybit", "gate", "kraken", "the", "join", "new", "xstocks"):
        return m.group(1)
    if ticker:
        m = re.search(r"([A-Z][\w.&'-]+(?: [A-Z][\w.&'-]+){0,2})\s*\(\$?" + re.escape(ticker) + r"\)", t)
        if m:
            return re.sub(r"^(?:Bitget|Bybit|Gate|Kraken|Launchpad|Startup|Introducing|Join|Subscribe to|New)\s+", "", m.group(1))
    return clean(re.sub(r"(?i)^(bitget|bybit|gate|kraken|walt)\s*[:|-]?\s*", "", t), 48)


def price_of(text):
    m = re.search(r"(?:IPO|offering|sale|subscription|token|issue|unit|share|final)\s*price[^\d$\n]{0,30}\$?\s*([\d,]*\.?\d+)\s*(USDT|USDC|USD)?", text or "", re.I)
    if not m:
        return None, None
    v = _money(m.group(1))
    return (f"${v:g}" if v else None), v


def alloc_of(text):
    m = re.search(r"allocation (?:rate|ratio|percentage)[^\d\n]{0,40}([\d.]+)\s?%", text or "", re.I) or \
        re.search(r"([\d.]+)\s?% (?:allocation|of (?:your|the) (?:subscription|order|commitment)s? (?:was|were|has been) (?:filled|allocated))", text or "", re.I)
    return (m.group(1) + "%") if m else None


def goal_of(text):
    m = re.search(r"(?:total|hard cap|pool|sale amount|subscription cap|cap)[^$\d\n]{0,30}\$?\s?([\d,]+(?:\.\d+)?)\s?(M|million|K|B)?\s*(USDT|USDC|USD)", text or "", re.I)
    if not m:
        return None
    v = _money(m.group(1)) or 0
    v *= {"m": 1e6, "million": 1e6, "k": 1e3, "b": 1e9}.get((m.group(2) or "").lower(), 1)
    return f"${v / 1e6:g} M" if v >= 1e6 else f"${v:,.0f}"


def status_of(start, end, published):
    if end and end < NOW:
        return "ended"
    if start and start > NOW:
        return "upcoming"
    if start or end:
        return "active"
    return None


def make_item(platform, sale_name, title, text, url, published, limits_fn, access_fn, kind_fn):
    full = (title + "\n" + (text or ""))
    start, end = sale_window(text, published)
    is_result = bool(RESULT_RX.search(title))
    if is_result and not end:
        end = published
    if RECAP_RX.search(title + " " + (text or "")[:300]) and not is_result:
        return None
    st = status_of(start, end, published)
    if not st:
        return None
    tk = ticker_of(title, text)
    kind = kind_fn(title + " " + sale_name)
    price, price_usd = price_of(full)
    lo, hi = limits_fn(full)
    nm = name_of(title, tk)
    if not nm or nm.lower() in GENERIC or len(nm) < 2:
        return None
    return {
        "id": re.sub(r"\W+", "-", f"{platform}-{tk or name_of(title, tk)}").lower().strip("-"),
        "name": name_of(title, tk), "ticker": (tk[1:] if tk and kind == "IPO" and re.match(r"r[A-Z]", tk) else tk),
        "logo": None, "category": "Токенізоване IPO" if kind == "IPO" else "",
        "sale": sale_name, "kind": kind, "platform": sale_name, "status": st,
        "when_txt": "", "start": start.isoformat(timespec="minutes") if start else None,
        "end": end.isoformat(timespec="minutes") if end else None,
        "price": price, "price_usd": price_usd, "goal": goal_of(full), "raised": None, "goal_usd": None,
        "tokens": None, "tokens_pct": None, "valuation": None, "fdv": None, "mcap": None, "roi": None, "chain": None,
        "vesting": None, "tge": None, "tge_status": None, "listing": {"date": None, "q": None, "state": None, "where": None},
        "currency": (re.search(r"\b(USDT|USDC)\b", full) or [None, None])[1], "min": lo, "max": hi, "access": access_fn(full),
        "funding": None, "investors": [], "desc": clean(text, 600) or None, "links": {}, "sale_url": url, "url": url,
        "via": platform, "alloc": alloc_of(full), "stock": (tk[1:] if tk and re.match(r"r[A-Z]", tk) else (tk[:-1] if tk and tk.endswith("x") else tk)) if kind == "IPO" else None,
        "_published": published, "_result": is_result,
    }


def merge(items):
    """Кілька оголошень про той самий продаж на одному майданчику -> одна картка."""
    out = {}
    for it in sorted(items, key=lambda x: x["_published"]):
        k = it["id"]
        if k not in out:
            out[k] = it
            continue
        cur = out[k]
        if it["_published"] - cur["_published"] > timedelta(days=60) and not it["_result"]:
            out[k] = it  # новий продаж з тим самим тікером
            continue
        for f, v in it.items():
            if f in ("start",) and v and cur.get(f) and not it["_result"]:
                cur[f] = min(cur[f], v)
            elif f == "end" and v and cur.get(f):
                cur[f] = max(cur[f], v)
            elif v and not cur.get(f):
                cur[f] = v
        if it["_result"]:
            cur["status"] = "ended"
    for it in out.values():
        it.pop("_published", None); it.pop("_result", None)
    return list(out.values())


# ---------------------------------------------------------------- джерела
def _tg(channel, exchange, domain):
    out = []
    for p in telegram(channel, exchange, prefer_domains=(domain,)):
        head = p["title"] + " " + p["text"][:200]
        if SALE_RX.search(head) and not EXCL_RX.search(p["title"]):
            out.append((p["title"], p["text"], p["url"], p["published"]))
    return out


def bitget(cache, H):
    anns, seen = [], set()
    for t in ("", "&annType=latest_news", "&annType=coin_listings", "&annType=product_updates"):
        try:
            for a in jget(f"https://api.bitget.com/api/v2/public/annoucements?language=en_US{t}")["data"]:
                if a["annId"] not in seen and SALE_RX.search(a["annTitle"]) and not EXCL_RX.search(a["annTitle"]):
                    seen.add(a["annId"])
                    anns.append(a)
        except Exception as e:  # noqa: BLE001
            print("  bitget api", t or "all", e)
    rows = []
    for a in anns:
        url = a["annUrl"]
        text = H.text(cache, "bitget-" + a["annId"], lambda: detail_bitget({"url": url}))
        rows.append((a["annTitle"], text, url, ms(a["cTime"])))
    try:
        rows += _tg("Bitget_Announcements", "Bitget", "bitget.com")
    except Exception as e:  # noqa: BLE001
        print("  bitget tg", e)
    return [H.item("Bitget", sale_label("Bitget", t), t, x, u, p) for t, x, u, p in rows]


def bybit(cache, H):
    rows = []
    for cat in ("new_crypto", "latest_activities", "latest_bybit_news"):
        try:
            s = http(f"https://announcements.bybit.com/en/?category={cat}&page=1")
            m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', s, re.S)
            for a in json.loads(m.group(1))["props"]["pageProps"]["articleInitEntity"]["list"]:
                t = a["title"]
                if not SALE_RX.search(t) or EXCL_RX.search(t):
                    continue
                url = "https://announcements.bybit.com/en/" + a["url"].lstrip("/")
                text = H.text(cache, "bybit-" + str(a["objectID"]), lambda: detail_bybit({"url": url}))
                rows.append((t, text, url, ms(a.get("publish_time") or a["date_timestamp"])))
        except Exception as e:  # noqa: BLE001
            print("  bybit", cat, e)
    try:
        rows += _tg("Bybit_Announcements", "Bybit", "bybit.com")
    except Exception as e:  # noqa: BLE001
        print("  bybit tg", e)
    return [H.item("Bybit", sale_label("Bybit", t), t, x, u, p) for t, x, u, p in rows]


def gate(cache, H):
    # WebSocket віддає останні оголошення в момент підключення: накопичуємо історію між запусками
    hist = cache.setdefault("_gate_hist", {})
    try:
        for r in fetch_gate(listen_seconds=25):
            if SALE_RX.search(r["title"]) and not EXCL_RX.search(r["title"]):
                hist[r["id"]] = {"title": r["title"], "text": r.get("text") or "", "url": r["url"], "published": r["published"].isoformat()}
    except Exception as e:  # noqa: BLE001
        print("  gate ws", e)
    for k in [k for k, v in hist.items() if datetime.fromisoformat(v["published"]) < NOW - timedelta(days=120)]:
        hist.pop(k)
    return [H.item("Gate", sale_label("Gate", v["title"]), v["title"], v["text"], v["url"], datetime.fromisoformat(v["published"]))
            for v in hist.values()]


def kraken(cache, H):
    x = http("https://blog.kraken.com/feed")
    root = ET.fromstring(x.encode("utf-8"))
    ns = {"content": "http://purl.org/rss/1.0/modules/content/"}
    out = []
    from email.utils import parsedate_to_datetime
    for it in root.iter("item"):
        t = clean(it.findtext("title") or "")
        if not SALE_RX.search(t) or EXCL_RX.search(t):
            continue
        body = it.findtext("content:encoded", namespaces=ns) or it.findtext("description") or ""
        pub = parsedate_to_datetime(it.findtext("pubDate")).astimezone(UTC)
        out.append(H.item("Kraken", sale_label("Kraken", t), t, html_to_text(body), it.findtext("link"), pub))
    return out


def walt(cache, H):
    rows = _tg("walt_news", "Telegram Wallet", "walt")
    return [H.item("Telegram Wallet", "Telegram Wallet (Walt)", t, x, u, p) for t, x, u, p in rows]


def sale_label(platform, title):
    t = title.lower()
    if platform == "Bitget":
        return "Bitget IPO Prime" if "ipo" in t else "Bitget Launchpad"
    if platform == "Bybit":
        return "Bybit IPO" if "ipo" in t else ("Bybit ByStarter" if "bystarter" in t else "Bybit Launchpad")
    if platform == "Gate":
        return "Gate IPO" if "ipo" in t else "Gate Startup"
    if platform == "Kraken":
        return "Kraken xStocks IPO Access" if "ipo" in t else "Kraken Launch"
    return platform


SOURCES = [
    ("Bitget", bitget, "https://www.bitget.com/support/categories/11865590960081"),
    ("Bybit", bybit, "https://announcements.bybit.com/en/?category=new_crypto"),
    ("Gate", gate, "https://www.gate.com/announcements"),
    ("Kraken", kraken, "https://blog.kraken.com/"),
    ("Telegram Wallet", walt, "https://t.me/s/walt_news"),
]


def manual():
    """Перевірені вручну продажі (з посиланнями на джерела у полі sources)."""
    with open(MANUAL, encoding="utf-8") as f:
        rows = json.load(f)["items"]
    base = {"start": None, "end": None, "logo": None, "category": "", "when_txt": "", "goal_usd": None, "tokens": None, "tokens_pct": None, "valuation": None,
            "fdv": None, "mcap": None, "roi": None, "chain": None, "vesting": None, "tge": None, "tge_status": None,
            "listing": {"date": None, "q": None, "state": None, "where": None}, "currency": None, "min": None, "max": None,
            "access": [], "funding": None, "investors": [], "desc": None, "links": {}, "raised": None, "goal": None, "price": None}
    out = []
    for r in rows:
        it = {**base, **r, "manual": True}
        it["status"] = status_of(datetime.fromisoformat(it["start"]) if it.get("start") else None,
                                 datetime.fromisoformat(it["end"]) if it.get("end") else None, NOW) or r.get("status") or "ended"
        it.setdefault("sale_url", it.get("url"))
        out.append(it)
    return out


# ---------------------------------------------------------------- ATH (максимальна ціна після продажу) для профіту
def _day(ts):
    ts = float(ts)
    return datetime.fromtimestamp(ts / 1000 if ts > 1e11 else ts, UTC)


_CANDLES = {}


def _qget(url):
    """Швидкий запит без повторів: неіснуюча пара не повинна гальмувати весь запуск."""
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=12) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _candles(ex, sym, since):
    """[(день, high, close)] денних свічок біржі після since. sym без USDT. Кеш на запуск."""
    k = (ex, sym, since.date())
    if k not in _CANDLES:
        try:
            _CANDLES[k] = _candles_raw(ex, sym, since)
        except Exception:  # noqa: BLE001
            _CANDLES[k] = []
    return _CANDLES[k]


def _candles_raw(ex, sym, since):
    jget = _qget
    s = int(since.timestamp())
    if ex == "Binance":
        d = jget(f"https://data-api.binance.vision/api/v3/klines?symbol={sym}USDT&interval=1d&startTime={s * 1000}&limit=1000")
        return [(_day(k[0]), float(k[2]), float(k[4])) for k in d]
    if ex == "Bitget":
        d = jget(f"https://api.bitget.com/api/v2/spot/market/candles?symbol={sym}USDT&granularity=1day&limit=1000")["data"]
        return [(_day(k[0]), float(k[2]), float(k[4])) for k in d]
    if ex == "Bitget ф'ючерс":
        d = jget(f"https://api.bitget.com/api/v2/mix/market/candles?symbol={sym}USDT&productType=USDT-FUTURES&granularity=1D&limit=1000")["data"]
        return [(_day(k[0]), float(k[2]), float(k[4])) for k in d]
    if ex == "Gate":
        d = jget(f"https://api.gateio.ws/api/v4/spot/candlesticks?currency_pair={sym}_USDT&interval=1d&from={s}&to={int(NOW.timestamp())}")
        return [(_day(k[0]), float(k[3]), float(k[2])) for k in d]
    if ex == "KuCoin":
        d = jget(f"https://api.kucoin.com/api/v1/market/candles?type=1day&symbol={sym}-USDT&startAt={s}")["data"]
        return [(_day(k[0]), float(k[3]), float(k[2])) for k in d]
    if ex == "OKX":
        d = jget(f"https://my.okx.com/api/v5/market/history-candles?instId={sym}-USDT&bar=1Dutc&limit=100")["data"]
        return [(_day(k[0]), float(k[2]), float(k[4])) for k in d]
    return []


def ath(it, cache):
    """(ціна ATH, де) після завершення продажу. Не падає між запусками: зберігаємо максимум у кеші.
    Свічки перезавантажуємо не частіше разу на 6 год, тож навантаження мінімальне."""
    since = datetime.fromisoformat(it.get("end") or it.get("start")) - timedelta(days=1)
    key = it["id"]
    c = cache.get(key) or {}
    best = (c.get("ath") or 0, c.get("where"))
    if it.get("ath"):  # пік, підтверджений джерелом (ручні дані)
        best = max(best, (float(it["ath"]), it.get("ath_where") or "за даними платформи"), key=lambda x: x[0])
    fresh = c.get("at") and NOW - datetime.fromisoformat(c["at"]) < timedelta(hours=6)
    if not fresh:
        if it.get("stock"):
            s = it["stock"].upper()
            pairs = [("Bitget", "R" + s), ("Bitget ф'ючерс", s), ("Gate", s + "X"), ("Bitget", s + "ON")]
        else:
            t = (it.get("ticker") or "").upper()
            pairs = [(ex, t) for ex in ("Binance", "Bitget", "Gate", "KuCoin", "OKX")] if len(t) >= 2 else []
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(6) as pool:
            res = list(pool.map(lambda p: [x for x in _candles(p[0], p[1], since) if x[0] >= since], pairs))
        got = []
        for (ex, sym), cs in zip(pairs, res):
            if cs:
                last = max(cs, key=lambda x: x[0])
                got.append((max(x[1] for x in cs), last[2], ex, sym))
        if got:
            # захист від чужого токена з тим самим тікером: лише біржі з ціною близькою до медіани
            closes = sorted(g[1] for g in got)
            med = closes[len(closes) // 2]
            ok = [g for g in got if med and abs(g[1] - med) / med < 0.3]
            if ok:
                h = max(ok, key=lambda g: g[0])
                if h[0] > best[0]:
                    best = (h[0], h[2] if not it.get("stock") else f"{h[2]} ({("r" + h[3][1:]) if h[3].startswith("R") and h[3][1:] == it["stock"].upper() else h[3]})")
        cache[key] = {"ath": best[0] or None, "where": best[1], "at": NOW.isoformat(timespec="minutes")}
    return best if best[0] else None
