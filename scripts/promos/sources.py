"""Джерела промо-акцій бірж.

Кожна функція fetch_* повертає список «сирих» записів (dict):
  id, exchange, title, url, published (datetime UTC)
  та за можливості: text (повний текст), start, end (datetime), image, desc, curated (bool)
curated=True означає, що джерело саме по собі є розділом акцій біржі
(тоді ми не перевіряємо ключові слова), інакше запис проходить фільтр looks_like_promo.

Для деяких бірж ще є fetch_detail_* — отримання повного тексту оголошення,
щоб знайти дедлайн. Деталі кешуються, тож кожна сторінка завантажується один раз.
"""
import json
import re
import time
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urljoin

from textutil import html_to_text, clean

UTC = timezone.utc
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


def http(url: str, tries: int = 3, timeout: int = 25, headers: dict | None = None) -> str:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA, "Accept-Language": "en-US,en;q=0.9",
                "Accept": "application/json, text/html;q=0.9, */*;q=0.8", **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{url}: {last}")


def jget(url: str, **kw):
    return json.loads(http(url, **kw))


def ms(v) -> datetime:
    v = int(v)
    if v > 10**12:
        v /= 1000
    return datetime.fromtimestamp(v, UTC)

# ---------------------------------------------------------------- Binance
# Офіційний CMS-API сторінки оголошень binance.com:
#   93  — Latest Activities (акції, турніри, квізи, Alpha-івенти)
#   128 — Crypto Airdrop (HODLer Airdrops тощо)

def fetch_binance():
    out = []
    for cat, size in ((93, 20), (128, 10)):
        d = jget("https://www.binance.com/bapi/composite/v1/public/cms/article/list/query"
                 f"?type=1&catalogId={cat}&pageNo=1&pageSize={size}")
        for c in d["data"]["catalogs"]:
            for a in c["articles"]:
                out.append(dict(
                    id=f"binance-{a['code']}", exchange="Binance", title=a["title"],
                    url=f"https://www.binance.com/en/support/announcement/detail/{a['code']}",
                    published=ms(a["releaseDate"]), curated=True, _code=a["code"]))
    try:
        extra = fetch_binance_earn({i["id"] for i in out})
        print(f"[ok]   Binance Earn (банери й анонси Earn): {len(extra)}")
        out += extra
    except Exception as e:  # noqa: BLE001
        print(f"[warn] Binance Earn: {e}")
    return out


def fetch_binance_earn(have):
    """Акції з розділу Binance Earn: банери (часто БЕЗ анонсу, напр. Simple Earn Leaderboard) і стрічка анонсів Earn."""
    out = []
    banners = jget("https://www.binance.com/bapi/earn/v1/friendly/finance-earn/new/banner/summary?page=EARN_HOMEPAGE&platform=WEB")
    for b in (banners.get("data") or {}).get("bannerList") or []:
        link = b.get("link") or ""
        m = re.search(r"/activity/([A-Za-z0-9_\-/]+)", link)
        if not m:
            continue  # банер веде на звичайний анонс: його вже бачимо з каталогу
        slug = m.group(1).strip("/")
        iid = "binance-act-" + re.sub(r"[^a-z0-9]+", "-", slug.lower())
        if iid in have:
            continue
        title = clean(f"{b.get('majorTitle') or ''}: {b.get('secondTitle') or ''}".strip(": "), 180)
        out.append(dict(id=iid, exchange="Binance", title=title, url=f"https://www.binance.com/en/activity/{slug}",
                        published=datetime.now(UTC), curated=True, text=b.get("secondTitle") or "", no_detail=True,
                        activity_slug=slug, sticky_pub=True, via="binance-earn",
                        image=b.get("darkImageUrl") or b.get("lightImageUrl") or None))
    ann = jget("https://www.binance.com/bapi/earn/v1/friendly/finance-earn/announcement/list?platform=WEB&page=EARN_HOMEPAGE_OVERVIEW&types=ALL")
    for a in (ann.get("data") or {}).get("contentList") or []:
        code = a.get("referId")
        if not code or f"binance-{code}" in have:
            continue
        txt = html_to_text(a.get("content") or "")
        pub = a.get("publishTime") or a.get("releaseDate") or a.get("createTime")
        out.append(dict(id=f"binance-{code}", exchange="Binance", title=a.get("title") or "",
                        url=f"https://www.binance.com/en/support/announcement/detail/{code}",
                        published=ms(pub) if pub else datetime.now(UTC), curated=True, text=txt, no_detail=True,
                        sticky_pub=not pub))
        have.add(f"binance-{code}")
    return out


