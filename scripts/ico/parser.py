"""Парсер публічних продажів токенів (ICO / IDO / IEO / ICM / пресейли / лаунчпади).

Джерела:
  * ICO Drops (icodrops.com): списки Active / Upcoming / Ended + сторінка кожного проєкту
  * KuCoin Spotlight (офіційні дані біржі)
  * Bitget, Bybit, Gate, Kraken, Telegram Wallet (Walt): офіційні оголошення майданчиків (див. platforms.py)
  * data/ico-manual.json: перевірені вручну результати алокації (IPO Anthropic, SpaceX тощо)
MEXC не підтримується і відкидається.
Результат: data/ico.json (+ кеш сторінок data/ico-cache.json).
"""
import gzip, html, json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "ico.json")
CACHE = os.path.join(ROOT, "data", "ico-cache.json")
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept": "text/html,application/json;q=0.9,*/*;q=0.8", "Accept-Language": "en-US,en;q=0.9", "Accept-Encoding": "gzip"}
NOW = datetime.now(timezone.utc)
DETAIL_TTL = timedelta(hours=6)
SALE_RX = re.compile(r"\bIC[OM]\b|\bID[OS]\b|\bIEO\b|\bIKO\b|\bIPO\b|pre-?sale|presale|private sale|token sale|public sale|wallet sale|prime sale|"
                     r"strategic round|launchpad|launchpool|spotlight|\bsale\b|auction|community round|seed round", re.I)
MON = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def get(url, tries=3):
    for i in range(tries):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30)
            b = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                b = gzip.decompress(b)
            return b.decode("utf-8", "replace")
        except Exception as e:
            if i == tries - 1:
                raise
            time.sleep(2 + 3 * i)


def strip(t):
    return re.sub(r"<script.*?</script>|<style.*?</style>|<svg.*?</svg>|<noscript.*?</noscript>", "", t, flags=re.S)


def txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def iso(d):
    return d.astimezone(timezone.utc).isoformat(timespec="minutes") if d else None


def pdate(s):
    """'Jul 27, 2026' / 'July 20, 2026' -> datetime (UTC, 12:00)."""
    m = re.search(r"\b([A-Z][a-z]{2})[a-z]*\.? (\d{1,2}),? (\d{4})", s or "")
    if not m or m.group(1).lower() not in MON:
        return None
    return datetime(int(m.group(3)), MON[m.group(1).lower()], int(m.group(2)), 12, tzinfo=timezone.utc)


def money(s):
    """'$1.2 M' -> 1200000.0"""
    m = re.match(r"\$?\s*([\d.,]+)\s*([KMB])?", (s or "").strip())
    if not m:
        return None
    v = float(m.group(1).replace(",", ""))
    return v * {"K": 1e3, "M": 1e6, "B": 1e9}.get(m.group(2) or "", 1)


def kind_of(sale):
    s = sale.lower()
    for k, rx in [("IPO", r"\bipo\b"), ("IEO", r"\bieo\b|spotlight|launchpad|launchpool|wallet sale|prime sale"), ("IDO", r"\bido\b|\biko\b"),
                  ("ICM", r"\bicm\b"), ("Пресейл", r"pre-?sale|presale"), ("Приватний раунд", r"private|strategic|seed"),
                  ("ICO", r"\bico\b|token sale|public sale|auction|sale")]:
        if re.search(rx, s):
            return k
    return "ICO"


# ---------------------------------------------------------------- ICO Drops
def icodrops_list():
    t = strip(get("https://icodrops.com/"))
    rows = []
    sections = [(m.start(), m.group(1)) for m in re.finditer(r'id="(activeList|upcomingList|endedList)"', t)]
    for m in re.finditer(r'<a class="All-Projects__item" href="([^"]+)"(.*?)</a>\s*(?=<a class="All-Projects__item"|</div>\s*</div>|<a class="All-Projects__btn)', t, re.S):
        h, c = m.group(1), m.group(2)
        sec = None
        for pos, name in sections:
            if pos < m.start():
                sec = name
        g = lambda rx: (lambda x: txt(x.group(1)) if x else "")(re.search(rx, c, re.S))
        name_html = re.search(r'Project-Card__name[^>]*>(.*?)</span>', c, re.S)
        ticker = g(r'Project-Card__ticker[^>]*>(.*?)</abbr>')
        name = txt(re.sub(r"<abbr.*?</abbr>", "", name_html.group(1), flags=re.S)) if name_html else ""
        rows.append({
            "slug": h.strip("/"), "url": "https://icodrops.com" + h, "section": sec, "name": name, "ticker": ticker,
            "sale": g(r'data-go-to-sale="([^"]+)"'), "when": g(r'Platform-Time__time">(.*?)</time>'),
            "category": g(r'Project-Card__type">(.*?)</div>'), "funding": g(r'Tvl-Investors__value">(.*?)</span>'),
            "logo": (re.search(r'Project-Card__avt" data-src="([^"]+)"', c) or [None, None])[1],
            "investors": [v for v in dict.fromkeys(re.findall(r'data-tooltip-text="([^"]+)"', c)) if not re.search(r"traded on the market|token is", v, re.I)][:6],
        })
    # якщо розмітка секцій не знайшлася: на головній по 20 карток на секцію
    if rows and not sections:
        for i, r in enumerate(rows):
            r["section"] = ["activeList", "upcomingList", "endedList"][min(i // 20, 2)]
    return rows


def parse_detail(page, sale):
    d = strip(page)
    links = {}
    for href, label in re.findall(r'<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>', d, re.S):
        lb = txt(label).lower()
        if lb in ("website", "whitepaper", "twitter", "x", "telegram", "token sale", "docs") and lb not in links and "icodrops" not in href:
            links[lb] = href
    j = d.find("breadcrumbs")
    t = re.sub(r'\d*">', " ", txt(d[j:] if j > 0 else d))
    t = t.split("Report Issue")[0] + " ||| " + (t.split("Show More", 1)[1][:1500] if "Show More" in t else "")
    act = re.search(r"Current (?:and Past |Upcoming |Active |Ended )?.*? Activities (.*?)(?:Project Details|\|\|\|)", t)
    acts = act.group(1) if act else t
    info = {"links": links}
    # блок потрібного раунду
    blk = ""
    if sale:
        k = acts.find(sale + " ")
        if k >= 0:
            rest = acts[k + len(sale):]
            e = re.search(r"Source: \S+|Additional Links:| TGE and Distribution | Past TGE ", rest)
            blk = rest[: e.end() if e else 1500]
            src = re.search(r"Source: (\S+)", blk)
            if src:
                info["source"] = src.group(1)
    if not blk:
        blk = acts[:1500]
    f = lambda rx, s=blk: (lambda m: m.group(1).strip() if m else None)(re.search(rx, s))
    info["status_txt"] = f(r"^\s*((?:Active|Upcoming|Ended|Live)(?: (?:until|from|on))? ?(?:[A-Z][a-z]{2} \d{1,2}, \d{4}|Q\d, \d{4}|\d+ Days? left)?)")
    info["price"] = f(r"Price (\$[\d.,]+)")
    info["goal"] = f(r"Goal (\$[\d.,]+ ?[KMB]?)")
    info["raised"] = f(r"Raised (\$[\d.,]+ ?[KMB]?)")
    tk = re.search(r"Tokens For Round ([\d.,]+ ?[KMB]?) (\S+) ([\d.]+)%", blk)
    if tk:
        info["tokens"] = f"{tk.group(1)} {tk.group(2)}"; info["tokens_pct"] = float(tk.group(3))
    else:
        tk = re.search(r"Tokens For Round ([\d.,]+ ?[KMB]?) (\S+)", blk)
        if tk:
            info["tokens"] = f"{tk.group(1)} {tk.group(2)}"
    info["valuation"] = f(r"Pre-Valuation (\$[\d.,]+ ?[KMB]?)")
    info["platform"] = f(r"Platform ([A-Z][\w.]*(?: (?:Launchpad|Wallet|Prime|Foundry|Finance|Starter|Pad))?)")
    info["chain"] = f(r"Blockchain ([A-Z][\w]*(?: (?:Chain|Mainnet))?)")
    info["roi"] = f(r"ROI ([\d.]+x)")
    desc = re.sub(r"^.*?(?:Blockchain [A-Z]\w*(?: (?:Chain|Mainnet))?|Platform [A-Z][\w.]*|Pre-Valuation \$[\d.,]+ ?[KMB]? #\d+ Price \$[\d.,]+) ", "", blk, count=1)
    desc = re.split(r"Source: |Additional Links:", desc)[0].strip()
    desc = re.sub(r"^(?:(?:Accepted Currency .+?(?=;|\. |$)[;.]?|Platform \S+|Blockchain \S+|Distribution:[^.]*\.?)\s*)+", "", desc).strip()
    if len(desc) > 30 and not desc.startswith(("Price", "Goal", "Raised")):
        info["desc"] = desc[:700]
    vest = re.search(r"((?:Distribution|Vesting|Unlock)(?::| is| schedule)[^.]{5,200}(?:\.\d+%[^.]{0,120})*\.?)", blk)
    if vest:
        info["vesting"] = re.split(r" Source: ", vest.group(1))[0].strip()
    cur = re.search(r"Accepted Currency (.+?)(?=;| Platform | Blockchain | Distribution|$)", blk)
    if cur:
        info["currency"] = cur.group(1).strip()[:80]
    # загальні метрики проєкту
    g = lambda rx: (lambda m: m.group(1) if m else None)(re.search(rx, t))
    info["fdv"] = g(r"FDV (\$[\d.,]+ ?[KMB])")
    info["mcap"] = g(r"Market Cap (\$[\d.,]+ ?[KMB])")
    info["total_raised"] = g(r"Total Raised (\$[\d.,]+ ?[KMB])")
    info["ecosystem"] = g(r"Ecosystem ([A-Z]\w+)")
    tge = re.search(r"TGE and Distribution (?:Token Launch )?(Upcoming|Launched|Today)? ?((?:[A-Z][a-z]{2} \d{1,2}, \d{4})|\d+ Days ago|Q\d, \d{4})?", t)
    if tge:
        info["tge_status"] = tge.group(1)
        g2 = tge.group(2) or ""
        info["tge"] = iso(pdate(g2)) if g2 and "ago" not in g2 and not g2.startswith("Q") else None
        info["tge_q"] = g2.replace(",", "") if g2.startswith("Q") else None
    # опис TGE з блоку активностей (там пишуть «scheduled for…», «expected…»)
    tt = re.search(r"TGE and Distribution (?:Upcoming|Launched|Today)[^.]{0,40}?((?:[A-Z][\w.]+ )?(?:TGE|token launch|listing)[^|]{10,300}?\.)", acts)
    info["tge_txt"] = tt.group(1).strip() if tt else None
    # точні дати продажу з опису
    dts = [pdate(x) for x in re.findall(r"[A-Z][a-z]+ \d{1,2},? \d{4}", info.get("desc", ""))]
    dts = [x for x in dts if x]
    if len(dts) >= 2:
        info["start"], info["end"] = iso(min(dts[:3])), iso(max(dts[:3]))
    return info


NUM = r"\$?\s?((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:\s?(?:[KkMm]|million|thousand)\b)?)\s?(?:USD[CT]?|USD|\$)?"


def limits(text):
    """Мінімальний і максимальний внесок з опису продажу."""
    t = text or ""
    lo = hi = None
    m = re.search(r"(?:contribution|commit(?:ment)?|allocation|investment|subscription|purchase|ticket|participation)s?[^.;]{0,40}?"
                  r"(?:of|range[^.;]{0,20}?|from|between|is|are)\s*" + NUM + r"\s*(?:to|-|–|and|up to)\s*" + NUM, t, re.I)
    if m:
        lo, hi = m.group(1), m.group(2)
    if not lo:
        m = re.search(r"min(?:imum)?\.?\s*(?:contribution|commit(?:ment)?|allocation|investment|purchase|ticket|amount)?\s*(?:is|of|:)?\s*" + NUM, t, re.I)
        lo = m.group(1) if m else None
    if not hi:
        m = re.search(r"max(?:imum)?\.?\s*(?:contribution|commit(?:ment)?|allocation|investment|purchase|ticket|amount)?\s*(?:is|of|:|per (?:user|wallet|entity|person))?\s*" + NUM, t, re.I)
        hi = m.group(1) if m else None
    f = lambda x: ("$" + re.sub(r"\s*(million|m)$", " M", re.sub(r"\s*(thousand|k)$", " K", x.strip(), flags=re.I), flags=re.I)) if x else None
    return f(lo), f(hi)


ACCESS = [(r"\bKYC\b|verification", "KYC"), (r"whitelist|allowlist", "Whitelist"), (r"\bFCFS\b|first.come", "FCFS (хто перший)"),
          (r"lottery|raffle|lucky draw", "Лотерея"), (r"auction", "Аукціон"), (r"overflow|oversubscri|pro.?rata", "Пропорційний розподіл"),
          (r"registration|register", "Реєстрація заздалегідь"), (r"stak(e|ing)|hold(ing)? (BNB|KCS|GT|BGB|platform)", "Стейкінг / утримання токена платформи"),
          (r"Binance Alpha Points|Alpha Points", "Binance Alpha Points"), (r"restricted|not available (in|for)|excluded (countries|jurisdictions)|US persons", "Є обмеження за країнами")]


def access_tags(text):
    return [name for rx, name in ACCESS if re.search(rx, text or "", re.I)]


EXCHANGES = ["Binance", "Coinbase", "OKX", "Bybit", "Bitget", "KuCoin", "Gate", "HTX", "BingX", "Kraken", "Upbit", "Bithumb", "WhiteBIT",
             "Uniswap", "PancakeSwap", "Raydium", "Jupiter", "Meteora", "Aerodrome", "Hyperliquid", "Binance Alpha"]
LIST_RX = re.compile(r"list(?:ed|ing|s)? on ((?:[A-Z][\w.]+)(?:,? (?:and )?[A-Z][\w.]+){0,4})", re.I)
CONFIRM_RX = re.compile(r"scheduled|confirmed|officially|will (?:be )?(?:launch|list|go live|open trading)|announced|opens trading", re.I)
GUESS_RX = re.compile(r"expected|estimated|tentative|approximately|around|planned|plans|likely|no exact date|TBA|TBD|not provided", re.I)


def listing_info(item, d):
    """{'date', 'q', 'state': confirmed|approx|done|None, 'where'}"""
    txt = " ".join(x for x in (d.get("tge_txt"), d.get("desc")) if x)
    ex = []
    for sent in re.split(r"(?<=[.!?]) ", txt):
        if re.search(r"\blist|\btrading (?:opens|starts)|\bTGE\b", sent, re.I):
            ex += [e for e in EXCHANGES if re.search(r"\b" + re.escape(e) + r"\b", sent, re.I) and e not in ex]
    where = ", ".join(ex) or None
    if d.get("tge_status") == "Launched":
        return {"date": d.get("tge"), "q": None, "state": "done", "where": where}
    if d.get("tge"):
        conf = bool(CONFIRM_RX.search(d.get("tge_txt") or "")) and not GUESS_RX.search(d.get("tge_txt") or "")
        return {"date": d["tge"], "q": None, "state": "confirmed" if conf else "approx", "where": where}
    if d.get("tge_q"):
        return {"date": None, "q": d["tge_q"], "state": "approx", "where": where}
    return {"date": None, "q": None, "state": None, "where": where}


def premarkets():
    """TICKER -> [{'venue','price'}] з премаркетів бірж і Whales Market."""
    out = {}
    add = lambda t, v, p: out.setdefault(t.upper(), []).append({"venue": v, "price": p})
    def safe(name, fn):
        try:
            fn(); print(f"премаркет {name}: ок")
        except Exception as e:
            print(f"премаркет {name}: помилка {e!r}"[:200])
    def okx():
        ins = json.loads(get("https://www.okx.com/api/v5/public/instruments?instType=SWAP"))["data"]
        pm = {x["instId"] for x in ins if x.get("ruleType") == "pre_market"}
        if not pm:
            return
        tk = {x["instId"]: x for x in json.loads(get("https://www.okx.com/api/v5/market/tickers?instType=SWAP"))["data"]}
        for i in pm:
            last = float(tk.get(i, {}).get("last") or 0)
            add(i.split("-")[0], "OKX Pre-Market", last or None)
    def gate():
        for x in json.loads(get("https://api.gateio.ws/api/v4/futures/usdt/contracts")):
            if x.get("is_pre_market"):
                add(x["name"].split("_")[0], "Gate Pre-Market", float(x.get("last_price") or 0) or None)
    def kucoin():
        for x in json.loads(get("https://api-futures.kucoin.com/api/v1/contracts/active"))["data"]:
            if "PRE" in str(x.get("marketStage") or "").upper():
                add(x.get("baseCurrency") or x["symbol"].replace("USDTM", ""), "KuCoin Pre-Market", float(x.get("lastTradePrice") or 0) or None)
    def whales():
        d = json.loads(get("https://api.whales.market/v2/tokens?type=pre_market&take=100&page=1"))["data"]["list"]
        for x in d:
            if x.get("category") == "pre_market" and x.get("status") in ("active", "pending") and x.get("symbol"):
                p = x.get("last_price") or x.get("price")
                add(x["symbol"], "Whales Market", float(p) if p else None)
    for n, f in (("OKX", okx), ("Gate", gate), ("KuCoin", kucoin), ("Whales", whales)):
        safe(n, f)
    return out


def spot_prices():
    sys.path.insert(0, os.path.join(ROOT, "scripts", "promos"))
    try:
        from sources import load_prices
        return load_prices()
    except Exception as e:
        print("спот-ціни: помилка", e)
        return {}


# ---- фільтр якості: лише продажі, які варті уваги інвестора
MAJOR_RX = re.compile(r"binance|bybit|\bokx\b|bitget|kucoin|\bgate\b|coinlist|\becho\b|sonar|legion|buidlpad|coinbase|kraken|metadao|telegram wallet|\bwalt\b|xstocks|"
                      r"hyperliquid|upbit|bithumb|\bhtx\b|bingx|cookie launchpad|kaito", re.I)
VC_RX = re.compile(r"a16z|6th man|6mv|anagram|susquehanna|andreessen|paradigm|polychain|binance labs|yzi labs|coinbase ventures|multicoin|pantera|sequoia|dragonfly|"
                   r"framework|jump (crypto|trading)|galaxy|animoca|okx ventures|hack vc|delphi|electric capital|placeholder|variant|"
                   r"spartan|hashed|founders fund|lightspeed|brevan howard|mechanism|robot ventures|1kx|blockchain capital|"
                   r"dao5|nascent|haun|standard crypto|kraken ventures|bybit ventures|gsr|wintermute|amber group|circle ventures|"
                   r"arrington|fenbushi|hashkey|ribbit|tiger global|consensys|digital currency group|dcg|maven 11|pantera|"
                   r"sino global|foresight|bitget wallet|mirana|ethereal|nomad capital|cms holdings", re.I)


def quality(it):
    """(чи показувати, чому)"""
    where = " ".join(str(it.get(k) or "") for k in ("platform", "sale", "via"))
    if it.get("manual"):
        return True, "перевірено вручну"
    major = bool(MAJOR_RX.search(where)) or it.get("via") == "KuCoin"
    vcs = [v for v in it.get("investors") or [] if VC_RX.search(v)]
    funding = money((it.get("funding") or "").replace(" ", "")) or 0
    strong = major or bool(vcs) or funding >= 10e6
    if not strong:
        return False, "невідома платформа і немає сильних інвесторів"
    # великі майданчики (Legion, Binance Wallet, Sonar тощо) показуємо одразу після анонсу, навіть без дат: «Дату ще не оголосили»
    if it["status"] in ("active", "upcoming") and not (it.get("start") and it.get("end")) and not major:
        return False, "немає точних дат старту і дедлайну"
    why = ("великий майданчик" if major else "") or (f"інвестори: {', '.join(vcs[:3])}" if vcs else f"залучено {it.get('funding')}")
    return True, why


def tidy_desc(desc, name, ticker):
    if not desc:
        return None
    cands = [desc.find(x) for x in ([name, ticker, "The ", "According"] if ticker else [name, "The ", "According"]) if x and desc.find(x) >= 0]
    i = min(cands) if cands else 0
    d = desc[i:] if i < 200 else desc
    if not d[:1].isupper() and not d[:1].isdigit():
        k = re.search(r"[.!?] [A-Z]", d)
        d = d[k.start() + 2:] if k and k.start() < 200 else d
    return d.strip() or None


def icodrops():
    cache = load(CACHE, {})
    rows = [r for r in icodrops_list() if SALE_RX.search(r["sale"]) and not re.search(r"airdrop|retrodrop|points|incentiv|token launch", r["sale"], re.I)]
    seen, uniq = set(), []
    for r in rows:
        key = (r["slug"], r["sale"])
        if key not in seen:
            seen.add(key); uniq.append(r)

    def detail(r):
        c = cache.get(r["slug"])
        if c and NOW - datetime.fromisoformat(c["at"]) < DETAIL_TTL:
            page = c["html"]
        else:
            try:
                page = get(r["url"])
                cache[r["slug"]] = {"at": iso(NOW), "html": compact(page)}
            except Exception as e:
                print("  деталі не вдалися:", r["url"], e)
                page = (c or {}).get("html", "")
        try:
            return parse_detail(page, r["sale"]) if page else {}
        except Exception as e:
            print("  розбір не вдався:", r["url"], e)
            return {}

    with ThreadPoolExecutor(4) as ex:
        details = list(ex.map(detail, uniq))
    items = []
    for r, d in zip(uniq, details):
        status = {"activeList": "active", "upcomingList": "upcoming", "endedList": "ended"}.get(r["section"], "active")
        when = r["when"]
        start = end = None
        if status == "ended":
            end = pdate(when)
        elif when.startswith("from"):
            start = pdate(when)
        m = re.search(r"(\d+)d left", when)
        if m:
            end = NOW + timedelta(days=int(m.group(1)))
        st_txt = d.get("status_txt") or ""
        if re.search(r"until", st_txt):
            end = pdate(st_txt) or end
        elif re.search(r"Ended", st_txt):
            end = pdate(st_txt) or end
        elif re.search(r"Upcoming|from", st_txt):
            start = pdate(st_txt) or start
        if d.get("start") and d.get("end"):
            ds, de = datetime.fromisoformat(d["start"]), datetime.fromisoformat(d["end"])
            if not start or abs((ds - start).days) < 40:
                start = ds
            if not end or abs((de - end).days) < 40:
                end = de
        plat = None
        m = re.search(r"\bon (.+)$", r["sale"])
        if m:
            plat = m.group(1)
        plat = plat or d.get("platform")
        if status != "ended" and end and end < NOW - timedelta(days=1):
            status = "ended"
        items.append({
            "id": "icodrops-" + r["slug"] + "-" + re.sub(r"\W+", "-", r["sale"].lower()),
            "name": r["name"], "ticker": r["ticker"], "logo": r["logo"], "category": r["category"],
            "sale": r["sale"], "kind": kind_of(r["sale"]), "platform": plat, "status": status,
            "when_txt": when, "start": iso(start), "end": iso(end),
            "price": d.get("price"), "goal": d.get("goal"), "raised": d.get("raised"),
            "goal_usd": money(d.get("raised") or d.get("goal")),
            "tokens": d.get("tokens"), "tokens_pct": d.get("tokens_pct"), "valuation": d.get("valuation"),
            "fdv": d.get("fdv"), "mcap": d.get("mcap"), "roi": d.get("roi") if status == "ended" else None,
            "chain": d.get("chain") or d.get("ecosystem"), "vesting": d.get("vesting"),
            "tge": d.get("tge"), "tge_status": d.get("tge_status"), "listing": listing_info(r, d),
            "funding": r["funding"] if r["funding"] not in ("--", "") else (d.get("total_raised")),
            "investors": r["investors"], "desc": (lambda x: None if x and d.get("vesting") and (x in d["vesting"] or len(x) < 40) else x)(tidy_desc(d.get("desc"), r["name"], r["ticker"])), "currency": d.get("currency"),
            "min": limits(d.get("desc", ""))[0], "max": limits(d.get("desc", ""))[1], "access": access_tags(d.get("desc", "")),
            "links": d.get("links", {}), "sale_url": d.get("source") or d.get("links", {}).get("token sale"),
            "url": r["url"], "via": "ICO Drops",
        })
    # кеш: тримаємо лише актуальні сторінки
    keep = {r["slug"] for r in uniq}
    save(CACHE, {k: v for k, v in cache.items() if k in keep})
    return items


def compact(page):
    """У кеші зберігаємо лише потрібну частину сторінки (без скриптів і стилів)."""
    s = strip(page)
    j = s.find("breadcrumbs")
    s = s[j - 50:] if j > 0 else s
    s = re.sub(r'\s(class|x-data|@\w+|data-[\w-]+|width|height|alt|loading)="[^"]*"', "", s)
    return re.sub(r"\s+", " ", s)[:60000]


# ---------------------------------------------------------------- KuCoin Spotlight
def kucoin():
    t = get("https://www.kucoin.com/spotlight-center")
    nd = json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S).group(1))
    s = nd["props"]["pageProps"]["spotlightCenterState"]["summary"]
    items = []
    for key, status in (("ongoingCampaigns", "active"), ("incomingCampaigns", "upcoming")):
        for c in s.get(key) or []:
            ms = lambda k: datetime.fromtimestamp(c[k] / 1000, timezone.utc) if c.get(k) else None
            price = c.get("tokenPrice") or c.get("settlementPrice")
            pr = f"${float(price):g}" if price else (f"${float(c['minPrice']):g}–${float(c['maxPrice']):g}" if c.get("minPrice") else None)
            amt = float(c["saleAmount"]) if c.get("saleAmount") else None
            goal = amt * float(price) if amt and price else None
            items.append({
                "id": "kucoin-" + str(c.get("code")), "name": c.get("tokenName") or c.get("baseCurrencyName") or c.get("token"),
                "ticker": c.get("token"), "logo": c.get("tokenIcon"), "category": "", "sale": "KuCoin Spotlight",
                "kind": "IEO", "platform": "KuCoin Spotlight", "status": status,
                "when_txt": "", "start": iso(ms("subStartTime") or ms("bookStartTime")), "end": iso(ms("subEndTime")),
                "price": pr, "goal": f"${goal:,.0f}" if goal else None, "raised": None, "goal_usd": goal,
                "tokens": f"{amt:,.0f} {c.get('token')}" if amt else None, "tokens_pct": None, "valuation": None,
                "fdv": None, "mcap": None, "roi": None, "chain": None,
                "vesting": None, "tge": iso(ms("distributeStartTime")), "tge_status": "Розподіл токенів",
                "listing": {"date": iso(ms("distributeEndTime") or ms("distributeStartTime")), "q": None, "state": "confirmed", "where": "KuCoin"},
                "currency": c.get("subscriptionCurrency"), "min": (f"{float(c['orderThreshold']):g} {(c.get('subscriptionCurrency') or 'USDT').split(',')[0]}" if c.get("orderThreshold") else None), "max": None, "access": ["KYC"], "funding": None, "investors": [], "desc": f"Підписка за {c.get('subscriptionCurrency') or 'USDT'} на KuCoin Spotlight. Бронювання з {iso(ms('bookStartTime'))[:10] if c.get('bookStartTime') else '—'}.",
                "links": {}, "sale_url": "https://www.kucoin.com" + (c.get("link") or "/spotlight-center"),
                "url": "https://www.kucoin.com/spotlight-center", "via": "KuCoin",
            })
    return items


# ---------------------------------------------------------------- майданчики напряму (platforms.py)
PCACHE = os.path.join(ROOT, "data", "ico-platforms-cache.json")


class _Helper:
    """Кеш текстів оголошень (кожну сторінку качаємо раз на 6 год) і збирання картки."""
    def text(self, cache, key, fn):
        c = cache.get(key)
        if c and NOW - datetime.fromisoformat(c["at"]) < DETAIL_TTL:
            return c["text"]
        try:
            t = fn() or ""
            cache[key] = {"at": iso(NOW), "text": t[:8000]}
            return t
        except Exception as e:
            print("  текст оголошення не вдався:", key, e)
            return (c or {}).get("text", "")

    def item(self, platform, sale, title, text, url, published):
        import platforms
        return platforms.make_item(platform, sale, title, text, url, published, limits, access_tags, kind_of)


def platform_sources():
    """[(назва, функція, посилання)] для main()."""
    import platforms
    cache = load(PCACHE, {})
    H = _Helper()
    out = []
    for name, fn, link in platforms.SOURCES:
        def run(fn=fn):
            got = [x for x in fn(cache, H) if x]
            return platforms.merge(got)
        out.append((name, run, link))
    out.append(("Перевірені вручну", platforms.manual, "https://github.com/CryptoKsix/cryptoksix.github.io/blob/main/data/ico-manual.json"))

    def flush():
        keep = {k: v for k, v in cache.items() if k.startswith("_") or NOW - datetime.fromisoformat(v["at"]) < timedelta(days=30)}
        save(PCACHE, keep)
    return out, flush


def same_sale(a, b):
    """Той самий продаж на тому самому майданчику (щоб ручні дані замінили автоматичні)."""
    na = re.sub(r"\W", "", (a.get("stock") or a.get("ticker") or a.get("name") or "").lower())
    nb = re.sub(r"\W", "", (b.get("stock") or b.get("ticker") or b.get("name") or "").lower())
    nm = lambda x: re.sub(r"\W", "", (x.get("name") or "").lower())
    if not (na and (na == nb or nm(a) == nm(b))):
        return False
    pa = (a.get("via") or "").split()[0].lower()
    where = " ".join(str(b.get(k) or "") for k in ("platform", "sale", "via")).lower()
    return pa and pa in where


# ---------------------------------------------------------------- utils
def load(p, d):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def save(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":") if p.endswith("cache.json") else None, indent=None if p.endswith("cache.json") else 1)


ATH_CACHE = os.path.join(ROOT, "data", "ico-ath.json")


def peak_profit(it, cache):
    """Профіт на піку: максимальна ціна (ATH) після продажу / ціна продажу (з комісією, якщо відома)."""
    import platforms
    it["profit_x"], it["profit_src"], it["ath"] = None, None, it.get("ath") if it.get("manual") else None
    if it["status"] != "ended" or not (it.get("end") or it.get("start")):
        return
    cost = it.get("price_usd") or (money(it.get("price") or "") if it.get("price") and "–" not in it["price"] else None)
    try:
        got = platforms.ath(it, cache)
    except Exception as e:
        print("  ATH:", it["name"], e)
        got = None
    if got:
        it["ath"], it["ath_where"] = round(got[0], 6), got[1]
        if it.get("stock"):
            it["listing"] = {"date": None, "q": None, "state": "done", "where": (got[1] or "").split(" (")[0] or None}
    if got and cost:
        it["profit_x"] = round(got[0] / cost, 3)
        fee = it.get("fee") or ""
        it["profit_src"] = "на піку (ATH), з комісією" if it.get("price_usd") and fee and not re.search(r"невідом|не вказан", fee) else "на піку (ATH)"
    elif it.get("roi"):
        try:
            it["profit_x"], it["profit_src"] = float(it["roi"].rstrip("x")), "ROI за ICO Drops"
        except ValueError:
            pass


def main():
    dry = "--dry" in sys.argv
    prev = load(OUT, {})
    items, status = [], {}
    srcs = [("ICO Drops", icodrops, "https://icodrops.com/"), ("KuCoin Spotlight", kucoin, "https://www.kucoin.com/spotlight-center")]
    flush = None
    try:
        extra, flush = platform_sources()
        srcs += extra
    except Exception as e:
        print("майданчики: помилка", repr(e))
    for name, fn, link in srcs:
        try:
            got = fn()
            items += got
            status[name] = {"ok": True, "count": len(got), "link": link}
            print(f"{name}: {len(got)}")
        except Exception as e:
            print(f"{name}: помилка {e!r}")
            status[name] = {"ok": False, "count": 0, "link": link}
            items += [it for it in prev.get("items", []) if it.get("via") == name.split()[0] or it.get("via") == name]
    if flush:
        flush()
    # MEXC не показуємо ніколи
    items = [it for it in items if not re.search(r"\bmexc\b", " ".join(str(it.get(k) or "") for k in ("platform", "sale", "via", "url")), re.I)]
    # ручні (перевірені) дані замінюють автоматичні картки того самого продажу
    man = [it for it in items if it.get("manual")]
    items = [it for it in items if it.get("manual") or not any(same_sale(m, it) for m in man)]
    # дублікати id (одне й те саме з кількох джерел)
    seen_ids = set()
    items = [it for it in items if not (it["id"] in seen_ids or seen_ids.add(it["id"]))]
    # премаркет і спот
    pms, books = premarkets(), spot_prices()
    for it in items:
        if it.get("stock"):
            it["premarket"], it["spot"] = None, None
            continue
        t = (it.get("ticker") or "").upper()
        it["premarket"] = pms.get(t) if t and len(t) >= 2 else None
        spot = []
        if t and (it["status"] == "ended" or (it.get("listing") or {}).get("state") == "done"):
            for ex, b in books.items():
                if t in b:
                    spot.append({"venue": ex, "price": b[t]})
        it["spot"] = spot or None
        if spot and it.get("listing") and it["listing"].get("state") != "done":
            it["listing"]["state"] = "done"
        # токен ще на премаркеті і без споту — значить, лістингу ще не було
        if it["premarket"] and not spot and (it.get("listing") or {}).get("state") == "done":
            it["listing"]["state"] = None

    # профіт на піку (ATH) для завершених
    athc = load(ATH_CACHE, {})
    for it in items:
        peak_profit(it, athc)
    if not dry:
        save(ATH_CACHE, {k: v for k, v in athc.items() if any(it["id"] == k for it in items)} or athc)

    # фільтр якості: сумнівні продажі прибираємо зовсім
    kept = []
    for it in items:
        ok, why = quality(it)
        if ok:
            it["why"] = why
            kept.append(it)
        else:
            print(f"  відкинуто {it['name']} ({it['sale']}): {why}")
    items = kept

    # завершені: лише за останні 45 днів
    items = [it for it in items if it["status"] != "ended" or (it.get("end") and datetime.fromisoformat(it["end"]) > NOW - timedelta(days=it.get("keep_days") or 45))]
    order = {"active": 0, "upcoming": 1, "ended": 2}
    items.sort(key=lambda it: (order[it["status"]], it.get("end") or it.get("start") or "9999") if it["status"] != "ended"
               else (2, "~" + str(10**12 - int(datetime.fromisoformat(it["end"]).timestamp()))))
    data = {"generated": iso(NOW), "count": len(items), "sources": status, "items": items}
    if dry:
        for it in items:
            print(f"  {it['status']:8} {it['kind']:8} {str(it['start'])[:10]:10} {str(it['end'])[:10]:10} {it['name'][:22]:22} {it['ticker'] or '':8} "
                  f"{it['platform'] or '':18} price={it['price']} goal={it['goal']} raised={it['raised']} val={it['valuation']} fdv={it['fdv']} tok={it['tokens']} "
                  f"chain={it['chain']} tge={it['tge']} roi={it['roi']} vest={(it['vesting'] or '')[:50]} desc={(it['desc'] or '')[:80]}")
        return
    old = dict(prev); old.pop("generated", None); new = dict(data); new.pop("generated", None)
    if old == new and prev.get("generated") and NOW - datetime.fromisoformat(prev["generated"]) < timedelta(hours=6):
        print("ICO: змін немає"); return
    save(OUT, data)
    print("Записано", OUT, len(items))


if __name__ == "__main__":
    main()
