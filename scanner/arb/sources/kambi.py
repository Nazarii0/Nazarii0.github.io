"""Unibet (платформа Kambi): відкриті дані сайту, без ключа. Неофіційно, може зникнути будь-коли."""
from __future__ import annotations

import time

from ..models import FULL, HCAP, REG, RESULT, TOTAL, Event, Quote
from .base import Job, Source, iso

# Точна назва ринку -> (ринок, період). Невідомі назви пропускаємо.
LABELS = {
    "football": {"Full Time": (RESULT, REG), "Total Goals": (TOTAL, REG)},
    "tennis": {"Match Odds": (RESULT, FULL)},
    "esports": {"Match Odds": (RESULT, FULL)},
    "basketball": {"Moneyline - Including Overtime": (RESULT, FULL), "Total Points - Including Overtime": (TOTAL, FULL),
                   "Point Spread - Including Overtime": (HCAP, FULL)},
    "ice_hockey": {"Match Odds - Regular Time": (RESULT, REG), "Total Goals - Regular Time": (TOTAL, REG),
                   "Puck Line - Regular Time": (HCAP, REG)},
}
SIDES = {RESULT: {"OT_ONE": "H", "OT_CROSS": "D", "OT_TWO": "A"}, TOTAL: {"OT_OVER": "over", "OT_UNDER": "under"},
         HCAP: {"OT_ONE": "home", "OT_TWO": "away"}}


class Kambi(Source):
    name, base = "unibet", "https://eu-offering-api.kambicdn.com/offering/v2018/ub"
    book = "Unibet"

    def jobs(self) -> list[Job]:
        return [Job(s, self.cfg.get("every", 8 if self.cfg.get("live") else 45), lambda s=s: self.collect(s))
                for s in self.cfg.get("sports", list(LABELS))]

    async def collect(self, sport: str) -> list[Event]:
        data = await self.get(f"/listView/{sport}.json", lang="en_GB", market="GB", useCombined="true")
        now = time.time()
        return [e for raw in data.get("events", []) if (e := self.parse(raw, sport, now))]

    def parse(self, raw: dict, sport: str, now: float) -> Event | None:
        ev = raw["event"]
        live = ev.get("state") == "STARTED"
        if not ev.get("homeName") or not ev.get("awayName") or live and not self.cfg.get("live"):
            return None
        e = Event(self.name, str(ev["id"]), "hockey" if sport == "ice_hockey" else sport, ev.get("group", ""),
                  ev["homeName"], ev["awayName"], iso(ev["start"]), live)
        url = f"https://www.unibet.com/betting/sports/event/{ev['id']}"
        for b in raw.get("betOffers", []):
            known = LABELS[sport].get(b["criterion"].get("englishLabel"))
            if not known or b.get("suspended"):
                continue
            market, scope = known
            for o in b["outcomes"]:
                k = SIDES[market].get(o.get("type"))
                if not k or o.get("status") != "OPEN" or not o.get("odds"):
                    continue
                line = o["line"] / 1000 if market != RESULT and o.get("line") is not None else None
                if k == "away" and line is not None:
                    line = -line
                e.quotes.append(Quote("Unibet", market, scope, k, o["odds"] / 1000, now, line, url=url))
        return e
