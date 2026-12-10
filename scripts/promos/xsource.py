"""Пости бірж з X (Twitter) без платного API.

Способи читання X безкоштовно час від часу ламаються, тому:
  * є кілька способів (офіційний віджет-синдикація X і дзеркала Nitter);
  * парсер пробує їх у порядку, який востаннє спрацював;
  * двічі на день (раз на 12 год) робиться «глибока перевірка»: кожен спосіб тестується заново,
    робочі переставляються наперед, а результат пишеться в data/x-status.json (його видно на сайті).
"""
import html
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

UTC = timezone.utc
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATE = os.path.join(ROOT, "data", "x-status.json")
CACHE = os.path.join(ROOT, "data", "x-cache.json")
# X обмежує частоту запитів (429), тож за один запуск (кожні 30 хв) оновлюємо лише кілька акаунтів по черзі,
# а для решти беремо збережені пости. Так кожен акаунт оновлюється приблизно раз на 2 години.
PER_RUN = 4
PAUSE = 4
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36",
      "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
DEEP_EVERY = timedelta(hours=12)
MAX_AGE = timedelta(days=21)

# дзеркала Nitter: список з запасом, глибока перевірка сама знаходить живі
NITTER = ["nitter.tiekoetter.com", "xcancel.com", "nitter.net", "nitter.poast.org", "nitter.privacydev.net",
          "lightbrd.com", "nitter.space", "nuku.trabun.org", "nitter.kuuro.net", "nitter.catsarch.com",
          "nitter.privacyredirect.com", "nitter.tux.pizza", "nitter.lucabased.xyz"]
METHODS = ["fxtwitter", "syndication"] + [f"nitter:{h}" for h in NITTER]


def _get(url, timeout=12):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


def _syndication(handle):
    s = _get(f"https://syndication.twitter.com/srv/timeline-profile/screen-name/{handle}")
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', s, re.S)
    if not m:
        raise ValueError("немає даних у відповіді")
    data = json.loads(m.group(1))
    entries = (((data.get("props") or {}).get("pageProps") or {}).get("timeline") or {}).get("entries") or []
    out = []
    for e in entries:
        t = ((e.get("content") or {}).get("tweet")) or {}
        if not t.get("id_str"):
            continue
        text = t.get("full_text") or t.get("text") or ""
        for u in (t.get("entities") or {}).get("urls") or []:
            if u.get("url") and u.get("expanded_url"):
                text = text.replace(u["url"], u["expanded_url"])
        text = re.sub(r"\s*https://t\.co/\w+\s*$", "", text)
        links = [u.get("expanded_url") for u in (t.get("entities") or {}).get("urls") or [] if u.get("expanded_url")]
        img = next((m.get("media_url_https") for m in ((t.get("extended_entities") or t.get("entities") or {}).get("media") or [])), None)
        try:
            dt = datetime.strptime(t["created_at"], "%a %b %d %H:%M:%S %z %Y").astimezone(UTC)
        except Exception:  # noqa: BLE001
            continue
        out.append(dict(id=t["id_str"], text=html.unescape(text), published=dt, links=links, image=img,
                        retweet=bool(t.get("retweeted_status")) or text.startswith("RT @")))
    return out


def _fxtwitter(handle):
    """Відкритий API FxTwitter (сервіс для вбудовування постів X)."""
    d = json.loads(_get(f"https://api.fxtwitter.com/2/profile/{handle}/statuses"))
    res = d.get("results") or []
    if not res:
        raise ValueError(f"порожня відповідь (code {d.get('code')})")
    out = []
    for t in res:
        if not t.get("id") or not t.get("created_timestamp"):
            continue
        text = t.get("text") or ""
        own = ((t.get("author") or {}).get("screen_name") or "").lower() == handle.lower()
        media = (t.get("media") or {}).get("photos") or []
        out.append(dict(id=str(t["id"]), text=text, published=datetime.fromtimestamp(t["created_timestamp"], UTC),
                        links=re.findall(r"https?://[^\s)]+", text), image=media[0].get("url") if media else None,
                        retweet=bool(t.get("reposted_by")) or not own or bool(t.get("replying_to"))))
    return out


def _nitter(host, handle):
    s = _get(f"https://{host}/{handle}/rss")
    items = re.findall(r"<item>(.*?)</item>", s, re.S)
    if not items:
        raise ValueError("порожня стрічка")
    out = []
    for it in items:
        link = re.search(r"<link>([^<]+)</link>", it)
        pid = re.search(r"/status/(\d+)", link.group(1) if link else "")
        desc = re.search(r"<description>(.*?)</description>", it, re.S)
        date = re.search(r"<pubDate>([^<]+)</pubDate>", it)
        if not (pid and date):
            continue
        raw = html.unescape(re.sub(r"^<!\[CDATA\[|\]\]>$", "", (desc.group(1) if desc else "").strip()))
        links = [l for l in re.findall(r'href="(https?://[^"]+)"', raw) if host not in l]
        img = re.search(r'<img src="([^"]+)"', raw)
        text = html.unescape(re.sub(r"<br\s*/?>", "\n", raw))
        text = re.sub(r"<[^>]+>", "", text).strip()
        title = re.search(r"<title>(.*?)</title>", it, re.S)
        out.append(dict(id=pid.group(1), text=text, published=parsedate_to_datetime(date.group(1)).astimezone(UTC),
                        links=links, image=img.group(1) if img else None,
                        retweet=bool(title and html.unescape(title.group(1)).startswith("RT by"))))
    return out


