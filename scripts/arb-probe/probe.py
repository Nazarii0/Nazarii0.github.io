import json, time, urllib.error, urllib.request
def get(u):
    t = time.time()
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"}), timeout=25)
        b = r.read(); print(f"## 200 {len(b)}b {time.time()-t:.1f}s {u[:230]} cache={r.headers.get('cache-control')} rl={[v for k, v in r.headers.items() if 'ratelimit' in k.lower()]}"); return json.loads(b)
    except urllib.error.HTTPError as e: print("##", e.code, u[:230], e.read(200)); return None
    except Exception as e: print("## ERR", u[:230], repr(e)[:200]); return None
def show(x, n=2600): print("  ", json.dumps(x, ensure_ascii=False)[:n], flush=True)
P = "https://guest.api.arcadia.pinnacle.com/0.1"
sp = get(P + "/sports"); show([(s["id"], s["name"], s["matchupCount"]) for s in sp if s["matchupCount"]], 1500)
for sid in (29, 33, 4, 19, 12):
    mu = get(f"{P}/sports/{sid}/matchups?withSpecials=false&brandId=0") or []
    mk = get(f"{P}/sports/{sid}/markets/straight?primaryOnly=false&withSpecials=false") or []
    print("  ", sid, len(mu), len(mk))
    if sid in (29, 33): show(next((m for m in mu if not m.get("parent")), None)); show([m for m in mu if m.get("parent")][:1], 1800)
    if mk and mu:
        ids = {m["id"] for m in mu}; one = next((m["matchupId"] for m in mk if m["matchupId"] in ids), None)
        xs = [m for m in mk if m["matchupId"] == one]; show(xs[:1], 700); show([(m["key"], m["period"], m["type"], m.get("status"), m.get("isAlternate")) for m in xs], 900)
        show(sorted({(str(m.get("type")), m.get("units"), m.get("parentId") is not None) for m in mu}), 600)
K = "https://eu-offering-api.kambicdn.com/offering/v2018/ub"
for s in ("football", "tennis", "basketball", "ice_hockey", "esports"):
    d = get(f"{K}/listView/{s}.json?lang=en_GB&market=GB&useCombined=true") or {}
    ev = d.get("events", []); print("  ", s, len(ev), [len(e.get("betOffers", [])) for e in ev[:8]])
    if ev and s in ("football", "basketball"): show(next((e for e in ev if len(e["betOffers"]) > 1), ev[0]), 3800)
    c = {}
    for e in ev:
        for b in e["betOffers"]: c[(b["criterion"]["englishLabel"], b["betOfferType"]["name"], b["criterion"].get("lifetime"))] = c.get((b["criterion"]["englishLabel"], b["betOfferType"]["name"], b["criterion"].get("lifetime")), 0) + 1
    print("  ", c)
if ev: show(get(f"{K}/betoffer/event/{ev[0]['event']['id']}.json?lang=en_GB&market=GB"), 600)
S = "https://api.smarkets.com/v3"
d = get(S + "/events/?type=football_match&state=upcoming&limit=20&sort=start_datetime,id&with_new_type=true") or {}
show(d.get("events", [])[:1], 1200); print("  ", d.get("pagination")); ids = ",".join(e["id"] for e in d.get("events", [])[:20])
if ids:
    m = (get(f"{S}/events/{ids}/markets/?limit_by_event=5") or {}).get("markets", []); show(m[:1], 1500); print("  ", sorted({(x.get("name"), str(x.get("market_type"))) for x in m})[:25])
    mi = ",".join(x["id"] for x in m[:10])
    show((get(f"{S}/markets/{mi}/contracts/") or {}).get("contracts", [])[:3], 1600); show(get(f"{S}/markets/{mi}/quotes/"), 700)
M = "https://api.matchbook.com/edge/rest"
d = get(M + "/events?sport-ids=15&per-page=3&states=open&include-prices=true&odds-type=DECIMAL&price-depth=1&exchange-type=back-lay&market-per-page=4") or {}
print("  ", d.get("total")); show(d.get("events", [])[:2], 5000)
show([(s["name"], s["id"]) for s in (get(M + "/lookups/sports?per-page=60") or {}).get("sports", [])], 1500)
d = get("https://api.sx.bet/markets/active?pageSize=50&sportIds=5") or {}
show([(m["type"], m["outcomeOneName"], m["outcomeTwoName"], m.get("line"), m["teamOneName"]) for m in d.get("data", {}).get("markets", [])], 1800); print("  ", d.get("data", {}).get("nextKey"))
h = [m["marketHash"] for m in d.get("data", {}).get("markets", [])][:3]
if h: show(get("https://api.sx.bet/orders-v3/odds/best?showTakerPerspective=true&marketHashes=" + ",".join(h)), 700)
