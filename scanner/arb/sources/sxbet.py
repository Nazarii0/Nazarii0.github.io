"""SX Bet: біржа ставок з офіційним API. Комісія 1% з виграшу.

Документація: https://docs.sx.bet
"""
from __future__ import annotations

import time

from ..models import FULL, HCAP, REG, RESULT, TOTAL, Event, Quote
from ..names import similarity
from .base import Job, Source

SPORT = {"soccer": "football", "basketball": "basketball", "hockey": "hockey", "ice hockey": "hockey",
         "tennis": "tennis", "baseball": "baseball", "e sports": "esports", "esports": "esports"}
SCALE = 10 ** 20
USDC = 10 ** 6


class SxBet(Source):
    name, base, env = "sx.bet", "https://api.sx.bet", "SXBET_API_KEY"
    book = "SX Bet"

    def headers(self) -> dict:
        return {"x-sx-api-key": self.key}

    def jobs(self) -> list[Job]:
        return [Job("all", self.cfg.get("every", 20), self.collect)]

    async def collect(self) -> list[Event]:
        markets, page = [], None
        for _ in range(self.cfg.get("max_pages", 60)):
            data = (await self.get("/markets/active", pageSize=50, paginationKey=page))["data"]
            markets += data.get("markets", [])
            page = data.get("nextKey")
            if not page:
                break
        until = time.time() + self.cfg.get("hours", 36) * 3600
        plan = {m["marketHash"]: (m, p) for m in markets if m["gameTime"] <= until and (p := self.plan(m))}
        events: dict[str, Event] = {}
        hashes = list(plan)
        for i in range(0, len(hashes), 100):
            data = (await self.get("/orders-v3/odds/best", marketHashes=",".join(hashes[i:i + 100]),
                                   showTakerPerspective="true"))["data"]
            now = time.time()
            for b in data.get("bestOdds", []):
                if b["marketHash"] in plan:
                    self.add(events, *plan[b["marketHash"]], b, now)
        return list(events.values())

    @staticmethod
    def plan(m: dict) -> tuple | None:
        """Що означають дві сторони ринку: (ринок, період, сторона 1, сторона 2, лінія)."""
        sport = SPORT.get(str(m.get("sportLabel", "")).lower())
        one, home, away = m["outcomeOneName"], m["teamOneName"], m["teamTwoName"]
        t, line = m["type"], m.get("line")
        if not sport or not home or not away:
            return None
        if t == 1:
            name = one.lower().removesuffix(" wins").strip()
            if name in ("tie", "draw", "the draw"):
                return RESULT, REG, "D", "HA", None
            h, a = similarity(name, home), similarity(name, away)
            if h > a:
                return RESULT, REG, "H", "DA", None
            return (RESULT, REG, "A", "HD", None) if a > h else None
        if (t == 226 and sport != "football" or t == 52 and sport in ("tennis", "esports")) \
                and similarity(one, home) > similarity(one, away):
            return RESULT, FULL, "H", "A", None
        if sport in ("tennis", "esports") or line is None:
            return None
        scope = FULL if t in (28, 342) else REG
        if t in (2, 28, 835) and one.lower().startswith("over"):
            return TOTAL, scope, "over", "under", float(line)
        if t in (3, 342):
            # У назві сторони стоїть лінія: «Chelsea +2». Звіряємо, що це справді господарі.
            team, _, shown = one.rpartition(" ")
            try:
                if float(shown) == float(line) and similarity(team, home) > similarity(team, away):
                    return HCAP, scope, "home", "away", float(line)
            except ValueError:
                pass
        return None

    def add(self, events: dict, m: dict, plan: tuple, best: dict, now: float) -> None:
        market, scope, k1, k2, line = plan
        eid = m["sportXeventId"]
        e = events.get(eid)
        if e is None:
            e = events[eid] = Event(self.name, eid, SPORT[m["sportLabel"].lower()], m.get("leagueLabel", ""),
                                    m["teamOneName"], m["teamTwoName"], float(m["gameTime"]))
        for k, side in ((k1, best.get("outcomeOne")), (k2, best.get("outcomeTwo"))):
            if not side:
                continue
            p, size = int(side["percentageOdds"]) / SCALE, int(side["size"]) / USDC
            if 0 < p < 1 and size >= self.cfg.get("min_size", 20):
                e.quotes.append(Quote("SX Bet", market, scope, k, round(1 / p, 4), now, line, round(size, 2), "USDC",
                                      self.cfg.get("commission", 0.01)))
