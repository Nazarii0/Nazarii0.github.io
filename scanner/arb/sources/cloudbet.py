"""Cloudbet: офіційний API, ключ видає сама контора.

Документація: https://cloudbet.github.io/wiki/en/docs/sports/api/
"""
from __future__ import annotations

import time
from urllib.parse import parse_qs

from ..models import FULL, HCAP, REG, RESULT, TOTAL, Event, Quote
from .base import Job, Source, iso, num

# вид спорту -> {ринок Cloudbet: (наш ринок, наш період, потрібний період Cloudbet)}
FT, OT = {"ft"}, {"ft", "ot"}
MARKETS = {
    "soccer": ("football", {"soccer.match_odds": (RESULT, REG, FT), "soccer.asian_handicap": (HCAP, REG, FT),
                            "soccer.total_goals": (TOTAL, REG, FT)}),
    "basketball": ("basketball", {"basketball.moneyline": (RESULT, FULL, OT), "basketball.handicap": (HCAP, FULL, OT),
                                  "basketball.totals": (TOTAL, FULL, OT)}),
    "tennis": ("tennis", {"tennis.winner": (RESULT, FULL, FT)}),
}


class Cloudbet(Source):
    name, base, env = "cloudbet", "https://sports-api.cloudbet.com/pub/v2/odds", "CLOUDBET_API_KEY"
    book = "Cloudbet"

    def headers(self) -> dict:
        return {"X-API-Key": self.key, "accept": "application/json"}

    def jobs(self) -> list[Job]:
        out = []
        for s in self.cfg.get("sports", list(MARKETS)):
            out.append(Job(f"{s}/pre", self.cfg.get("every", 45), lambda s=s: self.collect(s, False)))
            if self.cfg.get("live", False):
                out.append(Job(f"{s}/live", self.cfg.get("every_live", 5), lambda s=s: self.collect(s, True)))
        return out

    async def collect(self, sport: str, live: bool) -> list[Event]:
        now = int(time.time())
        window = {} if live else {"from": now, "to": now + self.cfg.get("hours", 36) * 3600}
        data = await self.get("/events", sport=sport, live=str(live).lower(), markets=list(MARKETS[sport][1]),
                              limit=self.cfg.get("max_events", 1000), **window)
        return [e for c in data.get("competitions", []) for raw in c.get("events", [])
                if (e := self.parse(raw, sport, c.get("name", ""), time.time()))]

    def parse(self, raw: dict, sport: str, league: str, now: float) -> Event | None:
        live = raw.get("status") == "TRADING_LIVE"
        if not raw.get("home") or not raw.get("away") or raw.get("status") not in ("TRADING", "TRADING_LIVE"):
            return None
        ours, markets = MARKETS[sport]
        e = Event(self.name, str(raw["id"]), ours, league, raw["home"]["name"], raw["away"]["name"],
                  iso(raw.get("startTime") or raw["cutoffTime"]), live)
        for key, (market, scope, period) in markets.items():
            for sub, body in ((raw.get("markets") or {}).get(key, {}).get("submarkets") or {}).items():
                if set(parse_qs(sub).get("period", [])) != period:
                    continue
                for s in body.get("selections", []):
                    if s.get("status") != "SELECTION_ENABLED" or s.get("side", "BACK") != "BACK" or not num(s.get("price")):
                        continue
                    p = parse_qs(s.get("params") or "")
                    line = num((p.get("handicap") or p.get("total") or [None])[0])
                    outcome = {"home": "H", "draw": "D", "away": "A"}.get(s["outcome"]) if market == RESULT else s["outcome"]
                    if outcome:
                        e.quotes.append(Quote("Cloudbet", market, scope, outcome, float(s["price"]), now, line))
        return e