def _binance_walk(n, out):
    if n.get("node") == "text":
        out.append(n.get("text", ""))
    for c in n.get("child") or []:
        _binance_walk(c, out)
    if n.get("tag") in ("p", "li", "h1", "h2", "h3", "h4", "tr", "td", "th", "br", "div"):
        out.append("\n")


def detail_binance(item):
    d = jget("https://www.binance.com/bapi/composite/v1/public/cms/article/detail/query"
             f"?articleCode={item['_code']}")["data"]
    try:
        o = []
        _binance_walk(json.loads(d["body"]), o)
        return html_to_text("".join(o))
    except Exception:  # noqa: BLE001
        return html_to_text(d.get("body") or "")

# ---------------------------------------------------------------- OKX
# Публічний API OKX v5 /support/announcements (дзеркало my.okx.com віддає повний набір типів),
# плюс офіційний Telegram-канал @OKXAnnouncements, куди OKX публікує кампанії.

def fetch_okx():
    out = []
    for ann in ("announcements-jumpstart", "announcements-earn-and-loan", "announcements-others"):
        d = jget(f"https://my.okx.com/api/v5/support/announcements?annType={ann}")
        for block in d.get("data", []):
            for a in block.get("details", []):
                slug = a["url"].rstrip("/").split("/")[-1]
                out.append(dict(
                    id=f"okx-{slug}", exchange="OKX", title=a["title"],
                    url=f"https://www.okx.com/help/{slug}",
                    published=ms(a.get("businessPTime") or a["pTime"]),
                    curated=(ann == "announcements-jumpstart"), _detail=a["url"]))
    out += telegram("OKXAnnouncements", "OKX", prefer_domains=("okx.com",))
    return out


def detail_okx(item):
    if "_detail" not in item:
        return ""
    s = http(item["_detail"])
    og = re.search(r'<meta[^>]+property="og:description"[^>]+content="([^"]*)"', s)
    m = re.search(r'(?s)<article[^>]*>(.*?)</article>', s)
    body = html_to_text(m.group(1) if m else s)
    return (html_to_text(og.group(1)) + "\n" if og else "") + body

# ---------------------------------------------------------------- Bybit
# Сторінка announcements.bybit.com (Next.js) містить JSON зі списком і датами початку/кінця.

def fetch_bybit():
    out = []
    for cat, pages in (("latest_activities", (1, 2)), ("Web3", (1,))):
        for p in pages:
            s = http(f"https://announcements.bybit.com/en/?category={cat}&page={p}")
            m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', s, re.S)
            if not m:
                raise RuntimeError("bybit: немає __NEXT_DATA__")
            data = json.loads(m.group(1))["props"]["pageProps"]["articleInitEntity"]["list"]
            for a in data:
                end = a.get("end_date_timestamp")
                start = a.get("start_date_timestamp")
                out.append(dict(
                    id=f"bybit-{a['objectID']}", exchange="Bybit", title=a["title"],
                    url=urljoin("https://announcements.bybit.com/en/", a["url"].lstrip("/")),
                    published=ms(a.get("publish_time") or a["date_timestamp"]),
                    start=ms(start) if start else None,
                    end=ms(end) if end and int(end) > int(start or 0) else None,
                    desc=clean(a.get("description") or ""), image=a.get("thumbnail_url"),
                    curated=(cat == "latest_activities"),
                    tags=a.get("topics") or []))
    return out

def detail_bybit(item):
    s = http(item["url"])
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', s, re.S)
    if m:  # повний текст статті лежить у JSON сторінки
        try:
            d = json.loads(m.group(1))["props"]["pageProps"]
            art = d.get("articleEntity") or d.get("article") or {}
            body = art.get("content") or art.get("body") or ""
            if isinstance(body, dict):
                body = json.dumps(body)
            if body:
                return html_to_text(body if "<" in body else body.replace("\\n", "\n"))
        except Exception:  # noqa: BLE001
            pass
    m = re.search(r'(?s)<article[^>]*>(.*?)</article>', s)
    return html_to_text(m.group(1) if m else s)

