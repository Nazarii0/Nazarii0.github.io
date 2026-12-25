"""Smarkets: біржа ставок. Ціни читаються без входу. Документація: https://docs.smarkets.com"""
from __future__ import annotations

import asyncio
import re
import time

from ..models import FULL, REG, RESULT, TOTAL, Event, Quote
from .base import Job, Source, iso, num

RESULTS = {
    "football": {("WINNER_3_WAY", "Full-time result"): REG},
    "tennis": {("WINNER_2_WAY", "Match winner"): FULL},
    "basketball": {("WINNER_2_WAY", "Winner (including overtime)"): FULL},
    "hockey": {("WINNER_2_WAY", "Winner (including overtime & shootout)"): FULL,
               ("WINNER_3_WAY", "Winner (only regular time)"): REG},
}
TYPES = {"football_match": "football", "tennis_match": "tennis", "basketball_match": "basketball", "ice_hockey_match": "hockey"}


class Smarkets(Source):
    name, base = "smarkets", "https://api.smarkets.com/v3"
    book = "Smarkets"

    def __init__(self, *a) -> None:
        super().__init__(*a)
        self.catalog: dict[str, tuple[float, list, list, list]] = {}
        self.gate = asyncio.Lock()       # ліміт спільний для всіх видів спорту, тому запити йдуть по черзі

    def jobs(self) -> list[Job]:
        return [Job(t, self.cfg.get("every", 90), lambda t=t: self.collect(t)) for t in TYPES]

    async def collect(self, kind: str) -> list[Event]:
        async with self.gate:
            events, markets, contracts = await self.load(kind)
            quotes = {}
            now = time.time()
            ids = [m["id"] for m in markets]
            for i in range(0, len(ids), 100):
                quotes |= await self.get(f"/markets/{','.join(ids[i:i + 100])}/quotes/")
                await asyncio.sleep(3.2)                      # до 20 запитів цін на хвилину
            return self.parse(events, markets, contracts, quotes, TYPES[kind], now)

    async def load(self, kind: str) -> tuple[list, list, list]:
        """Список матчів і ринків міняється рідко, тому тримаємо його 15 хвилин."""
        old = self.catalog.get(kind)
        if old and time.time() - old[0] < 900:
            return old[1:]
        d = await self.get("/events/", type=kind, state="upcoming", limit=50, sort="start_datetime,id")
        events, sport = d["events"], TYPES[kind]
        markets, contracts = [], []
        for i in range(0, len(events), 25):
            ms = (await self.get(f"/events/{','.join(e['id'] for e in events[i:i + 25])}/markets/"))["markets"]
            markets += [m for m in ms if self.meaning(m, sport)]
        for i in range(0, len(markets), 100):
            contracts += (await self.get(f"/markets/{','.join(m['id'] for m in markets[i:i + 100])}/contracts/"))["contracts"]
        self.catalog[kind] = (time.time(), events, markets, contracts)
        return events, markets, contracts

    @staticmethod
    def meaning(m: dict, sport: str) -> tuple | None:
        t = m["market_type"]
        if (scope := RESULTS[sport].get((t["name"], m["name"]))):
            return RESULT, scope, None
        line = num(t.get("param"))
        if sport == "football" and t["name"] == "OVER_UNDER" and re.fullmatch(r"Over/under [\d.]+", m["name"]) and line in (1.5, 2.5, 3.5):
            return TOTAL, REG, line
        if sport == "hockey" and t["name"] == "REGULAR_TIME_OVER_UNDER" and line:
            return TOTAL, REG, line
        return None

    def parse(self, events: list, markets: list, contracts: list, quotes: dict, sport: str, now: float) -> list[Event]:
        out, by_market = {}, {}
        for raw in events:
            home, sep, away = raw["name"].partition(" vs ")
            if sep and raw.get("start_datetime"):
                out[raw["id"]] = Event(self.name, raw["id"], sport, "", home, away, iso(raw["start_datetime"]))
        for m in markets:
            if m["event_id"] in out and m["state"] == "open":
                by_market[m["id"]] = (out[m["event_id"]], self.meaning(m, sport))
        sides = {"HOME": "H", "DRAW": "D", "AWAY": "A", "OVER": "over", "UNDER": "under"}
        for c in contracts:
            if c["market_id"] not in by_market:
                continue
            e, (market, scope, line) = by_market[c["market_id"]]
            offers = (quotes.get(c["id"]) or {}).get("offers") or []
            k = sides.get(c["contract_type"]["name"])
            if not offers or not k:
                continue
            best = min(offers, key=lambda o: o["price"])       # ціна у сотих частках відсотка
            size = best["quantity"] / 1e4 * best["price"] / 1e4
            if size >= self.cfg.get("min_size", 20):
                e.quotes.append(Quote("Smarkets", market, scope, k, round(1e4 / best["price"], 4), now, line, round(size, 2),
                                      "GBP", self.cfg.get("commission", 0.02),
                                      f"https://smarkets.com/event/{e.id}"))
        return list(out.values())
