import json, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
def get(u, h=False):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"}), timeout=25)
        b = r.read(); d = json.loads(b); hd = {k.lower(): v for k, v in r.headers.items()}
        print("## 200", len(b), u[:170], {k: hd[k] for k in hd if k in ("age", "date", "expires", "last-modified", "cache-control", "x-cache", "cf-cache-status", "etag", "via") or "ratelimit" in k}, flush=True); return d
    except urllib.error.HTTPError as e: print("##", e.code, u[:170], e.read(200))
    except Exception as e: print("## ERR", u[:170], repr(e)[:200])
def show(x, n=1500): print("  ", json.dumps(x, ensure_ascii=False)[:n], flush=True)
P = "https://guest.api.arcadia.pinnacle.com/0.1"
def pin(_=0):
    d = get(P + "/sports/29/markets/straight?primaryOnly=true&withSpecials=false") or []
    return {(m["matchupId"], m["key"]): m["version"] for m in d}
a = pin(); t0 = time.time()
M = "https://api.matchbook.com/edge/rest/events?states=open&include-prices=true&odds-type=DECIMAL&price-depth=1&exchange-type=back-lay&side=back&currency=EUR&per-page=20&market-per-page=8"
now = int(time.time())
for s in (15, 9, 4, 6):
    d = get(f"{M}&sport-ids={s}&after={now}&before={now+129600}") or {}
    ev = d.get("events", []); print("   total", d.get("total"), len(ev), sorted({(m["name"], m["market-type"], m.get("handicap") is not None) for e in ev for m in e["markets"]})[:14])
    for e in ev[:1]:
        for m in e["markets"][:5]: show([e["name"], e["start"], m["name"], m["market-type"], m.get("handicap"), m.get("asian-handicap"), [(r["name"], r.get("handicap"), r.get("asian-handicap"), [(p["odds"], p["available-amount"], p["side"]) for p in r["prices"][:2]]) for r in m["runners"]]], 700)
S = "https://api.smarkets.com/v3"
for t in ("football_match", "tennis_match", "basketball_match", "ice_hockey_match", "esports_match"):
    d = get(f"{S}/events/?type={t}&state=upcoming&limit=100&sort=start_datetime,id") or {}
    ev = d.get("events", []); print("  ", t, len(ev), [(e["name"], e["start_datetime"]) for e in ev[:2]])
    if ev:
        ms = (get(f"{S}/events/{','.join(e['id'] for e in ev[:50])}/markets/") or {}).get("markets", [])
        c = {}
        for m in ms: k = (m["name"], json.dumps(m["market_type"])); c[k] = c.get(k, 0) + 1
        print("  ", len(ms), sorted(c.items(), key=lambda x: -x[1])[:14])
for i in range(3):
    time.sleep(max(0, t0 + 40 * (i + 1) - time.time())); b = pin(); print("  PIN changed after", round(time.time() - t0), sum(1 for k in a if k in b and a[k] != b[k]), "of", len(a), "new", len(set(b) - set(a)))
