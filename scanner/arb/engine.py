"""Памʼять сканера: зберігає свіжі коефіцієнти й перераховує вилки."""
from __future__ import annotations

import asyncio
import csv
import itertools
import logging
import math
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from . import calc
from .matching import Matcher
from .models import HCAP, Arb, Event, Quote

log = logging.getLogger("arb")
NEAR = -5          # від якого відсотка показуємо «майже вилки»


class Part(list):
    """Одна відповідь джерела. Номер каже, що дані прийшли знову, навіть якщо обʼєкти матчів ті самі."""
    numbers = itertools.count()

    def __init__(self, events: list[Event]) -> None:
        super().__init__(events)
        self.number = next(self.numbers)


@dataclass(slots=True)
class Cached:
    """Порахований матч. Поки не змінився key і не настав until, він точний без жодної перевірки коефіцієнтів."""
    key: tuple           # які відповіді джерел увійшли і чи матч у лайві
    at: float            # коли пораховано
    until: float         # коли перший коефіцієнт застаріє
    books: set[str]
    prices: tuple        # усе, від чого залежить пошук вилок
    items: list[tuple]
    places: list[tuple]  # де в списку коефіцієнтів стоїть кожне плече


class Engine:
    def __init__(self, cfg: dict, history: Path | None = None) -> None:
        self.min_profit = cfg.get("min_profit", 0.5)
        self.suspicious_from = cfg.get("suspicious_from", 12)
        self.max_age = cfg.get("max_age_prematch", 180)
        self.max_age_live = cfg.get("max_age_live", 12)
        self.history = history
        self.parts: dict[tuple[str, str], Part] = {}
        self.since: dict[tuple[str, str], dict[tuple, tuple]] = {}   # коли кожен коефіцієнт змінився востаннє
        self.matcher = Matcher()
        self.cache: dict[str, Cached] = {}   # матч -> результат минулого перерахунку
        self.arbs: dict[str, Arb] = {}
        self.status: dict[str, dict] = {}
        self.stats = {"events": 0, "matched": 0, "books": []}
        self.near: list[Arb] = []            # найближче до вилки, коли самих вилок немає
        self.titles: dict[str, str] = {}     # назва джерела -> назва контори для сайту
        self.rates: dict[str, float] = {}    # курс валют до гривні
        self.live = False                    # чи збираємо лайв узагалі
        self.version = 0
        self.dirty = asyncio.Event()
        self.changed = asyncio.Condition()

    def update(self, source: str, part: str, events: list[Event]) -> None:
        """Нові дані повністю замінюють попередні для цієї частини джерела."""
        self.parts[source, part] = Part(events)
        old, now = self.since.get((source, part), {}), {}
        for e in events:
            for q in e.quotes:
                key = e.id, q.book, q.market, q.scope, q.outcome, q.line
                before = old.get(key)
                q.since = before[1] if before and before[0] == q.odds else q.ts
                now[key] = q.odds, q.since
        self.since[source, part] = now
        st = self.status.setdefault(source, {})
        st.update(ok=True, error="", updated=time.time(),
                  events=sum(len(v) for (s, _), v in self.parts.items() if s == source))
        self.dirty.set()

    def fail(self, source: str, error: str) -> None:
        self.status.setdefault(source, {"events": 0, "updated": 0}).update(ok=False, error=error[:200])

    def recompute(self, now: float | None = None) -> list[Arb]:
        now = now or time.time()
        groups: dict[str, list] = defaultdict(list)
        alive, live_ids, books = set(), set(), set()
        for events in list(self.parts.values()):
            for e in events:
                key = (e.source, e.id)
                if key in alive:
                    continue
                res = self.matcher.assign(e)
                if res is None:
                    continue
                alive.add(key)
                m, swapped = res
                # Матч у лайві, якщо так каже хоч одне джерело або час початку вже настав.
                if e.live or e.start <= now:
                    live_ids.add(m.id)
                groups[m.id].append((e, swapped, events.number))
        self.matcher.prune(alive)

        fresh: dict[str, Arb] = {}
        cache: dict[str, Cached] = {}
        matched, near = 0, []
        for mid, group in groups.items():
            m, live = self.matcher.matches[mid], mid in live_ids
            c = cache[mid] = self._match(m.sport, live, group, self.cache.get(mid), now)
            books |= c.books
            if len(c.books) < 2:
                continue
            matched += 1
            items = c.items
            if items:
                top = max(items, key=lambda i: i[2])
                near.append((top[2], m, live, top))
            for item in items:
                if item[2] < self.min_profit:
                    continue
                a = calc.build(m, live, item, self.suspicious_from)
                a.first_seen = self.arbs[a.id].first_seen if a.id in self.arbs else now
                fresh[a.id] = a
        self.cache = cache
        self._log_closed([a for i, a in self.arbs.items() if i not in fresh], now)
        self.arbs = fresh
        near.sort(key=lambda x: -x[0])
        self.near = [] if fresh else [calc.build(m, live, i, self.suspicious_from) for _, m, live, i in near[:3]]
        self.stats = {"events": len(groups), "matched": matched, "books": sorted(books)}
        self.version += 1
        return self.sorted()

    def _match(self, sport: str, live: bool, group: list[tuple], old: Cached | None, now: float) -> Cached:
        """Вилки одного матчу. Пошук запускаємо, лише коли змінився якийсь коефіцієнт або їхній склад."""
        key = (live, self.min_profit, *((number, id(e), swapped) for e, swapped, number in group))
        if old and old.key == key and old.at <= now <= old.until:
            return old
        limit = self.max_age_live if live else self.max_age
        # У лайві одні контори рахують фору від поточного рахунку, інші від початку матчу.
        no_hcap = live and sport in ("football", "hockey")
        quotes: list[Quote] = []
        until = math.inf
        for e, swapped, _ in group:
            for q in e.quotes:
                if no_hcap and q.market == HCAP:
                    continue
                age = now - q.ts
                if age < -5:
                    until = min(until, q.ts - 6)     # ще зарано: перевіримо наступного разу
                elif age <= limit:
                    until = min(until, q.ts + limit)
                    quotes.append(calc.flip(q) if swapped else q)
        names = {q.book for q in quotes}
        if len(names) < 2:
            return Cached(key, now, until, names, (), [], [])
        which = [(q.book, q.market, q.scope, q.outcome, q.line) for q in quotes]
        prices = (live, self.min_profit, which, [(q.odds, q.commission) for q in quotes],
                  # Одну ставку контора дала двічі: перемагає новіша, тож час теж важливий.
                  [q.ts for q in quotes] if len(set(which)) < len(which) else None)
        if old and old.prices == prices:
            # Ціни ті самі, але час перевірки, ліміт чи посилання могли оновитись: беремо плечі з нових даних.
            items = [(*i[:3], tuple(self._leg(quotes[n], sport, as_win) for n, as_win in place), i[4])
                     for i, place in zip(old.items, old.places)]
            return Cached(key, now, until, names, prices, items, old.places)
        items = calc.find_arbs(sport, quotes, self.min_profit, near=NEAR)
        return Cached(key, now, until, names, prices, items, [self._places(i[3], quotes, sport) for i in items])

    @staticmethod
    def _leg(q: Quote, sport: str, as_win: bool) -> Quote:
        return calc.as_result(q, sport) if as_win else q

    @staticmethod
    def _places(legs: tuple[Quote, ...], quotes: list[Quote], sport: str) -> tuple:
        """Плече це або сам коефіцієнт зі списку, або фора ±0.5, перетворена на результат матчу."""
        def find(leg: Quote) -> tuple[int, bool]:
            for n, q in enumerate(quotes):
                if q is leg:
                    return n, False
            return next((n, True) for n, q in enumerate(quotes) if q.book == leg.book and calc.as_result(q, sport) == leg)
        return tuple(find(leg) for leg in legs)

    def sorted(self) -> list[Arb]:
        return sorted(self.arbs.values(), key=lambda a: (a.suspicious, -a.profit))

    def _log_closed(self, closed: list[Arb], now: float) -> None:
        """Історія показує, скільки вилки живуть насправді."""
        if not self.history or not closed:
            return
        new = not self.history.exists()
        with self.history.open("a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["found", "lived_sec", "live", "sport", "match", "market", "profit", "suspicious", "legs", "start"])
            for a in closed:
                w.writerow([int(a.first_seen), round(now - a.first_seen), int(a.live), a.sport,
                            f"{a.home} - {a.away}", a.market, a.profit, int(a.suspicious),
                            "; ".join(f"{x.quote.book} {x.label} {x.quote.odds}" for x in a.legs), int(a.start)])

    async def run(self) -> None:
        while True:
            # Навіть без нових даних перераховуємо: застарілі коефіцієнти мають зникати.
            try:
                await asyncio.wait_for(self.dirty.wait(), 2)
            except TimeoutError:
                pass
            self.dirty.clear()
            try:
                await asyncio.to_thread(self.recompute)
            except Exception:
                log.exception("помилка перерахунку")
                self.arbs, self.near = {}, []    # краще нічого, ніж застарілі вилки
                self.version += 1
            async with self.changed:
                self.changed.notify_all()
            await asyncio.sleep(0.7)