def _run(method, handle):
    if method == "fxtwitter":
        return _fxtwitter(handle)
    if method == "syndication":
        return _syndication(handle)
    if method.startswith("nitter:"):
        return _nitter(method.split(":", 1)[1], handle)
    raise ValueError(method)


def _load():
    try:
        with open(STATE, encoding="utf-8") as f:
            st = json.load(f)
    except Exception:  # noqa: BLE001
        st = {}
    order = [m for m in st.get("order", []) if m in METHODS]
    st["order"] = order + [m for m in METHODS if m not in order]
    st.setdefault("accounts", {})
    return st


_state = None


def state():
    global _state
    if _state is None:
        _state = _load()
        _deep_check(_state)
    return _state


_cache = None
_fetched = 0
_blocked = set()  # способи, що відповіли «забагато запитів» у цьому запуску


def _cache_load():
    global _cache
    if _cache is None:
        try:
            with open(CACHE, encoding="utf-8") as f:
                _cache = json.load(f)
        except Exception:  # noqa: BLE001
            _cache = {}
    return _cache


def _to_cache(handle, got):
    _cache_load()[handle] = [dict(p, published=p["published"].strftime("%Y-%m-%dT%H:%M:%SZ")) for p in got]


def _from_cache(handle):
    out = []
    for p in _cache_load().get(handle, []):
        p = dict(p, published=datetime.fromisoformat(p["published"].replace("Z", "+00:00")))
        if datetime.now(UTC) - p["published"] < MAX_AGE:
            out.append(p)
    return out


def _now():
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _deep_check(st):
    """Раз на 12 годин: перевірити кожен спосіб і поставити робочі наперед (самовідновлення)."""
    global _fetched
    last = st.get("deep_checked")
    if last and datetime.now(UTC) - datetime.fromisoformat(last.replace("Z", "+00:00")) < DEEP_EVERY:
        return
    res = {}
    for m in METHODS:
        t0 = time.time()
        try:
            got = _run(m, "binance")
            n = len([p for p in got if datetime.now(UTC) - p["published"] < MAX_AGE])
            res[m] = {"ok": n > 0, "posts": n, "ms": int((time.time() - t0) * 1000)}
            if n and "binance" not in _cache_load():
                _to_cache("binance", [p for p in got if not p["retweet"]])
        except Exception as e:  # noqa: BLE001
            res[m] = {"ok": False, "error": str(e)[:80]}
    _fetched += 1
    working = sorted([m for m in METHODS if res[m]["ok"]], key=lambda m: res[m]["ms"])
    st["order"] = working + [m for m in st["order"] if m not in working]
    st["deep_checked"] = _now()
    st["methods"] = res
    print(f"[x]    глибока перевірка: працює {len(working)} з {len(METHODS)} способів: {', '.join(working) or 'жоден'}")


def _due(handle, handles):
    """Чи настала черга цього акаунта оновитись у цьому запуску (найдавніше оновлені першими)."""
    accs = state()["accounts"]
    order = sorted(handles, key=lambda h: accs.get(h, {}).get("tried") or "")
    return handle in order[:PER_RUN]


def posts(handle, handles=()):
    """Свіжі власні пости акаунта (без ретвітів). Пробує способи по черзі, запамʼятовує робочий.
    Якщо зараз не черга цього акаунта або X обмежив запити, повертає збережені пости."""
    global _fetched
    st = state()
    acc = st["accounts"].setdefault(handle, {})
    if _fetched >= PER_RUN or (handles and not _due(handle, handles)):
        return _from_cache(handle)
    if _fetched:
        time.sleep(PAUSE)
    _fetched += 1
    acc["tried"] = _now()
    errors = []
    for m in [m for m in st["order"] if m not in _blocked][:6]:
        try:
            got = _run(m, handle)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{m}: {str(e)[:60]}")
            if "429" in str(e):
                _blocked.add(m)
            continue
        fresh = [p for p in got if not p["retweet"] and datetime.now(UTC) - p["published"] < MAX_AGE]
        _to_cache(handle, fresh)
        acc.update(ok=True, method=m, posts=len(fresh), at=_now(), errors=[])
        if m != st["order"][0]:
            st["order"].remove(m)
            st["order"].insert(0, m)
        return fresh
    acc.update(ok=bool(_from_cache(handle)) and acc.get("ok", False), errors=errors[:3])
    print(f"[warn] X @{handle}: {'; '.join(errors[:2])} (беру збережені пости)")
    return _from_cache(handle)


def save():
    if _state is None:
        return
    accs = _state.get("accounts", {})
    # акаунт вважаємо робочим, якщо його вдалося прочитати за останні 6 годин
    lim = (datetime.now(UTC) - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ")
    _state["ok"] = sum(1 for a in accs.values() if a.get("ok") and (a.get("at") or "") >= lim)
    _state["total"] = len(accs)
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(_state, f, ensure_ascii=False, indent=1)
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump(_cache_load(), f, ensure_ascii=False)