# ---------------------------------------------------------------- Bitget
# Розділ довідкового центру «Ongoing competitions and promotions».

BITGET_SECTION = "https://www.bitget.com/support/sections/4413154768537"


BITGET_REWARDS = "https://www.bitget.com/support/sections/4411481755417"


def _bitget_section(url, **extra):
    s = http(url)
    out = []
    for m in re.finditer(
            r'href="/support/articles/(\d+)"[^>]*>(.*?)</a>.*?(\d{4}-\d{2}-\d{2} \d{2}:\d{2})', s, re.S):
        aid, title, date = m.groups()
        out.append(dict(
            id=f"bitget-{aid}", exchange="Bitget", title=clean(html_to_text(title)),
            url=f"https://www.bitget.com/support/articles/{aid}",
            # дата на сторінці в UTC+8
            published=datetime.strptime(date, "%Y-%m-%d %H:%M").replace(tzinfo=UTC) - _h(8),
            curated=True, **extra))
    return out


def fetch_bitget():
    out = _bitget_section(BITGET_SECTION)
    if not out:
        raise RuntimeError("bitget: не знайдено статей у розділі")
    try:  # розділ «Reward distribution»: списки переможців і виплати
        out += _bitget_section(BITGET_REWARDS, force_type="rewards", no_detail=True)
    except Exception as e:  # noqa: BLE001
        print("  bitget rewards:", e)
    return out


def _h(n):
    from datetime import timedelta
    return timedelta(hours=n)


def detail_bitget(item):
    s = http(item["url"])
    m = re.search(r'(?s)<article[^>]*>(.*?)</article>', s)
    text = html_to_text(m.group(1) if m else s)
    # без <article> сторінка містить меню сайту: беремо текст після рядка «дата / перегляди / Share»
    k = re.search(r"\n\d{4}-\d{2}-\d{2} \d{2}:\d{2}\n[^\n]*Share\n", text)
    return text[k.end():] if k else text

# ---------------------------------------------------------------- KuCoin
# Офіційний API: GET /api/v3/announcements?annType=activities

def fetch_kucoin():
    d = jget("https://api.kucoin.com/api/v3/announcements?annType=activities&lang=en_US&pageSize=50")
    return [dict(
        id=f"kucoin-{a['annId']}", exchange="KuCoin", title=a["annTitle"], url=a["annUrl"],
        published=ms(a["cTime"]), desc=clean(a.get("annDesc") or ""), curated=True)
        for a in d["data"]["items"]]


def detail_kucoin(item):
    s = http(item["url"])
    m = re.search(r'(?s)<article[^>]*>(.*?)</article>', s)
    return html_to_text(m.group(1) if m else s)

# ---------------------------------------------------------------- BingX
# Офіційний API: GET /openApi/content/v1/announcement?contentType=LatestPromotions (текст уже всередині)

def fetch_bingx():
    out = []
    for page in (1, 2):
        d = jget("https://open-api.bingx.com/openApi/content/v1/announcement"
                 f"?contentType=LatestPromotions&language=en-us&page={page}")
        items = d.get("data") or []
        if isinstance(items, dict):
            items = items.get("list") or []
        for a in items:
            aid = a["url"].rstrip("/").split("/")[-1]
            out.append(dict(
                id=f"bingx-{aid}", exchange="BingX", title=a["title"], url=a["url"],
                published=datetime.fromisoformat(a["releaseTime"]).astimezone(UTC),
                text=html_to_text(a.get("content") or ""), curated=True))
        if len(items) < 8:
            break
    return out

# ---------------------------------------------------------------- Gate
# Сайт gate.com блокує запити з серверів GitHub, тому беремо офіційний
# WebSocket-канал оголошень Gate (wss://api.gateio.ws/ws/v4/ann). Після підписки він
# одразу надсилає останнє оголошення і далі — нові. Ми слухаємо його певний час і
# накопичуємо історію між запусками (див. parser.py, «stateful» джерела).

