"""Shuffle: відкрита адреса, з якої дані бере сам сайт. Ключ і вхід не потрібні.

Лінію дає Betradar (ті самі номери ринків, що в Betby), кіберспорт дає Oddin. Сайт показує матчі приблизно на добу вперед,
по одній головній лінії на ринок. Формат звірено 25.12.2026.
"""
from __future__ import annotations

import time

from ..models import FULL, RESULT, Event, Quote
from .base import ApiError, Job, Source, iso, num
from .betby import MARKETS

SPORTS = {"SOCCER": "football", "BASKETBALL": "basketball", "ICE_HOCKEY": "hockey", "TENNIS": "tennis",
          "AMERICAN_FOOTBALL": "amfootball", "CS2": "esports", "DOTA2": "esports", "LOL": "esports", "VALORANT": "esports"}
QUERY = """query GetSportsFixtures($first: Int, $cursor: String, $sports: Sports, $searchType: SportsSearchType!, $language: Language) {
  sportsFixtures: sportsFixturesV2(first: $first, cursor: $cursor, sports: $sports, searchType: $searchType, language: $language)
}"""


class Shuffle(Source):
    name, base = "shuffle", "https://shuffle.com"
    book, auto = "Shuffle", True

    def jobs(self) -> list[Job]:
        return [Job(code, self.cfg.get("every", 60), lambda c=code: self.collect(c)) for code in SPORTS]

    async def collect(self, code: str) -> list[Event]:
        out, cursor = [], None
        for _ in range(12):
            data = await self.post(self.base + "/main-api/graphql/sports/graphql-sports", {
                "operationName": "GetSportsFixtures", "query": QUERY,
                "variables": {"first": 30, "cursor": cursor, "sports": code, "searchType": "UPCOMING_ONLY", "language": "en"}})
            if data.get("errors"):
                raise ApiError(400, str(data["errors"][0].get("message")))
            page, now = data["data"]["sportsFixtures"], time.time()
            out += [e for n in page["nodes"] if (e := self.parse(n, code, now))]
            cursor = page.get("nextCursor")
            if not cursor:
                break
        return out

    def parse(self, n: dict, code: str, ts: float) -> Event | None:
        teams = {c["isHome"]: c["displayName"] for c in n.get("competitors") or []}
        league = n.get("competition") or {}
        area = league.get("category") or {}
        start = iso(n["startTime"])
        if len(teams) != 2 or n["status"] != "PREMATCH" or n.get("isOutrightLike") or start <= ts \
                or area.get("slug", "").endswith("simulated-reality"):
            return None
        sport = SPORTS[code]
        e = Event(self.name, n["id"], sport, league.get("name") or "", teams[True], teams[False], start)
        path = [code.lower().replace("_", "-"), area.get("slug"), league.get("slug"), n.get("slug")]
        url = f"{self.base}/sports/" + "/".join(path) if all(path) else f"{self.base}/sports"
        seen = set()
        for m in (n.get("defaultMarketsInfo") or {}).get("threewayDefaultMarkets") or []:
            for o in m.get("odds") or []:
                if o["status"] != "OPEN" or o.get("inPlay"):
                    continue
                for s in o["selections"]:
                    pid = s.get("providerId") or ""
                    top, bottom = num(s.get("oddsNumerator")), num(s.get("oddsDenominator"))
                    if s["status"] != "TRADING" or s.get("boost") or not top or not bottom or pid in seen:
                        continue
                    seen.add(pid)
                    if means := self.meaning(pid, sport):
                        market, scope, side, line = means
                        e.quotes.append(Quote(self.book, market, scope, side, round(1 + top / bottom, 4), ts, line, url=url))
        return e if e.quotes else None

    @staticmethod
    def meaning(pid: str, sport: str) -> tuple | None:
        """sr:match:123/16/1714?hcp=-0.5 -> фора господарів -0.5."""
        head, _, spec = pid.partition("?")
        _, _, rest = head.partition("/")
        mid, _, side = rest.partition("/")
        if pid.startswith("od:"):
            # Oddin: ринок 1 з двома результатами це переможець матчу.
            return (RESULT, FULL, {"1": "H", "2": "A"}[side], None) if mid == "1" and "way=two" in spec.split("&") and side in ("1", "2") else None
        kinds, market, scope, sides = MARKETS.get(mid, ((), "", "", {}))
        if not pid.startswith("sr:") or sport not in kinds or side not in sides:
            return None
        if market == RESULT:
            return None if spec else (market, scope, sides[side], None)
        line = 0.0 if mid == "11" else num(spec.partition("=")[2])
        return None if line is None else (market, scope, sides[side], line)
