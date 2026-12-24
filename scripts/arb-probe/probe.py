"""Разова перевірка (читання публічних даних без входу): Polymarket, Kalshi, Duel, BC.Game, CSGOEmpire, Roobet."""
import asyncio, json, time, aiohttp
def cut(x, n=2600): return json.dumps(x, ensure_ascii=False)[:n]
async def main():
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25)) as h:
        async def g(name, url, n=1500, body=None, pick=None, **p):
            try:
                async with (h.post(url, json=body) if body else h.get(url, params=p)) as r:
                    t = await r.text()
                    try: d = json.loads(t); t = cut(pick(d) if pick else d, n)
                    except Exception as e: d, t = None, f"({type(e).__name__} {e}) " + t[:300].replace("\n", " ")
                    print(f"## {name} {r.status}\n    {t[:n]}")
                    return d if r.status == 200 else None
            except Exception as e: print("##", name, "ERR", type(e).__name__, e)
        G, K = "https://gamma-api.polymarket.com", "https://api.elections.kalshi.com/trade-api/v2"
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        await asyncio.gather(
            g("PM sports", G + "/sports", 1500, pick=lambda d: [(x.get("sport"), x.get("tags"), x.get("series")) for x in d]),
            g("PM list", G + "/events", 6000, tag_id=100639, closed="false", limit=60, order="startTime", ascending="true", start_time_min=now,
              pick=lambda d: [(e["title"], e.get("startTime"), e.get("live"), [t["slug"] for t in e.get("tags", [])][:5], len(e["markets"]), sorted({str(m.get("sportsMarketType")) for m in e["markets"]})[:8]) for e in d]),
            g("KS series", K + "/series", 3000, category="Sports", pick=lambda d: [len(d["series"]), [(s["ticker"], s["title"], s.get("fee_type"), s.get("fee_multiplier")) for s in d["series"] if s["ticker"].endswith(("GAME", "MATCH"))][:90]]),
            g("KS nba", K + "/events", 3500, series_ticker="KXNBAGAME", status="open", with_nested_markets="true", limit=1),
            g("KS epl", K + "/events", 4500, series_ticker="KXEPLGAME", status="open", with_nested_markets="true", limit=1),
            *(g("SITE " + u, u, 300) for u in ("https://duel.com/sports", "https://bc.game/sports", "https://csgoempire.com/match-betting", "https://roobet.com/sports")))
        ev = await g("PM one", G + "/events", 200, tag_id=100639, closed="false", limit=8, order="volume24hr", ascending="false")
        for e in ev or []:
            print("## EV", e["title"], e.get("startTime"), e.get("gameId"), [t["slug"] for t in e["tags"]])
            for m in e["markets"][:14]:
                print("    ", cut({k: m.get(k) for k in ("question", "groupItemTitle", "sportsMarketType", "line", "outcomes", "outcomePrices", "bestBid", "bestAsk", "gameStartTime", "liquidityClob", "feeSchedule", "feesEnabled", "acceptingOrders")}, 700))
            print("     D:", (e["markets"][0].get("description") or "")[:900].replace("\n", " "))
        toks = [t for e in (ev or [])[:2] for m in e["markets"][:2] for t in json.loads(m["clobTokenIds"] or "[]")]
        await g("PM books", "https://clob.polymarket.com/books", 1500, [{"token_id": t} for t in toks[:4]])
asyncio.run(main())
