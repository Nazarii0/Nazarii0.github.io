"""Віддає вилки сайту: /api/arbs (знімок), /api/stream (миттєві оновлення), /api/health."""
from __future__ import annotations

import asyncio
import json
import time

from aiohttp import web

from .bot import Bot
from .engine import Engine
from .models import SPORTS, Arb


def pack(a: Arb) -> dict:
    return {
        "id": a.id, "match": a.match_id, "sport": a.sport, "league": a.league, "home": a.home, "away": a.away, "start": int(a.start),
        "live": a.live, "market": a.market, "scope": a.scope, "profit": a.profit, "notes": a.notes,
        "suspicious": a.suspicious, "max": a.max_total, "seen": int(a.first_seen),
        "legs": [{"book": x.quote.book, "label": x.label, "odds": x.quote.odds, "net": round(x.quote.net, 4),
                  "limit": x.quote.max_stake, "cur": x.quote.currency, "ts": round(x.quote.ts, 1), "since": int(x.quote.since or x.quote.ts),
                  "url": x.quote.url if x.quote.url.startswith("https://") else ""} for x in a.legs],
    }


class Api:
    def __init__(self, engine: Engine, origins: list[str], demo: bool = False, bot: Bot | None = None, limit: int = 300) -> None:
        self.engine, self.origins, self.demo, self.limit = engine, set(origins), demo, limit
        self.bot, self.clients = bot, 0
        self._cache: tuple[int, str] = (-1, "")

    def body(self) -> str:
        """Один готовий текст на всіх відвідувачів: сервер не рахує те саме двічі."""
        e = self.engine
        if self._cache[0] != e.version:
            self._cache = (e.version, json.dumps({
                "now": round(time.time(), 1), "demo": self.demo, "sports": SPORTS, "stats": e.stats,
                "live": e.live, "rates": e.rates, "bot": self.bot.name if self.bot else "", "near": [pack(a) for a in e.near],
                "sources": [{"name": e.titles.get(n, n), "ok": s["ok"], "updated": int(s["updated"]), "events": s["events"]}
                            for n, s in sorted(e.status.items())],
                "arbs": [pack(a) for a in e.sorted()[:self.limit]],
            }, ensure_ascii=False, separators=(",", ":")))
        return self._cache[1]

    def cors(self, req: web.Request) -> dict:
        o = req.headers.get("Origin", "")
        return {"Access-Control-Allow-Origin": o, "Vary": "Origin"} if o in self.origins else {}

    async def arbs(self, req: web.Request) -> web.Response:
        return web.Response(text=self.body(), content_type="application/json",
                            headers={"Cache-Control": "no-store", **self.cors(req)})

    async def telegram(self, req: web.Request) -> web.Response:
        """Фільтри сповіщень. Приймаємо лише запити з нашого сайту."""
        if not self.bot or not self.bot.name or not self.cors(req):
            raise web.HTTPNotFound()
        try:
            body = json.loads(await req.text())
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise web.HTTPBadRequest()
        return web.json_response(self.bot.web(body), headers={"Cache-Control": "no-store", **self.cors(req)})

    async def health(self, req: web.Request) -> web.Response:
        now = time.time()
        ok = any(s["ok"] and now - s["updated"] < 900 for s in self.engine.status.values())
        return web.json_response({"ok": ok, "clients": self.clients, "stats": self.engine.stats,
                                  "sources": self.engine.status}, status=200 if ok else 503)

    async def stream(self, req: web.Request) -> web.StreamResponse:
        if self.clients >= 500:
            raise web.HTTPServiceUnavailable()
        res = web.StreamResponse(headers={"Content-Type": "text/event-stream", "Cache-Control": "no-store",
                                          "X-Accel-Buffering": "no", **self.cors(req)})
        await res.prepare(req)
        self.clients += 1
        sent = -1
        try:
            while True:
                if sent != self.engine.version:
                    sent = self.engine.version
                    await asyncio.wait_for(res.write(f"data: {self.body()}\n\n".encode()), 10)
                async with self.engine.changed:
                    await self.engine.changed.wait()
        except (ConnectionResetError, TimeoutError):
            pass
        finally:
            self.clients -= 1
        return res

    def app(self) -> web.Application:
        app = web.Application(client_max_size=8192)
        app.add_routes([web.get("/api/arbs", self.arbs), web.get("/api/stream", self.stream),
                        web.get("/api/health", self.health), web.post("/api/telegram", self.telegram)])
        return app
