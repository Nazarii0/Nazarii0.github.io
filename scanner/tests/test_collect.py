"""Повний шлях запитів на підставному сервері: сторінки, пачки, ключі, помилки."""
import asyncio
import time

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer

from arb.engine import Engine
from arb.sources.odds_api_io import OddsApiIo
from arb.sources.sxbet import SxBet

NOW = time.time()


def serve(routes, cls, cfg, check):
    async def go():
        app = web.Application()
        app.add_routes([web.get(p, h) for p, h in routes.items()])
        async with TestServer(app) as srv, aiohttp.ClientSession() as http:
            s = cls(cfg, "secret", http)
            s.base = str(srv.make_url("")).rstrip("/")
            await check(s)
    asyncio.run(go())


def test_odds_api_io_batches():
    asked = []

    async def events(r):
        assert r.query["apiKey"] == "secret" and r.query["sport"] == "football"
        return web.json_response([{"id": i} for i in range(23)])

    async def multi(r):
        ids = r.query["eventIds"].split(",")
        asked.append(len(ids))
        return web.json_response([{"id": i, "home": "A", "away": "B", "date": "2026-12-25T15:00:00Z", "status": "pending",
                                   "bookmakers": {"GG.bet": [{"name": "ML", "odds": [{"home": "2", "draw": "3", "away": "4"}]}]}}
                                  for i in ids])

    async def check(s):
        out = await s.collect("football", "pending")
        assert asked == [10, 10, 3] and len(out) == 23 and len(out[0].quotes) == 3
    serve({"/events": events, "/odds/multi": multi}, OddsApiIo, {"bookmakers": ["GG.bet"]}, check)


def test_sxbet_pages_and_batches():
    def market(i):
        return {"marketHash": f"0x{i}", "type": 226, "outcomeOneName": "Boston Celtics", "teamOneName": "Boston Celtics",
                "teamTwoName": "Denver Nuggets", "sportLabel": "Basketball", "sportXeventId": f"L{i}", "gameTime": NOW + 60}

    async def active(r):
        page = int(r.query.get("paginationKey", 0))
        return web.json_response({"data": {"markets": [market(page * 50 + i) for i in range(50)],
                                           "nextKey": str(page + 1) if page < 2 else None}})

    async def best(r):
        assert r.headers["x-sx-api-key"] == "secret"
        hs = r.query["marketHashes"].split(",")
        assert len(hs) <= 100
        return web.json_response({"data": {"bestOdds": [{"marketHash": h, "outcomeTwo": None, "outcomeOne": {
            "percentageOdds": str(5 * 10**19), "size": "90000000"}} for h in hs]}})

    async def check(s):
        out = await s.collect()
        assert len(out) == 150 and out[0].quotes[0].odds == 2
    serve({"/markets/active": active, "/orders-v3/odds/best": best}, SxBet, {}, check)


def test_failure_is_shown_without_key():
    async def bad(r):
        return web.Response(status=401, text=f"bad key {r.query['apiKey']}")

    async def check(s):
        e = Engine({})
        t = asyncio.create_task(s.run(e))
        await asyncio.sleep(.3)
        t.cancel()
        st = e.status["odds-api.io"]
        assert not st["ok"] and "401" in st["error"] and "secret" not in st["error"]
    serve({"/events": bad}, OddsApiIo, {"bookmakers": ["X"], "sports": ["football"]}, check)
