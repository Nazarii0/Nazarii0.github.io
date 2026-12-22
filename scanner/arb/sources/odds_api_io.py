"""Odds-API.io: платний збірник 500+ контор (є GG.bet, Vbet, 1xbet, Marathonbet, Stake).

Документація: https://docs.odds-api.io
"""
from __future__ import annotations

import time

from ..models import FULL, HCAP, REG, RESULT, TOTAL, Event, Quote
from .base import ApiError, Job, Source, iso, num

SPORTS = {"football": "football", "basketball": "basketball", "tennis": "tennis", "ice-hockey": "hockey",
          "baseball": "baseball", "esports": "esports"}


class OddsApiIo(Source):
    name, base, env = "odds-api.io", "https://api.odds-api.io/v3", "ODDS_API_IO_KEY"
    left: int | None = None
    paused: float = 0

    def jobs(self) -> list[Job]:
        out = []
        for slug in self.cfg.get("sports", ["football", "tennis", "basketball", "ice-hockey"]):
            if self.cfg.get("prematch", True):
                out.append(Job(f"{slug}/pre", self.cfg.get("every", 90), lambda s=slug: self.collect(s, "pending")))
            if self.cfg.get("live", False):
                out.append(Job(f"{slug}/live", self.cfg.get("every_live", 15), lambda s=slug: self.collect(s, "live")))
        return out

    def on_headers(self, headers) -> None:
        # Лишаємо запас, щоб не впертись у годинний ліміт тарифу.
        left = headers.get("x-ratelimit-remaining")
        self.left = int(left) if left and left.isdigit() else None

    async def collect(self, slug: str, status: str) -> list[Event]:
        if self.left is not None and self.left < 30:
            self.left, self.paused = None, time.time() + 300
        if time.time() < self.paused:
            raise ApiError(429, "майже вичерпано годинний ліміт, пауза 5 хв", 60)
        books = ",".join(self.cfg["bookmakers"])
        until = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + self.cfg.get("hours", 36) * 3600))
        listing = await self.get("/events", apiKey=self.key, sport=slug, status=status,
                                 to=until if status == "pending" else None, limit=self.cfg.get("max_events", 200))
        ids = [str(e["id"]) for e in listing]
        out = []
        for i in range(0, len(ids), 10):
            data = await self.get("/odds/multi", apiKey=self.key, eventIds=",".join(ids[i:i + 10]), bookmakers=books)
            out += [e for raw in data if (e := self.parse(raw, SPORTS[slug], time.time()))]
        return out

    def parse(self, raw: dict, sport: str, now: float) -> Event | None:
        if raw.get("status") not in ("pending", "live"):
            return None
        e = Event(self.name, str(raw["id"]), sport, (raw.get("league") or {}).get("name", ""), raw["home"], raw["away"],
                  iso(raw["date"]), raw["status"] == "live")
        base = REG if sport == "football" else FULL
        for book, markets in (raw.get("bookmakers") or {}).items():
            url = (raw.get("urls") or {}).get(book, "")
            for m in markets:
                for o in m.get("odds") or []:
                    def add(market, scope, outcome, field, line=None):
                        if (v := num(o.get(field))):
                            # Час відповіді = підтвердження ціни: збірник віддає поточний стан контори.
                            e.quotes.append(Quote(book, market, scope, outcome, v, now, line, url=url))
                    if m["name"] == "ML":
                        scope = REG if num(o.get("draw")) else base
                        if sport == "football" and not num(o.get("draw")):
                            continue
                        for f, k in (("home", "H"), ("draw", "D"), ("away", "A")):
                            add(RESULT, scope, k, f)
                    # Тенісні й кібер-лінії бувають у геймах, сетах, картах: без назви одиниці не порівнюємо.
                    elif sport in ("tennis", "esports"):
                        continue
                    elif m["name"] == "Totals":
                        add(TOTAL, base, "over", "over", num(o.get("hdp")))
                        add(TOTAL, base, "under", "under", num(o.get("hdp")))
                    elif m["name"] == "Spread":
                        add(HCAP, base, "home", "home", num(o.get("hdp")))
                        add(HCAP, base, "away", "away", num(o.get("hdp")))
        return e
