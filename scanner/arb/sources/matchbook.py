"""Matchbook: біржа ставок. Ціни читаються без входу. Документація: https://developers.matchbook.com"""
from __future__ import annotations

import re
import time

from ..models import FULL, HCAP, REG, RESULT, TOTAL, Event, Quote
from ..names import similarity
from .base import Job, Source, iso, num

SPORTS = {15: "football", 9: "tennis", 4: "basketball", 6: "hockey"}
RESULTS = {"football": {"Match Odds": REG}, "tennis": {"Moneyline": FULL, "Match Odds": FULL},
           "basketball": {"Moneyline": FULL}, "hockey": {"Moneyline": FULL, "Match Odds (Excluding OT)": REG}}


class Matchbook(Source):
    name, base = "matchbook", "https://api.matchbook.com/edge/rest"
    book = "Matchbook"

    def jobs(self) -> list[Job]:
        return [Job(str(s), self.cfg.get("every", 45), lambda s=s: self.collect(s)) for s in SPORTS]

    async def collect(self, sport: int) -> list[Event]:
        out, offset, now = [], 0, int(time.time())
        while True:
            d = await self.get("/events", **{
                "sport-ids": sport, "states": "open", "include-prices": "true", "odds-type": "DECIMAL", "side": "back",
                "price-depth": 1, "exchange-type": "back-lay", "currency": "EUR", "per-page": 20, "offset": offset,
                "after": now, "before": now + self.cfg.get("hours", 48) * 3600})
            events = d.get("events", [])
            out += [e for raw in events if (e := self.parse(raw, SPORTS[sport], time.time()))]
            offset += 20
            if not events or offset >= d.get("total", 0) or offset >= 400:
                return out

    def parse(self, raw: dict, sport: str, now: float) -> Event | None:
        # «A vs B»: перші господарі. «A at B»: господарі другі.
        parts = re.split(r" (vs|at) ", raw["name"])
        if len(parts) != 3 or raw.get("in-running-flag"):
            return None
        home, away = (parts[0], parts[2]) if parts[1] == "vs" else (parts[2], parts[0])
        e = Event(self.name, str(raw["id"]), sport, "", home, away, iso(raw["start"]))
        base = REG if sport == "football" else FULL
        for m in raw.get("markets", []):
            name = m["name"]
            if m.get("status") != "open" or m.get("live"):
                continue
            for r in m["runners"]:
                best = max((p for p in r.get("prices", []) if p["side"] == "back"), key=lambda p: p["decimal-odds"], default=None)
                if not best or r.get("status") != "open" or best["available-amount"] < self.cfg.get("min_size", 20):
                    continue
                label, line, scope = r["name"], num(r.get("handicap")), base
                if name in RESULTS[sport]:
                    market, scope, line = RESULT, RESULTS[sport][name], None
                    k = "D" if label.lower() in ("draw", "the draw") else self.side(label, home, away, "H", "A")
                elif sport == "tennis" or line is None:
                    continue
                elif name == "Total":
                    market, k = TOTAL, label.split()[0].lower()
                elif name == "Handicap":
                    market = HCAP
                    team, _, shown = label.rpartition(" ")
                    k = self.side(team, home, away, "home", "away")
                    if num(shown.strip("()")) != line:
                        continue
                    line = -line if k == "away" else line
                else:
                    continue
                if k:
                    e.quotes.append(Quote("Matchbook", market, scope, k, best["decimal-odds"], now, line,
                                          round(best["available-amount"], 2), "EUR", self.cfg.get("commission", 0.02)))
        return e

    @staticmethod
    def side(label: str, home: str, away: str, h: str, a: str) -> str | None:
        x, y = similarity(label, home), similarity(label, away)
        return h if x > y else a if y > x else None
