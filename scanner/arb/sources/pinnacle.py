"""Pinnacle: відкриті дані їхнього сайту, без ключа. Неофіційно, може зникнути будь-коли.

Відповідь кешується до 15 хвилин, і її справжній вік пише заголовок Age. Час коефіцієнта беремо звідти,
тому застаріла ціна сама випаде з розрахунку, а не дасть вигадану вилку.
"""
from __future__ import annotations

import time

from ..models import FULL, HCAP, REG, RESULT, TOTAL, Event, Quote
from .base import Job, Source, iso

# id виду спорту -> (наш спорт, {період Pinnacle: наш період}). Хокей: 0 з овертаймом, 6 основний час.
SPORTS = {29: ("football", {0: REG}), 4: ("basketball", {0: FULL}), 33: ("tennis", {0: FULL}),
          19: ("hockey", {0: FULL, 6: REG}), 12: ("esports", {0: FULL})}


def decimal(american: int) -> float:
    return round(1 + (american / 100 if american > 0 else 100 / -american), 4)


class Pinnacle(Source):
    name, base = "pinnacle", "https://guest.api.arcadia.pinnacle.com/0.1"
    book = "Pinnacle"

    def jobs(self) -> list[Job]:
        return [Job(str(s), self.cfg.get("every", 60), lambda s=s: self.collect(s)) for s in SPORTS]

    async def collect(self, sport: int) -> list[Event]:
        games = await self.get(f"/sports/{sport}/matchups", withSpecials="false")
        async with self.http.get(f"{self.base}/sports/{sport}/markets/straight",
                                 params={"primaryOnly": "false", "withSpecials": "false"}) as r:
            r.raise_for_status()
            ts = time.time() - float(r.headers.get("Age") or 0)
            markets = await r.json()
        return self.parse(games, markets, sport, ts, time.time() + self.cfg.get("hours", 48) * 3600)

    def parse(self, games: list, markets: list, sport: int, ts: float, until: float) -> list[Event]:
        ours, periods = SPORTS[sport]
        events = {}
        for g in games:
            # parentId мають кутові, картки, лайв-копії: це інші ставки під тими самими назвами.
            if g.get("type") != "matchup" or g.get("parentId") or g.get("isLive") or iso(g["startTime"]) > until \
                    or g.get("units") not in ("Regular", "Sets", None):
                continue
            t = {p["alignment"]: p["name"] for p in g["participants"]}
            if "home" in t and "away" in t:
                events[g["id"]] = Event(self.name, str(g["id"]), ours, g["league"]["name"], t["home"], t["away"],
                                        iso(g["startTime"]))
        for m in markets:
            e, scope = events.get(m["matchupId"]), periods.get(m["period"])
            if not e or not scope or m.get("status", "open") != "open":
                continue
            for p in m["prices"]:
                side, line = p.get("designation"), p.get("points")
                if m["type"] == "moneyline":
                    market, k, line = RESULT, {"home": "H", "draw": "D", "away": "A"}.get(side), None
                elif ours in ("tennis", "esports") or line is None:
                    continue
                elif m["type"] == "total":
                    market, k = TOTAL, side
                elif m["type"] == "spread":
                    market, k = HCAP, side
                    line = -line if side == "away" else line
                else:
                    continue
                if k:
                    e.quotes.append(Quote("Pinnacle", market, scope, k, decimal(p["price"]), ts, line))
        return [e for e in events.values() if e.quotes]