def fetch_gate(listen_seconds: int = 45):
    try:
        import asyncio
        import websockets  # type: ignore
    except ImportError:
        raise RuntimeError("gate: немає пакета websockets")

    got = []

    async def run():
        async with websockets.connect("wss://api.gateio.ws/ws/v4/ann", open_timeout=20) as ws:
            await ws.send(json.dumps({"time": int(time.time()), "channel": "announcement.summary_all",
                                      "event": "subscribe", "payload": ["en"]}))
            end = time.time() + listen_seconds
            while time.time() < end:
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=max(1, end - time.time()))
                except asyncio.TimeoutError:
                    break
                d = json.loads(msg)
                r = d.get("result") or {}
                if d.get("event") == "update" and r.get("title"):
                    got.append(r)

    asyncio.run(run())
    out = []
    for r in got:
        url = (r.get("origin_url") or "").replace("www.gate.io/article", "www.gate.com/announcements/article")
        aid = url.rstrip("/").split("/")[-1]
        out.append(dict(
            id=f"gate-{aid}", exchange="Gate", title=clean(r["title"]), url=url,
            published=ms(r.get("published_at") or time.time()),
            text=html_to_text(r.get("brief") or ""), curated=False, stateful=True))
    return out

# ---------------------------------------------------------------- WhiteBIT
# Сайт whitebit.com закритий антибот-перевіркою, тому джерело — офіційний канал @WhiteBIT.

def fetch_whitebit():
    return telegram("WhiteBIT", "WhiteBIT", prefer_domains=("whitebit.com",))

# ---------------------------------------------------------------- Telegram (публічний веб-перегляд каналу)

# Чи це сторінка конкретної акції (а не реєстрація, головна, ринок, профіль, коротке посилання на застосунок)
PROMO_PATH_RX = re.compile(r"/(campaigns?|events?|activity|activities|promotions?|promo|competitions?|giveaway|quiz|"
                           r"support/articles|help|announcements?|article|landing|lp|rewards?-hub|task|carnival|airdrop|launchpool|candybomb|mk-campaign|flash-earn)(/|\?|$|-)", re.I)
NOT_PROMO_RX = re.compile(r"/(account/)?(register|signup|sign-up|login)|/aboutus|/download|/market|/trade/|/futures/|/spot/|/ul/|/join/|\?ch=", re.I)


def promo_page(url: str) -> bool:
    from urllib.parse import urlparse
    u = urlparse(url)
    path = u.path.rstrip("/")
    if not path or NOT_PROMO_RX.search(url):
        return False
    # i.bybit.com: короткі посилання Bybit на сторінки кампаній; blog.*: стаття з умовами конкретної акції
    if u.netloc == "i.bybit.com" or (u.netloc.startswith("blog.") and path.count("/") >= 2):
        return True
    return bool(PROMO_PATH_RX.search(path + "/"))


def telegram(channel: str, exchange: str, prefer_domains=()):
    s = http(f"https://t.me/s/{channel}")
    out = []
    for block in s.split('<div class="tgme_widget_message_wrap')[1:]:
        post = re.search(r'data-post="([^"]+)"', block)
        txt = re.search(r'(?s)<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', block)
        dt = re.search(r'datetime="([^"]+)"', block)
        if not (post and txt and dt):
            continue
        raw = txt.group(1)
        text = html_to_text(raw)
        links = [l for l in re.findall(r'href="(https?://[^"]+)"', raw) if "t.me/" not in l]
        # «До акції»: лише пряма сторінка акції; реєстрація, головна, ринок тощо не підходять, тоді ведемо на сам пост
        link = next((l for l in links if any(d in l for d in prefer_domains) and promo_page(l)), None) or f"https://t.me/{post.group(1)}"
        lines = [l.strip(" •-–—📣📢🎉🔥✅👉⚡️🚀💰🏆🎁") for l in text.split("\n") if l.strip()]
        title = clean(lines[0] if lines else text, 140)
        img = re.search(r"background-image:url\('([^']+)'\)", block.split("tgme_widget_message_text")[0])
        out.append(dict(
            id=f"{exchange.lower()}-tg-{post.group(1).split('/')[-1]}", exchange=exchange,
            title=title, url=link, published=datetime.fromisoformat(dt.group(1)).astimezone(UTC),
            text="\n".join(lines[1:]), curated=False, via="telegram",
            image=img.group(1) if img else None, links=links))
    return out


