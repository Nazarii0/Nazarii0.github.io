"""Головна перевірка: кожну знайдену вилку програємо на всіх можливих рахунках."""
import random
import time

import pytest

from arb.calc import as_result, build, drop_broken, find_arbs, flip, stakes
from arb.matching import Match
from arb.models import FULL, HCAP, REG, RESULT, TOTAL, Quote

NOW = time.time()


def q(book, market, outcome, odds, line=None, scope=REG, **kw):
    return Quote(book, market, scope, outcome, odds, NOW, line, **kw)


def payout(x: Quote, stake: float, h: int, a: int) -> float:
    """Скільки поверне контора за рахунку h:a (незалежна від calc.py реалізація)."""
    if x.market == RESULT:
        r = "H" if h > a else "A" if a > h else "D"
        return stake * x.net if r in x.outcome else 0
    if x.market == TOTAL:
        diff = h + a - x.line if x.outcome == "over" else x.line - h - a
    else:
        diff = h - a + x.line if x.outcome == "home" else a - h - x.line
    total = 0
    for part in ([diff] if (x.line * 2) % 1 == 0 else [diff - .25, diff + .25]):
        s = stake if (x.line * 2) % 1 == 0 else stake / 2
        total += s * x.net if part > 0 else s if part == 0 else 0
    return total


@pytest.mark.parametrize("seed", range(150))
def test_every_arb_never_loses(seed):
    r = random.Random(seed)
    sport, scope = r.choice([("football", REG), ("basketball", FULL), ("hockey", REG), ("hockey", FULL)])
    quotes = []
    for b in "ABCDE":
        fee = r.choice([0, 0, .02, .05])
        outs = ["H", "D", "A", "HD", "DA", "HA"] if scope == REG else ["H", "A"]
        base = {"H": 2.7, "D": 3.4, "A": 2.7, "HD": 1.55, "DA": 1.55, "HA": 1.4} if scope == REG else {"H": 2, "A": 2}
        quotes += [q(b, RESULT, o, base[o] * r.uniform(.85, 1.25), scope=scope, commission=fee) for o in outs]
        for line in (-1, -.75, -.5, -.25, 0, .25, .5, 1):
            quotes += [q(b, HCAP, o, 1.95 * r.uniform(.85, 1.2), line, scope, commission=fee) for o in ("home", "away")]
        for line in (2, 2.25, 2.5, 2.75, 3):
            quotes += [q(b, TOTAL, o, 1.95 * r.uniform(.85, 1.2), line, scope, commission=fee) for o in ("over", "under")]
    found = find_arbs(sport, quotes, 0.1)
    assert found
    for market, sc, profit, legs, wide in found:
        assert len({x.book for x in legs}) >= 2 and {x.scope for x in legs} == {sc}
        st, worst = stakes([x.net for x in legs], 1000)
        assert worst == pytest.approx(profit * 10, abs=1e-6)
        results = [sum(payout(x, s, h, a) for x, s in zip(legs, st)) - 1000
                   for h in range(8) for a in range(8) if scope == REG or h != a]
        assert min(results) >= -1e-6, (legs, min(results))
        # Повернення бувають лише на цілих і чвертних лініях. Без них прибуток гарантований повністю.
        if all(x.line is None or x.line % 1 == .5 for x in legs):
            assert min(results) >= profit * 10 - 1e-6


def test_known_example():
    f = find_arbs("tennis", [q("A", RESULT, "H", 2.1, scope=FULL), q("B", RESULT, "A", 2.1, scope=FULL)], .1)
    assert len(f) == 1 and f[0][2] == pytest.approx(5)


def test_no_arb_when_margin():
    assert not find_arbs("tennis", [q("A", RESULT, "H", 1.9, scope=FULL), q("B", RESULT, "A", 1.95, scope=FULL)], 0)


def test_scopes_do_not_mix():
    assert not find_arbs("hockey", [q("A", RESULT, "H", 3, scope=REG), q("B", RESULT, "A", 3, scope=FULL)], 0)


def test_two_way_result_is_not_enough_with_draw():
    assert not find_arbs("football", [q("A", RESULT, "H", 3), q("B", RESULT, "A", 3)], 0)


def test_commission_kills_arb():
    a = [q("A", RESULT, "H", 2.01, scope=FULL), q("B", RESULT, "A", 2.01, scope=FULL)]
    assert find_arbs("tennis", a, .1)
    a[0].commission = .05
    assert not find_arbs("tennis", a, .1)


def test_broken_market_is_dropped():
    bad = [q("A", HCAP, "home", 3, -1), q("A", HCAP, "away", 3, -1)]
    assert drop_broken(bad) == []
    assert drop_broken([q("A", TOTAL, "over", 9, 2.5)]) == []          # друга сторона закрита
    assert drop_broken([q("A", TOTAL, "over", 1.9, 2.3)]) == []        # неможлива лінія


def test_flip_twice_is_identity():
    for x in (q("A", HCAP, "home", 2, -1.5), q("A", RESULT, "HD", 1.5), q("A", TOTAL, "over", 2, 2.5)):
        assert flip(flip(x)) == x
    f = flip(q("A", HCAP, "home", 2, -1.5))
    assert (f.outcome, f.line) == ("away", 1.5)


def test_half_handicap_as_result():
    assert as_result(q("A", HCAP, "away", 2, -.5), "football").outcome == "DA"
    assert as_result(q("A", HCAP, "home", 2, .5), "football").outcome == "HD"
    assert as_result(q("A", HCAP, "home", 2, -.5, FULL), "tennis") is None


def test_rounding_reported_honestly():
    s, worst = stakes([2.1, 2.1], 1000, 50)
    assert s == [500, 500] and worst == pytest.approx(50)


def test_limits_and_suspicious():
    m = Match("m1", "tennis", "A", "B", NOW, "")
    legs = [q("X", RESULT, "H", 2.5, scope=FULL, max_stake=100, currency="USDC"), q("Y", RESULT, "A", 2.5, scope=FULL)]
    a = build(m, False, find_arbs("tennis", legs, 0)[0], 12)
    assert a.max_total == pytest.approx(200) and a.suspicious and a.profit == 25
