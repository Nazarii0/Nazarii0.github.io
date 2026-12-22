import pytest

from arb.matching import Matcher
from arb.models import Event
from arb.names import similarity


@pytest.mark.parametrize("a,b", [
    ("Manchester United", "Man Utd"), ("Paris Saint-Germain", "Paris SG"), ("FC Bayern München", "Bayern Munich"),
    ("Dynamo Kyiv", "Динамо Київ"), ("Shakhtar Donetsk", "Шахтар Донецьк"), ("N. Djokovic", "Novak Djokovic"),
    ("Djokovic, Novak", "Novak Djokovic"), ("Bayer 04 Leverkusen", "Bayer Leverkusen"), ("1. FC Köln", "FC Cologne"),
    ("Al-Hilal", "Al Hilal SFC"), ("Borussia Mönchengladbach", "B. Monchengladbach"), ("Inter", "Inter Milan"),
    ("Real Madrid (W)", "Real Madrid Women"), ("Spain U21", "Spain Under 21"), ("Lyon", "Olympique Lyonnais"),
    ("NAVI", "Natus Vincere"), ("Barcelona B", "Barcelona II"),
])
def test_same(a, b):
    assert similarity(a, b) and similarity(b, a)


@pytest.mark.parametrize("a,b", [
    ("Manchester United", "Manchester City"), ("Real Madrid", "Real Sociedad"), ("Real Madrid", "Real Madrid (W)"),
    ("Spain U21", "Spain U19"), ("Barcelona", "Barcelona B"), ("Inter Milan", "Inter Miami"),
    ("Dynamo Kyiv", "Dynamo Dresden"), ("Austria", "Australia"), ("A. Zverev", "M. Zverev"), ("Slovakia", "Slovenia"),
    ("United", "Manchester United"), ("Iran", "Iraq"), ("Sheffield United", "Sheffield Wednesday"),
    ("Niger", "Nigeria"), ("South Korea", "North Korea"), ("Borussia Dortmund", "Borussia Mönchengladbach"),
])
def test_different(a, b):
    assert not similarity(a, b) and not similarity(b, a)


def ev(src, i, h, a, t=100_000, sport="football"):
    return Event(src, i, sport, "", h, a, t)


def test_swapped_teams():
    m = Matcher()
    a, _ = m.assign(ev("x", "1", "Arsenal", "Chelsea"))
    b, sw = m.assign(ev("y", "9", "Chelsea FC", "Arsenal FC"))
    assert a is b and sw
    assert m.assign(ev("y", "9", "Chelsea FC", "Arsenal FC")) == (a, True)      # стабільно при повторі


def test_time_and_sport_must_agree():
    m = Matcher()
    a, _ = m.assign(ev("x", "1", "Arsenal", "Chelsea"))
    assert m.assign(ev("y", "1", "Arsenal", "Chelsea", 100_000 + 7200))[0] is not a
    assert m.assign(ev("z", "1", "Arsenal", "Chelsea", sport="basketball"))[0] is not a


def test_partial_names_need_exact_time():
    m = Matcher()
    a, _ = m.assign(ev("x", "1", "Brighton", "Everton"))
    assert m.assign(ev("y", "1", "Brighton Rangers", "Everton Vina", 100_000 + 900))[0] is not a


def test_ambiguous_is_not_guessed():
    m = Matcher()
    a, _ = m.assign(ev("x", "1", "Arsenal", "Chelsea"))
    b, _ = m.assign(ev("x", "2", "Arsenal", "Chelsea"))
    c, _ = m.assign(ev("y", "1", "Arsenal", "Chelsea"))
    assert len({a.id, b.id, c.id}) == 3


def test_moved_event_and_prune():
    m = Matcher()
    a, _ = m.assign(ev("x", "1", "Arsenal", "Chelsea"))
    m.assign(ev("y", "1", "Arsenal", "Chelsea"))
    b, _ = m.assign(ev("y", "1", "Arsenal", "Chelsea", 200_000))
    assert a is not b and list(a.members) == [("x", "1")]
    m.prune({("y", "1")})
    assert list(m.matches) == [b.id]
    m.prune(set())
    assert not m.matches and not m.index


def test_virtual_games_are_skipped():
    assert Matcher().assign(ev("x", "1", "Real Madrid (Nick) Esports", "Barcelona (Leo) Esports")) is None
