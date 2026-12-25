import asyncio, sys, time, logging, collections
sys.path.insert(0, "scanner"); logging.basicConfig(level=30)
import aiohttp
from arb.sources.polymarket import Polymarket
async def main():
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25)) as h:
        p = Polymarket({}, "", h); p.jobs(); t = time.time()
        await p.load_catalog(); print("## list", round(time.time() - t, 1), "s", len(p.catalog), "note", p.note, {k: len(v) for k, v in p.games.items()})
        t = time.time(); ev = await p.collect(); print("## prices", round(time.time() - t, 1), "s", len(ev), "with quotes", sum(bool(e.quotes) for e in ev), "tokens", sum(len(x) for _, x in p.catalog))
        print("## void", collections.Counter((e.sport, q.market, q.outcome, q.void) for e in ev for q in e.quotes).most_common(45))
asyncio.run(main())
# 2
