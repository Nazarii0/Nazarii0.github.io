"""Математика вилок."""
from __future__ import annotations

import math
from collections import defaultdict

from .models import FULL, HCAP, REG, RESULT, TOTAL, Arb, Leg, Quote

SWAP = {"H": "A", "A": "H", "D": "D", "HD": "DA", "DA": "HD", "HA": "HA", "home": "away", "away": "home"}

# Набори результатів, які разом закривають усі варіанти матчу.
WITH_DRAW = [("H", "D", "A"), ("H", "DA"), ("HD", "A"), ("D", "HA")]
NO_DRAW = [("H", "A")]

# Де фора ±0.5 з овертаймом те саме, що перемога команди.
PREDICTION = {"Polymarket", "Kalshi"}        # ринки прогнозів: правила скасування інші, ніж у контор
HALF_IS_WIN = {"basketball", "hockey", "baseball"}


def flip(q: Quote) -> Quote:
    """Та сама ставка, коли господарі й гості записані навпаки."""
    if q.market == TOTAL:
        return q
    line = -q.line if q.market == HCAP and q.line is not None else q.line
    return Quote(q.book, q.market, q.scope, SWAP[q.outcome], q.odds, q.ts, line, q.max_stake, q.currency,
                 q.commission, q.url, q.since, q.void)


def valid_quote(q: Quote) -> bool:
    if not 1.01 <= q.odds <= 200 or not 0 <= q.commission < 0.2:
        return False
    if q.market == RESULT:
        return q.outcome in SWAP and q.outcome not in ("home", "away")
    if q.line is None or (q.line * 4) % 1:
        return False
    return q.outcome in (("over", "under") if q.market == TOTAL else ("home", "away"))


def drop_broken(quotes: list[Quote]) -> list[Quote]:
    """Викидає ринки, де сама контора нібито роздає гроші: це збій або неправильно прочитана лінія."""
    groups: dict[tuple, dict[str, Quote]] = defaultdict(dict)
    for q in quotes:
        if valid_quote(q):
            old = groups[q.book, q.market, q.scope, q.line].get(q.outcome)
            if old is None or q.ts > old.ts:
                groups[q.book, q.market, q.scope, q.line][q.outcome] = q
    out = []
    for (_, market, scope, _), g in groups.items():
        sets = [("over", "under")] if market == TOTAL else [("home", "away")] if market == HCAP else \
            (WITH_DRAW if scope == REG else NO_DRAW)
        full = [s for s in sets if all(o in g for o in s)]
        if any(sum(1 / g[o].odds for o in s) < 0.98 for s in full):
            continue
        if full or market == RESULT:
            out += g.values()
    return out


def as_result(q: Quote, sport: str) -> Quote | None:
    """Фора ±0.5 це перемога або подвійний шанс: порівнюємо її ще й з результатом матчу."""
    if q.market != HCAP or q.line not in (-0.5, 0.5):
        return None
    if q.scope == REG:
        o = ("H" if q.line < 0 else "HD") if q.outcome == "home" else ("DA" if q.line < 0 else "A")
    elif sport in HALF_IS_WIN:
        o = "H" if q.outcome == "home" else "A"
    else:
        return None
    return Quote(q.book, RESULT, q.scope, o, q.odds, q.ts, None, q.max_stake, q.currency, q.commission, q.url, q.since, q.void)


def _num(x: float) -> str:
    return f"{x:g}"


def label(q: Quote, home: str, away: str) -> str:
    if q.market == RESULT:
        return {"H": f"Перемога {home}", "A": f"Перемога {away}", "D": "Нічия", "HD": f"{home} не програє",
                "DA": f"{away} не програє", "HA": "Нічиєї не буде"}[q.outcome]
    if q.market == TOTAL:
        return ("Більше " if q.outcome == "over" else "Менше ") + _num(q.line)
    line = q.line if q.outcome == "home" else -q.line
    return f"Фора {home if q.outcome == 'home' else away} ({'+' if line > 0 else ''}{_num(line)})"


def stakes(odds: list[float], total: float, step: float = 0) -> tuple[list[float], float]:
    """Суми ставок і найгірший прибуток у грошах. Округлення враховане."""
    inv = sum(1 / o for o in odds)
    s = [total / o / inv for o in odds]
    if step:
        s = [max(step, round(x / step) * step) for x in s]
    return s, min(x * o for x, o in zip(s, odds)) - sum(s)


def edge(legs: tuple[Quote, ...]) -> float:
    return 1 / sum(1 / q.net for q in legs) - 1


def _limit(profit: float) -> float:
    """Сума обернених коефіцієнтів, за якої прибуток точно менший. Запас на похибку, точну межу перевіряє сам прибуток."""
    return 1 / (1 + profit / 100) * (1 + 1e-9) if profit > -100 else math.inf


class _Search:
    """Перебір пар і трійок. Коефіцієнти в кожному списку йдуть від найкращого, тож безнадійні гілки кидаємо одразу."""

    def __init__(self, min_profit: float, near: float | None) -> None:
        self.min_profit, self.limit = min_profit, _limit(min_profit)
        self.found: list[tuple[float, tuple[Quote, ...]]] = []
        # Найкраща пара нижче порога: потрібна лише одна, тож решту не збираємо й не сортуємо.
        self.near, self.best = near, None
        self.best_sum = _limit(near) if near is not None else 0.0

    def add(self, sides: tuple) -> None:
        if all(sides):
            self._walk(sides, 0, 0.0, ())

    def _walk(self, sides: tuple, depth: int, total: float, legs: tuple) -> None:
        last = depth == len(sides) - 1
        for inv, q in sides[depth]:
            s = low = total + inv
            for rest in sides[depth + 1:]:
                low += rest[0][0]
            if low > self.limit and low >= self.best_sum:
                return
            if not last:
                self._walk(sides, depth + 1, s, (*legs, q))
            elif any(x.book != q.book for x in legs):
                p = edge((*legs, q)) * 100
                if p >= self.min_profit:
                    self.found.append((p, (*legs, q)))
                elif self.near is not None and p >= self.near and (self.best is None or p > self.best[0]):
                    self.best, self.best_sum = (p, (*legs, q)), s * (1 + 1e-12)     # запас на похибку


