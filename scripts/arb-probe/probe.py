import asyncio, sys, collections, time
sys.path.insert(0, "scanner")
import aiohttp
from arb.sources.shuffle import Shuffle, SPORTS
async def main():
    async with aiohttp.ClientSession() as h:
        s = Shuffle({}, "", h); names = {}
        for c in SPORTS:
            t = time.time()
            try: ev = await s.collect(c)
            except Exception as e: print("##", c, repr(e)); continue
            print("##", c, len(ev), "quotes", sum(len(e.quotes) for e in ev), round(time.time() - t, 1), "s")
            for e in ev:
                g = collections.defaultdict(dict)
                for q in e.quotes: g[(q.market, q.scope, q.line)][q.outcome] = q.odds
                for k, v in g.items():
                    if len(v) >= 2 and "HD" not in v:
                        m = sum(1 / x for x in v.values()); names.setdefault((c, k[0], k[1], len(v)), []).append(m)
            for e in ev[:2]: print("##  ", e.home, "-", e.away, e.league, e.quotes[0].url, [(q.market, q.outcome, q.line, q.odds) for q in e.quotes][:8])
        for k, v in names.items(): print("## margin", k, len(v), round(min(v), 3), round(sorted(v)[len(v)//2], 3), round(max(v), 3))
asyncio.run(main())
