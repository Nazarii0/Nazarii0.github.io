"""The Odds API: європейські контори, є невеликий безкоштовний тариф.

Документація: https://the-odds-api.com/liveapi/guides/v4/
"""
from __future__ import annotations

import logging

from ..models import FULL, HCAP, REG, RESULT, TOTAL, Event, Quote
from .base import ApiError, Job, Source, iso

log = logging.getLogger("arb.source")
SPORT = {"soccer": "football", "basketball": "basketball", "icehockey": "hockey", "tennis": "tennis",
         "baseball": "baseball"}
# Комісія бірж з виграшу. Перевір свою ставку в акаунті й за потреби зміни в config.toml.
COMMISSION = {"betfair_ex_eu": 0.05, "betfair_ex_uk": 0.05, "betfair_ex_au": 0.05, "matchbook": 0.02, "smarkets": 0.02}
SKIP = {"polymarket", "kalshi"}


class TheOddsApi(Source):
    name, base, env = "the-odds-api", "https://api.the-odds-api.com/v4", "THE_ODDS_API_KEY"
    left: int | None = None

    def jobs(self) -> list[Job]:
        return [Job(s, self.cfg.get("every", 7200), lambda s=s: self.collect(s)) for s in self.cfg["sports"]]

    def headers(self) -> dict:
        return {"x-api-key": self.key}

    def on_headers(self, headers) -> None:
        if (v := headers.get("x-requests-remaining")) is not None:
            self.left = int(float(v))

    async def collect(self, sport: str) -> list[Event]:
        if self.left is not None and self.left < self.cfg.get("keep_credits", 5):
            raise ApiError(402, f"закінчується ліміт запитів, лишилось {self.left}")
        data = await self.get(f"/sports/{sport}/odds/", regions=self.cfg.get("regions", "eu"),
                              markets=self.cfg.get("markets", "h2h,totals"), oddsFormat="decimal",
                              includeLinks="true", includeBetLimits="true")
        return [e for raw in data if (e := self.parse(raw))]

    def parse(self, raw: dict) -> Event | None:
        sport = SPORT.get(raw["sport_key"].split("_")[0])
        if not sport or not raw.get("home_team") or not raw.get("away_team"):
            return None
        home, away = raw["home_team"], raw["away_team"]
        e = Event(self.name, raw["id"], sport, raw.get("sport_title", ""), home, away, iso(raw["commence_time"]))
        base = REG if sport == "football" else FULL
        fees = COMMISSION | self.cfg.get("commission", {})
        for b in raw.get("bookmakers", []):
            if b["key"] in SKIP:
                continue
            for m in b.get("markets", []):
                ts = iso(m.get("last_update") or b["last_update"])
                url = m.get("link") or b.get("link") or ""
                names = {o["name"] for o in m["outcomes"]}
                for o in m["outcomes"]:
                    n, line = o["name"], o.get("point")
                    scope = base
                    if m["key"] == "h2h":
                        if sport == "football" and "Draw" not in names:
                            continue
                        scope = REG if "Draw" in names else base
                        market, k = RESULT, {home: "H", away: "A", "Draw": "D"}.get(n)
                    elif sport == "tennis" or line is None:
                        continue
                    elif m["key"] == "totals":
                        market, k = TOTAL, {"Over": "over", "Under": "under"}.get(n)
                    elif m["key"] == "spreads":
                        market, k = HCAP, {home: "home", away: "away"}.get(n)
                        line = -line if k == "away" else line
                    else:
                        continue
                    if k:
                        e.quotes.append(Quote(b["title"], market, scope, k, float(o["price"]), ts, line,
                                              o.get("bet_limit"), "", fees.get(b["key"], 0.0), url))
        return e