# ---- гівевеї спільнот: офіційні Telegram-канали бірж (конкурси, квізи, розіграші для підписників)
COMMUNITY_RX = re.compile(r"giveaway|give away|retweet|repost|comment (below|and|with)|post your|share your|tag \w* ?friends?|\bquiz\b|guess|"
                          r"lucky draw|red packet|first \d+ (users|people|participants)|\d+ (lucky )?winners|winners? (each|will)|"
                          r"follow us|meme|caption|\bAMA\b|trivia|розіграш|гівевей|переможц|конкурс|квіз|коментар|репост|вгадай", re.I)
COMMUNITY_EXCL = re.compile(r"winner announcement|meet the winners|winners? list|congratulations to|results are (in|out)|"
                            r"оголошення переможців|переможці (визначені|оголошені)|вітаємо переможців", re.I)
# офіційні канали бірж для української аудиторії: звідти беремо ще й акції саме для України
UA_CHANNELS = {"okx_ukraine", "bitget_ukraine", "binance_ua_official", "whitebit_ua_news", "bybitukrainiannews"}
UA_PROMO_RX = re.compile(r"(україн|ukrain|\bUAH\b|гривн|\bUA\b).{0,400}(акці|бонус|винагород|приз|airdrop|аірдроп|ейрдроп|розіграш|кешбек|cashback|ваучер|voucher|USDT|USDC)|"
                         r"(акці|бонус|винагород|приз|airdrop|аірдроп|ейрдроп|розіграш|кешбек|cashback|ваучер|voucher).{0,400}(україн|ukrain|\bUAH\b|гривн)", re.I | re.S)
WINNERS_TITLE = re.compile(r"^\W*(переможц|winners?\b|результати|results)|хто переміг|who won", re.I)
COMMUNITY_CHANNELS = {
    "Binance": ["Binance_UA_official"], "OKX": ["OKXAnnouncements", "okx_ukraine"], "Bybit": ["Bybit_Announcements", "bybitukrainiannews"],
    "Bitget": ["Bitget_Announcements", "bitget_ukraine"], "KuCoin": ["Kucoin_News"],
    "BingX": ["BingXAnnouncement"], "WhiteBIT": ["whitebit_ua_news"], "Gate": [],
}


# Окремі сторінки кампаній (без оголошення в довідці): посилання на них у постах офіційних каналів
# беремо як акцію навіть без слів «розіграш/конкурс». Напр. bitget.com/uk/campaigns/<id>.
CAMPAIGN_LINK = {
    "Bitget": re.compile(r"https?://(?:www\.)?bitget\.com/(?:[a-z]{2}(?:-[a-z]{2,4})?/)?(?:campaigns|events)/([A-Za-z0-9_-]{6,})", re.I),
}
# постійні сторінки й загальні хаби (одна адреса на різні акції), не окремі кампанії
CAMPAIGN_SKIP = re.compile(r"^(activities|rewards|referral|promotion|events?)$|application-for-listing|laliga|motogp|bitget-rtoken|bitget-stock-plus|project-archimedes", re.I)
# пост із посиланням на кампанію має бути саме про винагороду, а не про ціну монети тощо
CAMPAIGN_PROMO_RX = re.compile(r"reward|prize|bonus|airdrop|coupon|voucher|giveaway|\bwin\b|share (up to )?[\d$]|\d[\d,.]* ?(USDT|USDC|U)\b|"
                               r"винагород|приз|бонус|купон|ваучер|аірдроп|розіграш|виграй", re.I)
CAMPAIGN_NOISE_RX = re.compile(r"hot asset|reference price|24h change|market (update|recap)", re.I)


def campaign_link(exchange: str, links):
    rx = CAMPAIGN_LINK.get(exchange)
    for l in links if rx else ():
        m = rx.search(l)
        if m and not CAMPAIGN_SKIP.search(m.group(1)):
            return m.group(0), m.group(1)
    return None


