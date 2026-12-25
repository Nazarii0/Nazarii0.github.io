"""Betkings і Beton: обидві українські контори працюють на платформі Altenar.

Їхні сторінки читають лінію з цієї адреси без входу, тож і ми робимо так само. Ціни звірено із сайтами 22.12.2026.
"""
from __future__ import annotations

import math
import re
import time

from ..models import FULL, HCAP, REG, RESULT, TOTAL, Event, Quote
from .base import Job, Source, iso, num

LINKS = {"betking": "https://betkings.com.ua/sports-book/?page=event&eventId={id}&sportId={sport}",
         "beton": "https://beton.ua/sportsbook/page/event/eventId/{id}/sportId/{sport}"}
SPORTS = {66: "football", 67: "basketball", 68: "tennis", 70: "hockey", 145: "esports"}
OT = re.compile(r"incl\. (?:overtime|OT)", re.I)
WIN, HAND, OU = {1: "H", 2: "D", 3: "A"}, {1714: "home", 1715: "away"}, {12: "over", 13: "under"}


def meaning(sport: str, type_id: int, name: str) -> tuple | None:
    """Номер ринку і назва мають підтверджувати одне одного, інакше пропускаємо."""
    ot = bool(OT.search(name))
    if type_id == 1 and name.startswith("1x2") and sport in ("football", "hockey"):
        return RESULT, REG, WIN
    if type_id == 10 and name == "Double chance" and sport == "football":
        return RESULT, REG, {9: "HD", 10: "HA", 11: "DA"}
    if type_id == 11 and name == "Draw no bet" and sport == "football":
        return HCAP, REG, {1: "home", 3: "away"}                       # нічия = повернення, тобто фора 0
    if type_id == 18 and name == "Total" and sport in ("football", "hockey"):
        return TOTAL, REG, OU
    if type_id == 16 and name == "Handicap" and sport in ("football", "hockey"):
        return HCAP, REG, HAND
    if type_id == 186 and name == "Winner" and sport == "tennis" or type_id == 30001 and name == "Match winner" and sport == "esports":
        return RESULT, FULL, WIN
    if ot and (type_id, sport) in ((219, "basketball"), (406, "hockey")):
        return RESULT, FULL, WIN
    if ot and (type_id, sport) in ((223, "basketball"), (410, "hockey")):
        return HCAP, FULL, HAND
    if ot and (type_id, sport) in ((225, "basketball"), (412, "hockey")):
        return TOTAL, FULL, OU
    return None


class Altenar(Source):
    base = "https://sb2frontend-altenar2.biahosted.com/api/widget"

    def jobs(self) -> list[Job]:
        out = [Job(f"{s}/pre", self.cfg.get("every", 45), lambda s=s: self.collect(s, False)) for s in SPORTS]
        if self.cfg.get("live"):
            out += [Job(f"{s}/live", self.cfg.get("every_live", 6), lambda s=s: self.collect(s, True)) for s in SPORTS]
        return out

    async def collect(self, sport: int, live: bool) -> list[Event]:
        data = await self.get("/GetLivenow" if live else "/GetEvents", culture="en-GB", timezoneOffset=-120,
                              integration=self.name, deviceType=1, numFormat="en-GB", countryCode="UA", eventCount=0,
                              sportId=sport)
        return self.parse(data, sport, live, time.time())

    def parse(self, data: dict, sport_id: int, live: bool, now: float) -> list[Event]:
        sport, until = SPORTS[sport_id], now + self.cfg.get("hours", 72) * 3600
        markets = {m["id"]: m for m in data.get("markets", [])}
        odds = {o["id"]: o for o in data.get("odds", [])}
        champs = {c["id"]: c["name"].strip() for c in data.get("champs", [])}
        out = []
        for g in data.get("events", []):
            home, sep, away = g["name"].partition(" vs. ")
            if not sep or g["sportId"] != sport_id or iso(g["startDate"]) > until:
                continue
            e = Event(self.name, str(g["id"]), sport, champs.get(g.get("champId"), ""), home, away, iso(g["startDate"]), live)
            url, best = LINKS[self.name].format(id=g["id"], sport=sport_id), {}
            for mid in g["marketIds"]:
                m = markets.get(mid)
                known = m and meaning(sport, m["typeId"], m["name"])
                if not known:
                    continue
                market, scope, sides = known
                line = None if market == RESULT else 0.0 if m["typeId"] == 11 else num(m.get("sv"))
                if market != RESULT and line is None:
                    continue
                for oid in m["oddIds"]:
                    o = odds.get(oid)
                    if o and o["typeId"] in sides and o.get("oddStatus") == 0 and o.get("price"):
                        # Сайт показує й приймає два знаки, решту відкидає: 1.7778 це 1.77.
                        price = math.floor(o["price"] * 100 + 1e-6) / 100
                        # Той самий ринок буває двічі (звичайний і «0% маржі»): беремо кращу ціну.
                        k = market, scope, sides[o["typeId"]], line
                        if k not in best or price > best[k].odds:
                            best[k] = Quote(self.book, market, scope, k[2], price, now, line, url=url)
            e.quotes = list(best.values())
            out.append(e)
        return out


class Betking(Altenar):
    name, book = "betking", "Betkings"


class Beton(Altenar):
    name, book = "beton", "Beton"
