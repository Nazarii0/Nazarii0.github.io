"""Проганяє сканер на справжніх даних 100 секунд і друкує підсумок."""
import asyncio, collections, logging, os, sys, time
sys.path.insert(0, "scanner")
import aiohttp
from arb.__main__ import SOURCES
from arb.engine import Engine
from arb.calc import drop_broken
logging.basicConfig(level=logging.WARNING, format="LOG %(message)s")
FREE = ["vbet", "polymarket", "kalshi", "unibet", "matchbook", "smarkets"]
import arb.sources.kalshi as K
_g = K.Kalshi.load_catalog
async def timed(self):
    t = time.time()
    try: return await _g(self)
    finally: print("## KALSHI list", round(time.time() - t), "s", len(self.catalog), "games", sum(len(p) for _, p in self.catalog.values()), "markets")
K.Kalshi.load_catalog = timed
_a = K.Kalshi.ask; calls = collections.Counter()
async def ask(self, path, **p):
    calls[path] += 1; return await _a(self, path, **p)
K.Kalshi.ask = ask
async def main():
    e = Engine({"min_profit": -1.0, "max_age_prematch": 900 if os.environ.get("LOOSE") else 180, "max_age_live": 15})
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40)) as http:
        ts = [asyncio.create_task(c({"live": True, "enabled": True}, "", http).run(e)) for c in SOURCES if c.name in FREE]
        t0 = time.time()
        while time.time() - t0 < 110:
            await asyncio.sleep(10); t = time.perf_counter(); e.recompute(); d = time.perf_counter() - t
        for t in ts: t.cancel()
    import resource; print("## RSS MB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
    u = {q.book: q.url for v in e.parts.values() for x in v for q in x.quotes if q.book in ("Kalshi", "Polymarket")}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as h:
        for b, x in u.items():
            async with h.get(x) as r: t = await r.text(); print("## URL", x, r.status, r.url, t[t.find("<title"):][:120])
    print("## calc", round(d, 2), "s", e.stats)
    for n in FREE:
        ev = [x for (s, _), v in e.parts.items() if s == n for x in v]; q = [y for x in ev for y in x.quotes]
        kept = sum(len(drop_broken(x.quotes)) for x in ev)
        print("## SRC", n, e.status.get(n), "events", collections.Counter((x.sport, x.live) for x in ev), "quotes", len(q), "kept", kept, "leagues", collections.Counter(x.league for x in ev).most_common(12) if n == "kalshi" else "", "oldest", round(time.time() - min((y.ts for y in q), default=0)))
    print("## calls", calls)
    by = collections.defaultdict(set); sz = collections.Counter()
    for m in e.matcher.matches.values():
        by[len(m.members)].add(m.id)
        srcs = sorted({s for s, _ in m.members})
        for i, a in enumerate(srcs):
            for b in srcs[i + 1:]: sz[a, b] += 1
    print("## matches by number of sources", {k: len(v) for k, v in sorted(by.items())}); print("## pairs", dict(sz))
    pairs = [m.names for m in e.matcher.matches.values() if len({(a.lower(), b.lower()) for a, b in m.names}) > 1]
    print("## name variants"); [print("   ", x) for x in pairs[:70]]
    a = e.sorted(); print("## NEAR", [(x.profit, x.home, x.legs[0].quote.book, x.legs[1].quote.url) for x in e.near]); print("## ARBS", len(a), "suspicious", sum(x.suspicious for x in a), "live", sum(x.live for x in a))
    ua = {"VBET", "Betking", "Beton"}; u = [x for x in a if {l.quote.book for l in x.legs} <= ua]; print("## UA-only arbs", len(u))
    for x in u[:15] + a[:30]:
        print("   ", x.profit, "LIVE" if x.live else "pre", x.sport, x.home, "-", x.away, time.strftime("%d %H:%M", time.gmtime(x.start)), x.scope, "|", " + ".join(f"{l.quote.book} {l.label} {l.quote.odds}" for l in x.legs))
    # Однакова ставка в різних конторах має коштувати приблизно однаково: різкі розбіжності видають помилку розбору.
    g = collections.defaultdict(dict)
    for ev in e.parts.values():
        for x in ev:
            r = e.matcher.assign(x)
            if r and not x.live:
                from arb.calc import flip
                for y in drop_broken(x.quotes):
                    y = flip(y) if r[1] else y; g[r[0].id, y.market, y.scope, y.outcome, y.line][y.book] = y.odds
    dev = collections.defaultdict(list); worst = []
    for k, v in g.items():
        if len(v) >= 3:
            med = sorted(1 / o for o in v.values())[len(v) // 2]
            for b, o in v.items():
                dev[b, k[1], k[2]].append(abs(1 / o - med)); worst.append((abs(1 / o - med), k, v))
    print("## mean deviation from median probability"); [print("   ", k, len(v), round(sum(v) / len(v), 4), "max", round(max(v), 3)) for k, v in sorted(dev.items())]
    print("## worst"); [print("   ", round(w, 3), e.matcher.matches[k[0]].names[:3] if k[0] in e.matcher.matches else k[0], k[1:], v) for w, k, v in sorted(worst, key=lambda z: -z[0])[:16]]
asyncio.run(main())
