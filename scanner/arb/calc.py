"""Математика вилок."""
from __future__ import annotations

import itertools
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
                 q.commission, q.url, q.since)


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
    return Quote(q.book, RESULT, q.scope, o, q.odds, q.ts, None, q.max_stake, q.currency, q.commission, q.url, q.since)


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


def edge(legs: tuple[Quote, ...]) -> float:
    return 1 / sum(1 / q.net for q in legs) - 1


def stakes(odds: list[float], total: float, step: float = 0) -> tuple[list[float], float]:
    """Суми ставок і найгірший прибуток у грошах. Округлення враховане."""
    inv = sum(1 / o for o in odds)
    s = [total / o / inv for o in odds]
    if step:
        s = [max(step, round(x / step) * step) for x in s]
    return s, min(x * o for x, o in zip(s, odds)) - sum(s)


def find_arbs(sport: str, quotes: list[Quote], min_profit: float,
              per_market: int = 12) -> list[tuple[str, str, float, tuple[Quote, ...], bool]]:
    """Повертає (ринок, період, прибуток %, плечі, чи різні лінії)."""
    quotes = drop_broken(quotes)
    quotes += [r for q in quotes if (r := as_result(q, sport))]
    by: dict[tuple, dict[str, Quote]] = defaultdict(dict)   # (ринок, період, результат, лінія) -> контора -> найкраща
    for q in quotes:
        d = by[q.market, q.scope, q.outcome, q.line]
        if q.book not in d or q.net > d[q.book].net:
            d[q.book] = q
    top = {k: sorted(d.values(), key=lambda q: -q.net)[:8] for k, d in by.items()}
    found = []

    def combos(*sides: list[Quote]):
        for legs in itertools.product(*sides):
            if len({q.book for q in legs}) < 2:
                continue
            p = edge(legs) * 100
            if p >= min_profit:
                yield p, legs

    for scope in (REG, FULL):
        res = []
        for s in WITH_DRAW if scope == REG else NO_DRAW:
            res += combos(*(top.get((RESULT, scope, o, None), []) for o in s))
        res.sort(key=lambda x: -x[0])
        found += [(RESULT, scope, p, legs, False) for p, legs in res[:per_market]]

        for market, a, b in ((TOTAL, "over", "under"), (HCAP, "home", "away")):
            la = [(k[3], v) for k, v in top.items() if k[:3] == (market, scope, a)]
            lb = [(k[3], v) for k, v in top.items() if k[:3] == (market, scope, b)]
            same, wide = [], []
            for x, qa in la:
                for y, qb in lb:
                    # Більше X + менше Y закриває все, коли X <= Y. Для форы навпаки.
                    gap = y - x if market == TOTAL else x - y
                    if gap < 0:
                        continue
                    (wide if gap else same).extend(combos(qa, qb))
            for group, is_wide in ((same, False), (wide, True)):
                group.sort(key=lambda x: -x[0])
                found += [(market, scope, p, legs, is_wide) for p, legs in group[:per_market]]
    return found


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
        notes.append(f"Якщо матч скасують, {' і '.join(markets)} розрахує його за своїми правилами, а контора просто поверне ставку")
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
