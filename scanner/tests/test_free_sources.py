"""Джерела без ключів. Відповіді скорочено зі справжніх, знятих 22.12.2026."""

import pytest

from arb.alerts import Alerts, text
from arb.engine import Engine
from arb.models import FULL, HCAP, REG, RESULT, TOTAL, Event, Quote
from arb.sources.altenar import Betking, Beton, meaning
from arb.sources.vbet import MARKETS, SIDES, Vbet

NOW = 1_797_940_000

def rows(e):
    return {(q.market, q.scope, q.outcome, q.line, q.odds) for q in e.quotes}

def altenar(markets, odds, **kw):
    return {"events": [{"id": 17974409, "name": "Inter vs. Lazio", "startDate": "2026-12-22T20:00:00Z", "sportId": 66,
                        "champId": 9, "marketIds": [m["id"] for m in markets], **kw}],
            "champs": [{"id": 9, "name": "Supercup "}], "markets": markets, "odds": odds}

def test_altenar_prices_links_and_best_duplicate():
    d = altenar([{"id": 1, "typeId": 1, "name": "1x2", "oddIds": [1, 2, 3]}, {"id": 2, "typeId": 1, "name": "1x2 0%", "oddIds": [4]},
                 {"id": 3, "typeId": 18, "name": "Total", "sv": "2.5", "oddIds": [5, 6]},
                 {"id": 4, "typeId": 11, "name": "Draw no bet", "oddIds": [7]},
                 {"id": 5, "typeId": 18, "name": "1st half - total", "sv": "1.5", "oddIds": [5]}],
                [{"id": 1, "typeId": 1, "price": 1.7778, "oddStatus": 0}, {"id": 2, "typeId": 2, "price": 4, "oddStatus": 0},
                 {"id": 3, "typeId": 3, "price": 4.2, "oddStatus": 7}, {"id": 4, "typeId": 1, "price": 1.8421, "oddStatus": 0},
                 {"id": 5, "typeId": 12, "price": 1.9, "oddStatus": 0}, {"id": 6, "typeId": 13, "price": 1.8, "oddStatus": 0},
                 {"id": 7, "typeId": 3, "price": 3.1, "oddStatus": 0}])
    (e,) = Betking({}, "", None).parse(d, 66, False, NOW)
    assert (e.home, e.away, e.league) == ("Inter", "Lazio", "Supercup")
    assert rows(e) == {(RESULT, REG, "H", None, 1.84), (RESULT, REG, "D", None, 4), (TOTAL, REG, "over", 2.5, 1.9),
                       (TOTAL, REG, "under", 2.5, 1.8), (HCAP, REG, "away", 0.0, 3.1)}
    assert e.quotes[0].url == "https://betkings.com.ua/sports-book/?page=event&eventId=17974409&sportId=66"
    (e,) = Beton({}, "", None).parse(d, 66, False, NOW)
    assert e.quotes[0].url == "https://beton.ua/sportsbook/page/event/eventId/17974409/sportId/66"

def test_altenar_skips_outrights_and_far_events():
    s = Beton({"hours": 1}, "", None)
    assert s.parse(altenar([], []), 66, False, NOW) == []
    assert s.parse(altenar([], [], name="Winner"), 66, False, NOW + 10_000) == []

@pytest.mark.parametrize("args, scope", [(("hockey", 406, "Winner (incl. overtime and penalties)"), FULL),
                                         (("hockey", 1, "1x2"), REG), (("basketball", 225, "Total (incl. OT)"), FULL)])
def test_altenar_scope(args, scope):
    assert meaning(*args)[1] == scope

@pytest.mark.parametrize("args", [("basketball", 219, "Winner"), ("tennis", 186, "1st set winner"),
                                  ("football", 1, "1st half - 1x2"), ("basketball", 1, "1x2")])
def test_altenar_unknown_market_is_skipped(args):
    assert meaning(*args) is None

def test_vbet():
    def m(name, mt, *ev, **kw):
        return {"name": name, "market_type": mt, "event": {str(i): dict(zip(("type_1", "base", "price"), x)) for i, x in enumerate(ev)}, **kw}
    g = {"id": 31879290, "team1_name": "Newcastle United", "team2_name": "Manchester City", "start_ts": NOW + 60, "market": {
        "1": m("Match Result", "MatchResult", ("W1", None, 3.84), ("X", None, 4.1), ("W2", None, 1.83)),
        "2": m("Goals Asian Handicap", "AsianHandicapAsian", ("Home", 0.75, 1.9), ("Away", -0.75, 1.95)),
        "3": m("Match Result - Early Payout", "MatchResult", ("W1", None, 3.5)),
        "4": m("Total Goals", "OverUnder", ("Over", 2.5, 1.7), is_blocked=True)}}
    d = {"region": {"1": {"alias": "Saudi Arabia", "competition": {"538": {"id": 538, "name": "PL", "game": {
        "1": g, "2": {"id": 2, "team1_name": "Outright", "start_ts": NOW}}}}}}}
    (e,) = Vbet({}, "", None).parse(d, "Soccer", False, NOW)
    assert rows(e) == {(RESULT, REG, "H", None, 3.84), (RESULT, REG, "D", None, 4.1), (RESULT, REG, "A", None, 1.83),
                       (HCAP, REG, "home", .75, 1.9), (HCAP, REG, "away", .75, 1.95)}
    assert e.quotes[0].url == "https://www.vbet.ua/uk/sports/pre-match/event-view/Soccer/Saudi%20Arabia/538-x/31879290-x"
    assert {m for m, _ in MARKETS.values()} == set(SIDES)

def make(a, b):
    e = Engine({"min_profit": .5})
    for s, h, w in (("s1", *a), ("s2", *b)):
        e.update(s, "p", [Event(s, "1", "tennis", "ATP", "Novak Djokovic", "Jannik Sinner", NOW + 3600, False,
                                [Quote(s, RESULT, FULL, "H", h, NOW), Quote(s, RESULT, FULL, "A", w, NOW)])])
    e.recompute(NOW)
    return e

def test_near_only_when_there_are_no_arbs():
    e = make((1.99, 1.7), (1.7, 1.99))
    assert not e.arbs and [a.profit for a in e.near] == [-.5]
    e = make((2.1, 1.7), (1.7, 2.1))
    assert e.arbs and not e.near
    assert make((1.7, 1.7), (1.7, 1.7)).near == []

def test_alert_waits_then_fires_once():
    e = make((2.1, 1.7), (1.7, 2.1))
    al = Alerts({}, "SECRET", "1", None)
    assert al.pick(e.sorted(), NOW + 5) == []
    (a,) = al.pick(e.sorted(), NOW + 11)
    assert al.pick(e.sorted(), NOW + 12) == [] and al.pick(e.sorted(), NOW + 4000)
    t = text(a, 1000)
    assert "5.00% (+50 ₴ з 1000 ₴)" in t and "постав 500 ₴" in t and "SECRET" not in t
    a.suspicious = True
    assert Alerts({}, "x", "1", None).pick([a], NOW + 11) == []
