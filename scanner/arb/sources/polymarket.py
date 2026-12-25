"""Polymarket: офіційні публічні адреси, ключ не потрібен.

Документація: https://docs.polymarket.com. Список матчів оновлюється раз на 5 хвилин (так його кешує сам Polymarket),
а ціни й обсяги беремо з книги заявок. Комісія: ставка × ціна × (1 − ціна) з кожної частки.
"""
from __future__ import annotations

import asyncio
import json
import re
import time

from aiohttp import ClientError

from ..models import FULL, HCAP, REG, RESULT, TOTAL, Event, Quote
from ..teams import INDEX, full_name
from .base import ApiError, Job, Source, iso

CLOB = "https://clob.polymarket.com"
# номер розділу Polymarket -> наш вид спорту
TAGS = {100350: "football", 28: "basketball", 864: "tennis", 100088: "hockey", 899: "hockey", 64: "esports",
        450: "amfootball", 100351: "amfootball"}
ESPORTS = {"counter-strike-2", "dota-2", "league-of-legends", "valorant"}
# «If the game is canceled entirely, with no make-up game, this market will resolve 50-50.» У футболі на перемогу інакше: "No".
CANCELED = re.compile(r"cancell?ed[^.]*?resolve (?:to )?[\"“”]?(yes|no|50.50)\b")
FLIP = {"H": "DA", "D": "HA", "A": "HD"}


def share_fee(price: float, rate: float) -> float:
    """Комісія як частка виграшу: купуємо частку за price, а якщо вгадали, отримуємо 1."""
    net = 1 / (price * (1 + rate * (1 - price)))
    return max(0.0, 1 - (net - 1) / (1 / price - 1))


def best_level(levels: list[tuple[float, float]], minimum: float) -> tuple[float, float] | None:
    """Ціна, за якою справді можна поставити хоча б minimum, і скільки за нею стоїть."""
    total = 0.0
    for price, size in sorted(levels):
        total += price * size
        if total >= minimum:
            return price, total
    return None


