"""Kalshi: офіційні публічні адреси, для цін ключ не потрібен.

Документація: https://docs.kalshi.com. Комісія: 0,07 × ціна × (1 − ціна) з контракту.
Список матчів оновлюємо раз на 10 хвилин, а ціни пачками, бо часті запити Kalshi відхиляє (429).
"""
from __future__ import annotations

import asyncio
import re
import time

from aiohttp import ClientError

from ..models import FULL, HCAP, REG, RESULT, TOTAL, Event, Quote
from ..teams import full_name
from .base import ApiError, Job, Source, iso, num
from .polymarket import FLIP, share_fee

KINDS = {"basketball_game": "basketball", "football_game": "amfootball", "hockey_match": "hockey",
         "hockey_tournament": "hockey", "soccer_tournament_multi_leg": "football", "esports_match": "esports",
         "tennis_tournament_singles": "tennis", "tennis_tournament_doubles": "tennis"}
ESPORTS = ("KXCS2GAME", "KXDOTA2GAME", "KXLOLGAME", "KXVALORANTGAME")
LEAGUES = {"KXNBA": "nba", "KXNFL": "nfl", "KXNHL": "nhl"}
SERIES = re.compile(r"(KX\w+?)(GAME|MATCH|DOUBLES|SPREAD|TOTAL)")
WINS_BY = re.compile(r"(.+?) wins by (?:over|more than) ([\d.]+) ")


