"""Памʼять сканера: зберігає свіжі коефіцієнти й перераховує вилки."""
from __future__ import annotations

import asyncio
import csv
import logging
import time
from collections import defaultdict
from pathlib import Path

from . import calc
from .matching import Matcher
from .models import HCAP, Arb, Event

log = logging.getLogger("arb")
NEAR = -5          # від якого відсотка показуємо «майже вилки»


class Engine:
    def __init__(self, cfg: dict, history: Path | None = None) -> None:
        self.min_profit = cfg.get("min_profit", 0.5)
        self.suspicious_from = cfg.get("suspicious_from", 12)
        self.max_age = cfg.get("max_age_prematch", 180)
        self.max_age_live = cfg.get("max_age_live", 12)
        self.history = history
        self.parts: dict[tuple[str, str], list[Event]] = {}
        self.since: dict[tuple[str, str], dict[tuple, tuple]] = {}   # коли кожен коефіцієнт змінився востаннє
        self.matcher = Matcher()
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
        self.parts[source, part] = events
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
                groups[m.id].append((e, swapped))
        self.matcher.prune(alive)

        fresh: dict[str, Arb] = {}
        matched, near = 0, []
        for mid, items in groups.items():
            m, live = self.matcher.matches[mid], mid in live_ids
            limit = self.max_age_live if live else self.max_age
            quotes = [calc.flip(q) if sw else q for e, sw in items for q in e.quotes
                      if -5 <= now - q.ts <= limit
                      # У лайві одні контори рахують фору від поточного рахунку, інші від початку матчу.
                      and not (live and m.sport in ("football", "hockey") and q.market == HCAP)]
            names = {q.book for q in quotes}
            books |= names
            if len(names) < 2:
                continue
            matched += 1
            items = calc.find_arbs(m.sport, quotes, min(self.min_profit, NEAR))
            if items:
                top = max(items, key=lambda i: i[2])
                near.append((top[2], m, live, top))
            for item in items:
                if item[2] < self.min_profit:
                    continue
                a = calc.build(m, live, item, self.suspicious_from)
                a.first_seen = self.arbs[a.id].first_seen if a.id in self.arbs else now
                fresh[a.id] = a
        self._log_closed([a for i, a in self.arbs.items() if i not in fresh], now)
        self.arbs = fresh
        near.sort(key=lambda x: -x[0])
        self.near = [] if fresh else [calc.build(m, live, i, self.suspicious_from) for _, m, live, i in near[:3]]
        self.stats = {"events": len(groups), "matched": matched, "books": sorted(books)}
        self.version += 1
        return self.sorted()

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
                w.writerow(["found", "lived_sec", "live", "sport", "match", "market", "profit", "suspicious", "legs"])
            for a in closed:
                w.writerow([int(a.first_seen), round(now - a.first_seen), int(a.live), a.sport,
                            f"{a.home} - {a.away}", a.market, a.profit, int(a.suspicious),
                            "; ".join(f"{x.quote.book} {x.label} {x.quote.odds}" for x in a.legs)])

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
