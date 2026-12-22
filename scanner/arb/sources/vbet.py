"""VBET Україна (платформа BetConstruct). Лінію віддає та сама адреса, з якої її бере сайт vbet.ua, без входу."""
from __future__ import annotations

import time

from ..models import FULL, HCAP, REG, RESULT, TOTAL, Event, Quote
from .base import ApiError, Job, Source

SPORTS = {"Soccer": "football", "Basketball": "basketball", "Tennis": "tennis", "IceHockey": "hockey",
          "CounterStrike": "esports", "Dota2": "esports", "LeagueOfLegends": "esports", "Valorant": "esports"}
# (наш спорт, market_type, повна назва) -> (ринок, період). «Early Payout» та інші варіанти сюди не потрапляють.
MARKETS = {
    ("football", "MatchResult", "Match Result"): (RESULT, REG),
    ("football", "DoubleChance", "Double Chance"): (RESULT, REG),
    ("football", "AsianHandicap", "Goals Handicap"): (HCAP, REG),
    ("football", "AsianHandicapAsian", "Goals Asian Handicap"): (HCAP, REG),
    ("football", "OverUnder", "Total Goals"): (TOTAL, REG),
    ("football", "OverUnderAsian", "Total Goals Asian"): (TOTAL, REG),
    ("basketball", "MatchWinner2", "Match Winner"): (RESULT, FULL),
    ("basketball", "MatchHandicap", "Points Handicap"): (HCAP, FULL),
    ("basketball", "MatchTotal", "Total Points"): (TOTAL, FULL),
    ("tennis", "MatchResult", "Match Winner"): (RESULT, FULL),
    ("esports", "MatchWinner", "Match Winner"): (RESULT, FULL),
    ("hockey", "MatchWinner3", "Match Result (Regular Time)"): (RESULT, REG),
    ("hockey", "DoubleChance", "Double Chance (Regular Time)"): (RESULT, REG),
    ("hockey", "MatchWinner2", "Match Winner (Including Overtime)"): (RESULT, FULL),
    ("hockey", "MatchHandicap2", "Goals Handicap (Regular Time)"): (HCAP, REG),
    ("hockey", "MatchTotal2", "Total Goals (Regular Time)"): (TOTAL, REG),
    ("hockey", "MatchTotal(IncludingOvertime)", "Total Goals (Including Overtime)"): (TOTAL, FULL),
}
SIDES = {RESULT: {"W1": "H", "X": "D", "W2": "A", "1X": "HD", "X2": "DA", "12": "HA"},
         HCAP: {"Home": "home", "Away": "away"}, TOTAL: {"Over": "over", "Under": "under"}}


class Vbet(Source):
    name, base = "vbet", "wss://eu-swarm-ws-re.betconstruct.com/"
    site = 18746530          # номер vbet.ua на платформі

    def jobs(self) -> list[Job]:
        out = [Job(f"{a}/pre", self.cfg.get("every", 45), lambda a=a: self.collect(a, False)) for a in SPORTS]
        if self.cfg.get("live"):
            out += [Job(f"{a}/live", self.cfg.get("every_live", 6), lambda a=a: self.collect(a, True)) for a in SPORTS]
        return out

    async def collect(self, alias: str, live: bool) -> list[Event]:
        now = int(time.time())
        sport = SPORTS[alias]
        game = {"type": 1} if live else {"type": {"@in": [0, 2]},
                                         "start_ts": {"@gte": now, "@lt": now + self.cfg.get("hours", 48) * 3600}}
        async with self.http.ws_connect(self.base, max_msg_size=0, timeout=None, heartbeat=20) as ws:
            async def ask(rid: str, command: str, params: dict) -> dict:
                await ws.send_json({"command": command, "params": params, "rid": rid})
                d = await ws.receive_json(timeout=25)
                if d.get("code") != 0:
                    raise ApiError(502, str(d.get("msg") or d.get("code")))
                return d["data"]
            await ask("1", "request_session", {"language": "eng", "site_id": self.site})
            data = await ask("2", "get", {"source": "betting", "subscribe": False, "what": {
                "competition": ["name"], "game": ["id", "team1_name", "team2_name", "start_ts", "type", "is_blocked"],
                "market": ["name", "market_type", "is_blocked"], "event": ["type_1", "base", "price"]}, "where": {
                "sport": {"alias": alias}, "game": game,
                "market": {"market_type": {"@in": sorted({k[1] for k in MARKETS if k[0] == sport})}}}})
        return self.parse(data.get("data", data), sport, live, time.time())

    def parse(self, data: dict, sport: str, live: bool, now: float) -> list[Event]:
        out = []
        for c in (data.get("competition") or {}).values():
            for g in (c.get("game") or {}).values():
                if not g.get("team1_name") or not g.get("team2_name") or g.get("is_blocked"):
                    continue
                e = Event(self.name, str(g["id"]), sport, c.get("name", ""), g["team1_name"].strip(), g["team2_name"].strip(),
                          float(g["start_ts"]), live)
                for m in (g.get("market") or {}).values():
                    known = MARKETS.get((sport, m.get("market_type"), m.get("name")))
                    if not known or m.get("is_blocked"):
                        continue
                    market, scope = known
                    for o in (m.get("event") or {}).values():
                        k, line = SIDES[market].get(o.get("type_1")), o.get("base")
                        if not k or not o.get("price") or market != RESULT and line is None:
                            continue
                        # Лінія стоїть біля кожної сторони зі своїм знаком, у нас вона завжди від господарів.
                        line = None if market == RESULT else -float(line) if k == "away" else float(line)
                        e.quotes.append(Quote("VBET", market, scope, k, float(o["price"]), now, line,
                                              url="https://www.vbet.ua/uk/sports/pre-match/event-view"))
                out.append(e)
        return out
