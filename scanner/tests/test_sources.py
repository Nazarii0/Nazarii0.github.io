"""Розбір відповідей. Приклади складені за офіційною документацією сервісів, а не зняті з живих API."""
import time

from arb.models import FULL, HCAP, REG, RESULT, TOTAL
from arb.sources.cloudbet import Cloudbet
from arb.sources.odds_api_io import OddsApiIo
from arb.sources.sxbet import SxBet
from arb.sources.the_odds_api import TheOddsApi

NOW = time.time()


def rows(e):
    return {(q.book, q.market, q.scope, q.outcome, q.line, q.odds) for q in e.quotes}


def test_odds_api_io():
    raw = {"id": 1, "home": "A", "away": "B", "date": "2026-12-25T15:00:00Z", "status": "pending",
           "league": {"name": "L"}, "urls": {"GG.bet": "https://gg.bet/x"}, "bookmakers": {"GG.bet": [
               {"name": "ML", "odds": [{"home": "2.10", "draw": "3.40", "away": "3.20"}]},
               {"name": "Spread", "odds": [{"hdp": -0.5, "home": "1.95", "away": "1.85"}]},
               {"name": "Totals", "odds": [{"hdp": 2.5, "over": "1.90", "under": "N/A", "max": 2250}]},
               {"name": "Corners", "odds": [{"hdp": 9.5, "over": "1.90"}]}]}}
    s = OddsApiIo({}, "k", None)
    e = s.parse(raw, "football", NOW)
    assert rows(e) == {("GG.bet", RESULT, REG, "H", None, 2.1), ("GG.bet", RESULT, REG, "D", None, 3.4),
                       ("GG.bet", RESULT, REG, "A", None, 3.2), ("GG.bet", HCAP, REG, "home", -.5, 1.95),
                       ("GG.bet", HCAP, REG, "away", -.5, 1.85), ("GG.bet", TOTAL, REG, "over", 2.5, 1.9)}
    assert e.quotes[0].url == "https://gg.bet/x"
    assert {q.market for q in s.parse(raw, "tennis", NOW).quotes} == {RESULT}
    raw["status"] = "settled"
    assert s.parse(raw, "football", NOW) is None


def test_the_odds_api():
    raw = {"id": "x", "sport_key": "icehockey_nhl", "sport_title": "NHL", "commence_time": "2026-12-25T00:00:00Z",
           "home_team": "Bruins", "away_team": "Leafs", "bookmakers": [
               {"key": "betfair_ex_eu", "title": "Betfair", "last_update": "2026-12-24T00:00:00Z", "markets": [
                   {"key": "h2h", "outcomes": [{"name": "Leafs", "price": 2.0}, {"name": "Bruins", "price": 1.9}]},
                   {"key": "h2h_lay", "outcomes": [{"name": "Leafs", "price": 2.1}]},
                   {"key": "spreads", "outcomes": [{"name": "Leafs", "price": 1.5, "point": 1.5},
                                                   {"name": "Bruins", "price": 2.6, "point": -1.5}]}]},
               {"key": "polymarket", "title": "Polymarket", "last_update": "2026-12-24T00:00:00Z", "markets": [
                   {"key": "h2h", "outcomes": [{"name": "Leafs", "price": 9.0}]}]}]}
    e = TheOddsApi({"sports": []}, "k", None).parse(raw)
    assert rows(e) == {("Betfair", RESULT, FULL, "A", None, 2.0), ("Betfair", RESULT, FULL, "H", None, 1.9),
                       ("Betfair", HCAP, FULL, "away", -1.5, 1.5), ("Betfair", HCAP, FULL, "home", -1.5, 2.6)}
    assert round(e.quotes[0].net, 4) == 1.95


def test_cloudbet():
    def sel(o, p, params="", st="SELECTION_ENABLED", side="BACK"):
        return {"outcome": o, "price": p, "params": params, "status": st, "side": side}
    raw = {"id": 5, "home": {"name": "A"}, "away": {"name": "B"}, "status": "TRADING", "startTime": "2026-12-25T15:00:00Z",
           "markets": {"soccer.match_odds": {"submarkets": {
               "period=ft": {"selections": [sel("home", 2), sel("draw", 3), sel("away", 4, st="SELECTION_DISABLED"),
                                            sel("away", 4, side="LAY")]},
               "period=1h": {"selections": [sel("home", 9)]}}},
               "soccer.asian_handicap": {"submarkets": {"period=ft": {"selections": [sel("away", 1.9, "handicap=-0.75")]}}}}}
    e = Cloudbet({}, "k", None).parse(raw, "soccer", "L", NOW)
    assert rows(e) == {("Cloudbet", RESULT, REG, "H", None, 2), ("Cloudbet", RESULT, REG, "D", None, 3),
                       ("Cloudbet", HCAP, REG, "away", -.75, 1.9)}
    assert Cloudbet({}, "k", None).parse(raw | {"status": "RESULTED"}, "soccer", "", NOW) is None


def market(t, one, line=None, sport="Soccer"):
    return {"type": t, "outcomeOneName": one, "teamOneName": "Paris Saint Germain", "teamTwoName": "Chelsea", "line": line,
            "sportLabel": sport, "sportXeventId": "L1", "leagueLabel": "UCL", "gameTime": NOW + 3600}


def test_sxbet_meaning_of_sides():
    p = SxBet.plan
    assert p(market(1, "Paris Saint Germain wins")) == (RESULT, REG, "H", "DA", None)
    assert p(market(1, "Chelsea")) == (RESULT, REG, "A", "HD", None)
    assert p(market(1, "Tie")) == (RESULT, REG, "D", "HA", None)
    assert p(market(3, "Paris Saint Germain -2", -2)) == (HCAP, REG, "home", "away", -2)
    assert p(market(3, "Chelsea -2", -2)) is None
    assert p(market(28, "Over 210.5", 210.5, "Basketball")) == (TOTAL, FULL, "over", "under", 210.5)
    assert p(market(52, "Paris Saint Germain")) is None            # футбол без нічиєї: незрозумілі правила
    assert p(market(77, "Over 1.5", 1.5)) is None                  # перший тайм не беремо


def test_sxbet_odds():
    s, events = SxBet({}, "k", None), {}
    m = market(1, "Tie")
    s.add(events, m, s.plan(m), {"outcomeOne": {"percentageOdds": str(25 * 10**18), "size": "50000000"},
                                 "outcomeTwo": {"percentageOdds": str(80 * 10**18), "size": "1000000"}}, NOW)
    (x,) = events["L1"].quotes
    assert (x.outcome, x.odds, x.max_stake, x.currency) == ("D", 4, 50, "USDC")


def test_key_is_hidden():
    assert "secret" not in TheOddsApi({"sports": []}, "secret", None).hide("bad url ?apiKey=secret")
