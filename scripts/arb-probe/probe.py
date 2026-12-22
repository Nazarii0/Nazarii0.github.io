import time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
U = """https://guest.api.arcadia.pinnacle.com/0.1/sports
https://guest.api.arcadia.pinnacle.com/0.1/sports/29/matchups?withSpecials=false
https://eu-offering-api.kambicdn.com/offering/v2018/ub/group.json?lang=en_GB&market=GB
https://eu-offering-api.kambicdn.com/offering/v2018/ubnl/listView/football.json?lang=en_GB&market=NL
https://gamma-api.polymarket.com/sports
https://api.sx.bet/sports
https://api.sx.bet/markets/active?pageSize=2
https://api.smarkets.com/v3/events/?limit=2
https://api.matchbook.com/edge/rest/lookups/sports
https://sports-api.cloudbet.com/pub/v2/odds/sports
https://betking.com.ua/
https://ggbet.ua/
https://www.vbet.ua/
https://beton.ua/
https://www.favbet.ua/
https://www.marathonbet.com/en/
https://1xbet.com/
https://22bet.com/
https://stake.com/
https://melbet.com/
https://www.bet365.com/
https://sports.bwin.com/en/sports
https://api.odds-api.io/v3/bookmakers
https://uacryptoinvest.com/sports-arbitrage""".split()
def go(u):
    t = time.time(); f = u
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json,text/html,*/*"}), timeout=15)
        b, c, f = r.read(3000000), r.status, r.geturl()
    except urllib.error.HTTPError as e: b, c = e.read(3000), e.code
    except Exception as e: b, c = repr(e).encode(), 0
    extra = ""
    if "bookmakers" in u:
        s = b.decode("utf8", "replace").lower(); extra = " ".join(f"{k}={k in s}" for k in ("gg.bet", "ggbet", "vbet", "betking", "beton", "favbet", "pinnacle"))
    return f"## {c} {len(b)}b {time.time()-t:.1f}s {u} -> {f if f != u else ''} {extra}\n   {b[:500]!r}"
with ThreadPoolExecutor(8) as p:
    for x in p.map(go, U): print(x, flush=True)