def community(exchange: str, domain: str):
    out = []
    for ch in COMMUNITY_CHANNELS.get(exchange, []):
        try:
            posts = telegram(ch, exchange, prefer_domains=(domain,))
        except Exception as e:  # noqa: BLE001
            print(f"[warn] Telegram {ch}: {e}")
            continue
        for p in posts:
            full = p["title"] + "\n" + p["text"]
            ua = ch.lower() in UA_CHANNELS
            hit = COMMUNITY_RX.search(full) or (ua and UA_PROMO_RX.search(full))
            camp = campaign_link(exchange, p.get("links") or [])
            if camp and not (CAMPAIGN_PROMO_RX.search(full) and not CAMPAIGN_NOISE_RX.search(full)):
                camp = None
            if (hit or camp) and not COMMUNITY_EXCL.search(full) and not WINNERS_TITLE.search(p["title"]):
                if camp:  # одна кампанія = одна картка, хоч би скільки постів і каналів про неї писали
                    p["url"], p["id"] = camp[0], f"{exchange.lower()}-campaign-{camp[1].lower()}"
                    p["campaign"] = True
                else:
                    p["id"] = p["id"].replace("-tg-", f"-tgc-{ch.lower()}-")
                p["curated"] = True
                p["community"] = True
                p["ua_channel"] = ua
                out.append(p)
    return out


# офіційні акаунти бірж в X: беремо лише розіграші/конкурси (як і з Telegram)
X_ACCOUNTS = {"Binance": ["binance"], "Bybit": ["Bybit_Official"], "OKX": ["okx"], "Bitget": ["bitgetglobal"],
              "KuCoin": ["kucoincom"], "BingX": ["BingXOfficial"], "WhiteBIT": ["WhiteBit"], "Gate": ["gate"]}


def x_community(exchange: str, domain: str):
    import xsource
    out = []
    for h in X_ACCOUNTS.get(exchange, []):
        try:
            got = xsource.posts(h, [x for hs in X_ACCOUNTS.values() for x in hs])
        except Exception as e:  # noqa: BLE001
            print(f"[warn] X @{h}: {e}")
            continue
        for p in got:
            full = p["text"]
            lines = [l.strip(" •-–—📣📢🎉🔥✅👉⚡️🚀💰🏆🎁") for l in full.split("\n") if l.strip()]
            title = clean(lines[0] if lines else full, 140)
            camp = campaign_link(exchange, p.get("links") or [])
            if camp and not (CAMPAIGN_PROMO_RX.search(full) and not CAMPAIGN_NOISE_RX.search(full)):
                camp = None
            if not ((COMMUNITY_RX.search(full) or camp) and not COMMUNITY_EXCL.search(full) and not WINNERS_TITLE.search(title)):
                continue
            link = next((l for l in p["links"] if domain in l), None) or f"https://x.com/{h}/status/{p['id']}"
            xid = f"{exchange.lower()}-x-{p['id']}"
            if camp:
                link, xid = camp[0], f"{exchange.lower()}-campaign-{camp[1].lower()}"
            out.append(dict(id=xid, exchange=exchange, title=title, url=link,
                            published=p["published"], text="\n".join(lines[1:]), curated=True, community=True,
                            via="x", image=p.get("image")))
    return out


def with_community(fn, exchange, domain):
    def run():
        items = fn()
        have = {i["id"] for i in items}
        extra = [c for c in community(exchange, domain) + x_community(exchange, domain) if c["id"] not in have]
        print(f"[ok]   гівевеї спільноти {exchange}: {len(extra)}")
        return items + extra
    return run


SOURCES = {
    "Binance": (with_community(fetch_binance, "Binance", "binance.com"), detail_binance),
    "OKX": (with_community(fetch_okx, "OKX", "okx.com"), detail_okx),
    "Bybit": (with_community(fetch_bybit, "Bybit", "bybit.com"), detail_bybit),
    "Bitget": (with_community(fetch_bitget, "Bitget", "bitget.com"), detail_bitget),
    "KuCoin": (with_community(fetch_kucoin, "KuCoin", "kucoin.com"), detail_kucoin),
    "Gate": (with_community(fetch_gate, "Gate", "gate.com"), None),
    "BingX": (with_community(fetch_bingx, "BingX", "bingx.com"), None),
    "WhiteBIT": (with_community(fetch_whitebit, "WhiteBIT", "whitebit.com"), None),
}