class Kalshi(Source):
    name, base = "kalshi", "https://api.elections.kalshi.com/trade-api/v2"
    book = "Kalshi"

    def jobs(self) -> list[Job]:
        self.catalog: dict[str, tuple[Event, dict[str, list[tuple]]]] = {}
        self.gate, self.ready = asyncio.Lock(), asyncio.Event()
        # Список матчів великий, тому збираємо його окремо: ціни вже знайдених матчів не чекають на решту.
        return [Job("list", 600, self.load_catalog), Job("all", self.cfg.get("every", 40), self.collect)]

    async def ask(self, path: str, **params):
        """Не частіше ніж 4 запити на секунду, а після відмови трохи чекаємо."""
        for attempt in range(4):
            async with self.gate:
                await asyncio.sleep(0.25 + attempt * 2)
            try:
                return await self.get(path, **params)
            except ApiError as e:
                if e.status != 429 or attempt == 3:
                    raise

    async def collect(self) -> list[Event]:
        await self.ready.wait()
        now = time.time()
        games = [(e, plan) for e, plan in list(self.catalog.values()) if e.start > now]
        tickers, prices = [t for _, plan in games for t in plan], {}
        for i in range(0, len(tickers), 100):
            data = await self.ask("/markets", tickers=",".join(tickers[i:i + 100]), limit=1000)
            ts = time.time()
            prices.update({m["ticker"]: (m, ts) for m in data["markets"]})
        return [self.price(e, plan, prices) for e, plan in games]

    async def load_catalog(self) -> list:
        now = time.time()
        fmt = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
        until, starts, cursor = now + self.cfg.get("hours", 48) * 3600, {}, None
        for _ in range(10):
            data = await self.ask("/milestones", limit=500, category="Sports", minimum_start_date=fmt(now), cursor=cursor)
            for m in data["milestones"]:
                sport, tickers = KINDS.get(m["type"]), m.get("related_event_tickers") or []
                if not sport or iso(m["start_date"]) > until or not tickers \
                        or sport == "esports" and not tickers[0].startswith(ESPORTS):
                    continue
                for t in tickers:
                    if (s := SERIES.fullmatch(t.partition("-")[0])):
                        starts[t] = (sport, s[1], s[2], iso(m["start_date"]))
            cursor = data.get("cursor")
            if not cursor or data["milestones"] and iso(data["milestones"][-1]["start_date"]) > until:
                break
        games = {} if self.catalog else self.catalog       # уперше показуємо матчі, щойно знайшли
        # Спершу переможець матчу: з нього беремо назви команд, потім фори й тотали.
        series = sorted({t.partition("-")[0] for t in starts}, key=lambda s: s.endswith(("SPREAD", "TOTAL")))
        failed = None
        for s in series:
            cursor = None
            for _ in range(5):
                try:
                    data = await self.ask("/events", series_ticker=s, status="open", with_nested_markets="true", limit=200, cursor=cursor)
                except (ApiError, OSError, TimeoutError, ClientError) as e:
                    failed = e                # одна ліга не відповіла: решту все одно збираємо
                    break
                for raw in data["events"]:
                    if raw["event_ticker"] in starts:
                        self.add(games, raw, *starts[raw["event_ticker"]])
                cursor = data.get("cursor")
                if not cursor:
                    break
            if games:
                self.ready.set()
        if failed and not games:
            raise failed
        self.catalog = games
        self.ready.set()
        return []

    def add(self, games: dict, raw: dict, sport: str, prefix: str, kind: str, start: float) -> None:
        code = prefix + "-" + raw["event_ticker"].partition("-")[2]
        league, markets = LEAGUES.get(prefix, ""), raw.get("markets") or []
        name = lambda s: full_name(league, s) if league else s.strip()
        if kind in ("GAME", "MATCH", "DOUBLES"):
            sides = {m["ticker"]: m["yes_sub_title"].strip() for m in markets}
            teams = [s for s in sides.values() if s != "Tie"]
            tie = len(teams) != len(sides)
            if len(teams) != 2 or teams[0] == teams[1] or sport == "football" and not (
                    tie and all("90 minutes" in m["rules_primary"] for m in markets)) or tie and sport not in ("football", "hockey"):
                return
            teams.sort(key=lambda t: raw["title"].find(t))
            home, away = map(name, teams)
            if not home or not away:
                return
            url = f"https://kalshi.com/markets/{raw['series_ticker'].lower()}/-/{raw['event_ticker'].lower()}"
            e = Event(self.name, code, sport, raw.get("product_metadata", {}).get("competition") or "", home, away, start)
            plan = {}
            for t, s in sides.items():
                k = "D" if s == "Tie" else "H" if s == teams[0] else "A"
                other = FLIP[k] if tie else {"H": "A", "A": "H"}[k]
                scope = REG if tie else FULL
                plan[t] = [(RESULT, scope, k, None, url), (RESULT, scope, other, None, url)]
            games[code] = (e, plan)
        elif code in games:
            e, plan = games[code]
            scope, url = REG if sport == "football" else FULL, next(iter(plan.values()))[0][4]
            for m in markets:
                line = num(m.get("floor_strike"))
                if line is None or line % 1 != .5 or sport == "football" and "90 minutes" not in m["rules_primary"]:
                    continue
                if kind == "TOTAL" and m["yes_sub_title"].startswith("Over "):
                    plan[m["ticker"]] = [(TOTAL, scope, "over", line, url), (TOTAL, scope, "under", line, url)]
                elif kind == "SPREAD" and (w := WINS_BY.match(m["yes_sub_title"] + " ")) and float(w[2]) == line:
                    if name(w[1]) == e.home:
                        plan[m["ticker"]] = [(HCAP, scope, "home", -line, url), (HCAP, scope, "away", -line, url)]
                    elif name(w[1]) == e.away:
                        plan[m["ticker"]] = [(HCAP, scope, "away", line, url), (HCAP, scope, "home", line, url)]

    def price(self, e: Event, plan: dict[str, list[tuple]], prices: dict) -> Event:
        out = Event(e.source, e.id, e.sport, e.league, e.home, e.away, e.start)
        for ticker, sides in plan.items():
            m, ts = prices.get(ticker, ({}, 0))
            if m.get("status") != "active":
                continue
            # Продати «Так» те саме, що купити «Ні», тому обсяг для «Ні» це заявки на купівлю «Так».
            for (market, scope, k, line, url), ask, size in zip(sides, (m["yes_ask_dollars"], m["no_ask_dollars"]),
                                                                (m["yes_ask_size_fp"], m["yes_bid_size_fp"])):
                p = float(ask)
                stake = p * float(size)
                if 0.005 < p < 0.99 and stake >= self.cfg.get("min_size", 20):
                    out.quotes.append(Quote(self.book, market, scope, k, round(1 / p, 4), ts, line, round(stake, 2), "USD",
                                            round(share_fee(p, 0.07), 5), url))
        return out