class Polymarket(Source):
    name, base = "polymarket", "https://gamma-api.polymarket.com"
    book = "Polymarket"

    def jobs(self) -> list[Job]:
        self.catalog: list[tuple[Event, list[tuple]]] = []
        self.ready = asyncio.Event()
        # Список матчів важкий (мегабайти), тому вантажимо його окремо й не змушуємо ціни чекати.
        return [Job("list", 300, self.load_catalog), Job("all", self.cfg.get("every", 30), self.collect)]

    async def collect(self) -> list[Event]:
        await self.ready.wait()
        now = time.time()
        plan = [(e, p) for e, p in self.catalog if e.start > now]
        tokens = list(dict.fromkeys(t for _, p in plan for *_, t in p))
        books, slots = {}, asyncio.Semaphore(3)

        async def load(part: list[str]) -> None:
            async with slots:
                data = await self.post(CLOB + "/books", [{"token_id": t} for t in part])
                ts = time.time()
                books.update({b["asset_id"]: (b["asks"], ts) for b in data})

        await asyncio.gather(*(load(tokens[i:i + 200]) for i in range(0, len(tokens), 200)))
        return [self.price(e, p, books) for e, p in plan]

    async def load_catalog(self) -> list[Event]:
        now = time.time()
        fmt = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
        games: dict[str, tuple[Event, list[tuple]]] = {}
        failed = None
        for tag, sport in TAGS.items():
            for page in range(10):
                try:
                    data = await self.get("/events", tag_id=tag, closed="false", limit=50, offset=page * 50,
                                          start_time_min=fmt(now), start_time_max=fmt(now + self.cfg.get("hours", 48) * 3600))
                except (ApiError, OSError, TimeoutError, ClientError) as e:
                    failed = e                # один вид спорту не відповів: решту все одно збираємо
                    break
                for raw in data:
                    if found := self.parse(raw, sport):
                        e, plan = found
                        # Фори й тотали футболу лежать в окремій події «More Markets» того самого матчу.
                        games.setdefault(e.id, (e, []))[1].extend(plan)
                if len(data) < 50:
                    break
            if not self.ready.is_set() and games:
                self.catalog = list(games.values())       # уперше показуємо матчі, щойно знайшли
                self.ready.set()
        if failed and not games:
            raise failed
        self.catalog = list(games.values())
        self.ready.set()
        return []

    def parse(self, raw: dict, sport: str) -> tuple[Event, list[tuple]] | None:
        """Матч і план: (ринок, період, сторона, лінія, комісія, виплата при скасуванні, номер частки)."""
        tags = {t["slug"] for t in raw.get("tags") or []}
        title = raw["title"].removesuffix(" - More Markets")
        if "games" not in tags or not raw.get("startTime") or " - " in title and sport != "esports" \
                or sport == "esports" and (not tags & ESPORTS or "(BO2)" in title):
            return None
        league = next((t for t in INDEX if t in tags), "")
        name = lambda s: full_name(league, s) if league else s.strip()
        home, sep, away = title.partition(" vs. ")
        if sport != "football":
            main = next((m for m in raw["markets"] if m.get("sportsMarketType") == "moneyline"), None)
            if not main:
                return None
            home, away = json.loads(main["outcomes"])
        elif not sep:
            return None
        home, away, first = name(home), name(away), home.strip()
        if not home or not away:
            return None
        scope, plan = REG if sport == "football" else FULL, []
        for m in raw["markets"]:
            kind, text = m.get("sportsMarketType"), (m.get("description") or "").lower()
            if kind not in ("moneyline", "spreads", "totals") or not m.get("acceptingOrders") or m.get("closed"):
                continue
            # Період беремо з правил самого ринку. Не написано прямо: пропускаємо.
            if sport == "football" and "90 minutes" not in text or sport in ("basketball", "hockey", "amfootball") \
                    and "overtime" not in text or sport in ("tennis", "esports") and kind != "moneyline":
                continue
            ids, sides = json.loads(m.get("clobTokenIds") or m.get("positionIds") or "[]"), json.loads(m["outcomes"])
            line, fee = m.get("line"), (m.get("feeSchedule") or {}).get("rate", 0.05) if m.get("feesEnabled") else 0.0
            if len(ids) != 2 or len(sides) != 2 or kind != "moneyline" and (line is None or line % 1 != .5):
                continue
            if kind == "totals":
                keys = (TOTAL, "over", line), (TOTAL, "under", line)
                if sides != ["Over", "Under"]:
                    continue
            elif kind == "spreads":
                # Лінія стоїть від імені першої команди зі списку, а в нас вона завжди від господарів.
                if {name(s) for s in sides} != {home, away}:
                    continue
                keys = ((HCAP, "home", line), (HCAP, "away", line)) if name(sides[0]) == home else \
                    ((HCAP, "away", -line), (HCAP, "home", -line))
            elif sport == "football":
                who = m.get("groupItemTitle") or ""
                k = "D" if who.startswith("Draw") else "H" if who.strip() == first else "A" if who.strip() == away else ""
                if not k or sides != ["Yes", "No"]:
                    continue
                keys = (RESULT, k, None), (RESULT, FLIP[k], None)
            elif m is main:
                keys = (RESULT, "H", None), (RESULT, "A", None)
            else:
                continue
            rule = CANCELED.search(text)
            void = {"yes": (1, 0), "no": (0, 1)}.get(rule[1], (.5, .5)) if rule else (None, None)
            plan += [(mk, scope, k, ln, fee, v, t) for (mk, k, ln), v, t in zip(keys, void, ids)]
        slug = raw["slug"].removesuffix("-more-markets")
        e = Event(self.name, slug, sport, (raw.get("seriesSlug") or "").replace("-", " ").title(), home, away, iso(raw["startTime"]))
        return (e, plan) if plan else None

    def price(self, e: Event, plan: list[tuple], books: dict) -> Event:
        out = Event(e.source, e.id, e.sport, e.league, e.home, e.away, e.start)
        for market, scope, k, line, fee, void, token in plan:
            asks, ts = books.get(token, ([], 0))
            top = best_level([(float(a["price"]), float(a["size"])) for a in asks], self.cfg.get("min_size", 20))
            if top and 0.005 < top[0] < 0.99:
                out.quotes.append(Quote(self.book, market, scope, k, round(1 / top[0], 4), ts, line, round(top[1], 2), "USDC",
                                        round(share_fee(top[0], fee), 5), f"https://polymarket.com/event/{e.id}", void=void))
        return out
