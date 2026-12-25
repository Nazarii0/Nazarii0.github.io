"""Навчальні дані для перевірки сторінки. Вмикається лише ключем --demo і позначається на сайті."""
from __future__ import annotations

import random
import time

from ..models import FULL, HCAP, REG, RESULT, TOTAL, Event, Quote
from .base import Job, Source

GAMES = [
    ("football", "Приклад: Ліга чемпіонів", "Real Madrid", "Manchester City", 5, False),
    ("football", "Приклад: УПЛ", "Shakhtar Donetsk", "Dynamo Kyiv", 26, False),
    ("tennis", "Приклад: ATP", "Novak Djokovic", "Jannik Sinner", 3, False),
    ("basketball", "Приклад: NBA", "Boston Celtics", "Denver Nuggets", 9, False),
    ("hockey", "Приклад: NHL", "Toronto Maple Leafs", "Boston Bruins", -0.6, True),
    ("esports", "Приклад: CS2", "Natus Vincere", "FaZe Clan", -0.3, True),
]


class Demo(Source):
    name = "demo"

    def jobs(self) -> list[Job]:
        self.t0 = time.time()
        return [Job(b, 2, lambda b=b, i=i: self.collect(b, i)) for i, b in enumerate(["Демо-БК 1", "Демо-БК 2", "Демо-БК 3"])]

    async def collect(self, book: str, n: int) -> list[Event]:
        now, out = time.time(), []
        for i, (sport, league, home, away, hours, live) in enumerate(GAMES):
            rnd = random.Random(f"{int(now // (6 if live else 25))}{book}{i}")
            e = Event(f"demo{n}", str(i), sport, league, home, away, self.t0 + hours * 3600, live)
            q = lambda m, s, k, o, line=None: e.quotes.append(Quote(book, m, s, k, round(o * rnd.uniform(.95, 1.045), 2), now, line,
                                                               40 if n == 1 else None, "USDC" if n == 1 else ""))
            if sport == "football":
                for k, o in (("H", 2.6), ("D", 3.5), ("A", 2.7)):
                    q(RESULT, REG, k, o)
                q(TOTAL, REG, "over", 1.95, 2.5), q(TOTAL, REG, "under", 1.95, 2.5)
                q(HCAP, REG, "home", 1.94, -0.25), q(HCAP, REG, "away", 1.94, -0.25)
            else:
                q(RESULT, FULL, "H", 1.96), q(RESULT, FULL, "A", 1.96)
                if sport in ("basketball", "hockey"):
                    line = 221.5 if sport == "basketball" else 5.5
                    q(TOTAL, FULL, "over", 1.95, line), q(TOTAL, FULL, "under", 1.95, line)
            out.append(e)
        return out