def find_arbs(sport: str, quotes: list[Quote], min_profit: float, per_market: int = 12,
              near: float | None = None) -> list[tuple[str, str, float, tuple[Quote, ...], bool]]:
    """Повертає (ринок, період, прибуток %, плечі, чи різні лінії).

    Якщо вилок немає і задано near, повертає одну найкращу пару з прибутком від near («майже вилка»).
    """
    quotes = drop_broken(quotes)
    quotes += [r for q in quotes if (r := as_result(q, sport))]
    by: dict[tuple, dict[str, Quote]] = defaultdict(dict)   # (ринок, період, результат, лінія) -> контора -> найкраща
    for q in quotes:
        d = by[q.market, q.scope, q.outcome, q.line]
        if q.book not in d or q.net > d[q.book].net:
            d[q.book] = q
    # Лінії кожного боку ринку: (ринок, період, результат) -> [(лінія, [(1 / коефіцієнт, ставка), ...]), ...]
    top: dict[tuple, list] = defaultdict(list)
    for (market, scope, outcome, line), d in by.items():
        top[market, scope, outcome].append((line, [(1 / q.net, q) for q in sorted(d.values(), key=lambda q: -q.net)[:8]]))
    found, close = [], []

    def take(market: str, scope: str, wide: bool, s: _Search) -> None:
        s.found.sort(key=lambda x: -x[0])
        found.extend((market, scope, p, legs, wide) for p, legs in s.found[:per_market])
        if s.best:
            close.append((market, scope, *s.best, wide))

    for scope in (REG, FULL):
        res = _Search(min_profit, near)
        for outcomes in WITH_DRAW if scope == REG else NO_DRAW:
            res.add(tuple(dict(top.get((RESULT, scope, o), ())).get(None, ()) for o in outcomes))
        take(RESULT, scope, False, res)

        for market, a, b in ((TOTAL, "over", "under"), (HCAP, "home", "away")):
            same, wide = _Search(min_profit, near), _Search(min_profit, near)
            for x, qa in top.get((market, scope, a), ()):
                for y, qb in top.get((market, scope, b), ()):
                    # Більше X + менше Y закриває все, коли X <= Y. Для форы навпаки.
                    gap = y - x if market == TOTAL else x - y
                    if gap >= 0:
                        (wide if gap else same).add((qa, qb))
            take(market, scope, False, same)
            take(market, scope, True, wide)
    return found or ([max(close, key=lambda i: i[2])] if close else [])


def build(match, live: bool, item, suspicious_from: float) -> Arb:
    market, scope, profit, legs, wide = item
    inv = sum(1 / q.net for q in legs)
    notes = []
    if market in (TOTAL, HCAP) and any(q.line % 1 != 0.5 for q in legs):
        notes.append("Можливе повернення ставки: тоді прибуток буде меншим або нульовим")
    if wide:
        notes.append(f"Коридор: якщо рахунок влучить між лініями, виграють обидві ставки, а це приблизно +{(2 / inv - 1) * 100:.0f}%")
    if match.sport == "tennis":
        notes.append("Перевір правила обох контор на випадок зняття гравця")
    if (markets := sorted({q.book for q in legs} & PREDICTION)):
        # Контора повертає ставку, а біржа прогнозів закриває частку за ціною зі своїх правил.
        back = [q.net * q.void if q.void is not None else None if q.book in PREDICTION else 1 for q in legs]
        if None in back:
            notes.append(f"Якщо матч скасують, {' і '.join(markets)} розрахує його за своїми правилами, а контора просто поверне ставку")
        else:
            total = (sum(b / q.net for b, q in zip(back, legs)) / inv - 1) * 100
            much = f"{'плюс' if total >= 0 else 'мінус'} приблизно {abs(total):.0f}% банку" if abs(total) >= 2 else "вийдеш приблизно в нуль"
            notes.append(f"Якщо матч зовсім скасують: {much}. Контора поверне ставку, а {' і '.join(markets)} закриє її за своїми правилами")
    if any(q.commission for q in legs):
        notes.append("Комісію біржі вже враховано")
    limits = [q.max_stake * q.net * inv for q in legs if q.max_stake]
    currencies = {q.currency for q in legs if q.max_stake}
    suspicious = profit >= suspicious_from
    if suspicious:
        notes.insert(0, "Завеликий прибуток: найімовірніше, помилка в лінії, і контора скасує ставку")
    key = "|".join([match.id, market, scope] + [f"{q.book}:{q.outcome}:{q.line}" for q in legs])
    return Arb(key, match.id, match.sport, match.league, match.home, match.away, match.start, live, market, scope,
               round(profit, 2), [Leg(q, label(q, match.home, match.away), 1 / q.net / inv) for q in legs], notes,
               suspicious, round(min(limits), 2) if limits and len(currencies) == 1 else None)
