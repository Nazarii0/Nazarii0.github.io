"""Разова перевірка (читання публічних даних без входу): формат Polymarket і Kalshi."""
import asyncio, json, time, aiohttp, collections
def cut(x, n=2600): return json.dumps(x, ensure_ascii=False)[:n]
iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
async def main():
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25)) as h:
        async def g(url, body=None, **p):
            t0 = time.time()
            async with (h.post(url, json=body) if body else h.get(url, params=p)) as r:
                t = await r.text()
                try: return r.status, json.loads(t), len(t), round(time.time() - t0, 1), dict(r.headers)
                except Exception: return r.status, t[:200], len(t), 0, {}
        G, K, now = "https://gamma-api.polymarket.com", "https://api.elections.kalshi.com/trade-api/v2", time.time()
        async def tag(s):
            st, d, *_ = await g(f"{G}/tags/slug/{s}"); i = d.get("id") if isinstance(d, dict) else None
            st, e, n, dt, hd = await g(G + "/events", tag_id=i, closed="false", limit=100, start_time_min=iso(now), start_time_max=iso(now + 48 * 3600))
            if not isinstance(e, list): print("## TAG", s, i, st, cut(e, 200)); return
            print("## TAG", s, i, st, len(e), n, dt, hd.get("Age"), hd.get("Cache-Control"), collections.Counter(m.get("sportsMarketType") for x in e for m in x["markets"]).most_common(9), "v2", sum(m.get("clobTokenIds") is None for x in e for m in x["markets"]))
            for x in e[:7]: print("    ", x["title"], "|", x.get("startTime"), x["slug"], [t["slug"] for t in x["tags"]], len(x["markets"]), [cut({k: m.get(k) for k in ("groupItemTitle", "outcomes", "line", "bestAsk", "bestBid")}, 230) for m in x["markets"] if m.get("sportsMarketType") in ("moneyline", "totals", "spreads")][:4])
        await asyncio.gather(*(tag(s) for s in ("soccer", "basketball", "tennis", "hockey", "esports", "nfl", "cfb", "nba", "nhl")))
        st, d, n, dt, _ = await g(G + "/markets/keyset", sports_market_types="moneyline", closed="false", limit=2)
        print("## MKEY", st, n, cut(d, 3500))
        st, d, n, dt, _ = await g(K + "/milestones", limit=500, minimum_start_date=iso(now), category="Sports")
        ms = d.get("milestones", []) if isinstance(d, dict) else []
        print("## KMILE", st, n, dt, len(ms), collections.Counter(m.get("type") for m in ms), cut(d if not ms else ms[:2], 1800))
        for m in ms[:400:8]: print("    ", m.get("type"), m.get("title"), m.get("start_date"), m.get("primary_event_tickers"), cut(m.get("related_event_tickers"), 260))
        st, d, n, dt, _ = await g(K + "/series", category="Sports")
        ser = [s for s in d["series"] if s["ticker"].endswith(("GAME", "MATCH", "SPREAD", "TOTAL")) and set(s.get("tags") or []) & {"Soccer", "Basketball", "Tennis", "Hockey", "Football", "Esports"}]
        print("## KSER", len(ser), collections.Counter(t for s in d["series"] for t in s.get("tags") or []).most_common(20)); print("    ", cut([s["ticker"] + ":" + s["title"] for s in ser if s["ticker"].endswith(("GAME", "MATCH"))], 9000))
        for s in ("KXNBASPREAD", "KXNBATOTAL", "KXNHLGAME", "KXNFLGAME", "KXATPMATCH", "KXATPCHALLENGERMATCH", "KXCS2GAME", "KXDOTA2GAME", "KXEPLTOTAL", "KXEPLSPREAD", "KXEUROLEAGUEGAME", "KXNHLTOTAL", "KXNCAAMBGAME"):
            st, d, n, dt, _ = await g(K + "/events", series_ticker=s, status="open", with_nested_markets="true", limit=100)
            ev = d.get("events", []) if isinstance(d, dict) else []
            print("## KEV", s, st, n, dt, len(ev))
            for e in ev[:2]: print("     E", e["event_ticker"], e["title"], "|", e.get("sub_title"), [(m["ticker"], m["title"], m["yes_sub_title"], m.get("floor_strike"), m["yes_ask_dollars"], m["no_ask_dollars"], m["yes_ask_size_fp"], m["close_time"], m["occurrence_datetime"]) for m in e.get("markets", [])[:3]], (e.get("markets") or [{}])[0].get("rules_primary", "")[:260])
        st, d, n, dt, _ = await g("https://api.elections.kalshi.com/trade-api/v2/exchange/status"); print("## KSTAT", st, d)
asyncio.run(main())
