import asyncio, collections, sys, time
sys.path.insert(0, "scanner")
import aiohttp
from arb.sources.kalshi import Kalshi, KINDS, SERIES
from arb.sources.base import iso
async def main():
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40)) as http:
        k = Kalshi({}, "", http); k.jobs(); now = time.time(); cur = None; c = collections.Counter(); un = collections.Counter()
        for page in range(12):
            d = await k.ask("/milestones", limit=500, category="Sports", minimum_start_date=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), cursor=cur)
            ds = [iso(m["start_date"]) for m in d["milestones"]]
            print("## page", page, len(ds), "sorted", ds == sorted(ds), ds and round((min(ds) - now) / 3600), ds and round((max(ds) - now) / 3600))
            for m in d["milestones"]:
                if iso(m["start_date"]) < now + 48 * 3600:
                    c[m["type"], page] += 1
                    if m["type"] == "esports_match" or m["type"] not in KINDS: un[m["type"], *(t.split("-")[0] for t in (m.get("related_event_tickers") or [])[:6])] += 1
            cur = d.get("cursor")
            if not cur: break
        print("## types", c); print("## un", un.most_common(40))
asyncio.run(main())