SOURCE_LINKS = {
    "Binance": "https://www.binance.com/en/support/announcement/list/93",
    "OKX": "https://www.okx.com/help/section/announcements-latest-events",
    "Bybit": "https://announcements.bybit.com/en/?category=latest_activities",
    "Bitget": BITGET_SECTION,
    "KuCoin": "https://www.kucoin.com/announcement/activities",
    "Gate": "https://www.gate.com/announcements/activity",
    "BingX": "https://bingx.com/en/support/notice-center/",
    "WhiteBIT": "https://whitebit.com/promotions",
}

# ---------------------------------------------------------------- Ціни токенів (для «≈ $» біля призового фонду)
# Публічні тікери спотових ринків. Беремо пари до USDT; для кожного токена спершу ціна на тій біржі,
# що проводить акцію, далі — на інших. Запитів: по одному на біржу за запуск.

def _px_binance():
    return {d["symbol"][:-4]: float(d["price"]) for d in jget("https://data-api.binance.vision/api/v3/ticker/price")
            if d["symbol"].endswith("USDT")}


def _px_kucoin():
    t = jget("https://api.kucoin.com/api/v1/market/allTickers")["data"]["ticker"]
    return {d["symbol"][:-5]: float(d["last"]) for d in t if d["symbol"].endswith("-USDT") and d.get("last")}


def _px_bitget():
    t = jget("https://api.bitget.com/api/v2/spot/market/tickers")["data"]
    return {d["symbol"][:-4]: float(d["lastPr"]) for d in t if d["symbol"].endswith("USDT") and d.get("lastPr")}


def _px_okx():
    t = jget("https://my.okx.com/api/v5/market/tickers?instType=SPOT")["data"]
    return {d["instId"][:-5]: float(d["last"]) for d in t if d["instId"].endswith("-USDT") and d.get("last")}


def _px_gate():
    t = jget("https://api.gateio.ws/api/v4/spot/tickers")
    return {d["currency_pair"][:-5]: float(d["last"]) for d in t if d["currency_pair"].endswith("_USDT") and d.get("last")}


def _px_bingx():
    t = jget(f"https://open-api.bingx.com/openApi/spot/v1/ticker/24hr?timestamp={int(time.time() * 1000)}")["data"]
    return {d["symbol"][:-5]: float(d["lastPrice"]) for d in t if d["symbol"].endswith("-USDT") and d.get("lastPrice")}


PRICE_FEEDS = {"Binance": _px_binance, "KuCoin": _px_kucoin, "Bitget": _px_bitget,
               "OKX": _px_okx, "Gate": _px_gate, "BingX": _px_bingx}


def load_prices():
    books = {}
    for name, fn in PRICE_FEEDS.items():
        try:
            books[name] = {k: v for k, v in fn().items() if v > 0}
            print(f"[ok]   ціни {name}: {len(books[name])}")
        except Exception as e:  # noqa: BLE001
            print(f"[fail] ціни {name}: {e}")
    return books


STABLE = {"USDT": 1.0, "USDC": 1.0, "FDUSD": 1.0, "USD1": 1.0, "DAI": 1.0, "USDE": 1.0, "PYUSD": 1.0, "TUSD": 1.0}


def price_of(token: str, books: dict, prefer: str | None = None):
    """(ціна, біржа) або None. Ціна береться як медіана з бірж, якщо вони сильно розходяться — з біржі акції."""
    t = token.upper()
    if t in STABLE:
        return STABLE[t], "stable"
    order = ([prefer] if prefer in books else []) + [n for n in books if n != prefer]
    found = [(books[n][t], n) for n in order if t in books[n]]
    if not found:
        return None
    if len(found) >= 3:
        vals = sorted(v for v, _ in found)
        med = vals[len(vals) // 2]
        first = found[0]
        # захист від «чужого» токена з тим самим тікером: беремо біржу акції, лише якщо вона близька до медіани
        return (first if abs(first[0] - med) / med < 0.25 else (med, "median"))
    return found[0]
