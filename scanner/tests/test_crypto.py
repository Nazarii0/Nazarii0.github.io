"""Duel та інші на Betby, Polymarket, Kalshi. Відповіді скорочено зі справжніх, знятих 24.12.2026."""
import asyncio
import json
import time

import pytest

from arb.calc import build, find_arbs
from arb.models import FULL, HCAP, REG, RESULT, TOTAL, Event, Quote
from arb.sources.betby import Duel, Roobet
from arb.sources.kalshi import Kalshi
from arb.sources.polymarket import Polymarket, best_level, share_fee
from arb.teams import full_name


def rows(e):
    return {(q.market, q.scope, q.outcome, q.line, q.odds) for q in e.quotes}


def betby(sport, markets, **desc):
    return {"sports": {sport: {"slug": "soccer"}}, "categories": {"c": {"slug": "israel"}},
            "tournaments": {"t": {"slug": "israel-cup", "name": "Israel Cup"}},
            "events": {"27": {"desc": {"scheduled": int(time.time()) + 3600, "type": "match", "slug": "a-b", "sport": sport, "category": "c",
                                       "tournament": "t", "competitors": [{"name": "Hapoel Jerusalem FC"}, {"name": "Hapoel Haifa FC"}], **desc},
                              "state": {"status": 0}, "markets": markets}}}


def test_betby_football():
    p = betby("1", {"1": {"": {"1": {"k": "2.96"}, "2": {"k": "3.2"}, "3": {"k": "2.18", "b": 1}}},
                    "10": {"": {"9": {"k": "1.57"}, "10": {"k": "1.27"}, "11": {"k": "1.32"}}}, "11": {"": {"4": {"k": "2.1"}, "5": {"k": "1.6"}}},
                    "16": {"hcp=-0.25": {"1714": {"k": "2.42"}, "1715": {"k": "1.44"}}}, "18": {"total=2.75": {"12": {"k": "2.04"}, "13": {"k": "1.66"}}},
                    "219": {"": {"4": {"k": "9"}}}, "60": {"": {"1": {"k": "5"}}}})
    (e,) = Duel({}, "", None).parse([p], 5.0)
    assert rows(e) == {(RESULT, REG, "H", None, 2.96), (RESULT, REG, "D", None, 3.2), (RESULT, REG, "HD", None, 1.57), (RESULT, REG, "HA", None, 1.27),
                       (RESULT, REG, "DA", None, 1.32), (HCAP, REG, "home", 0.0, 2.1), (HCAP, REG, "away", 0.0, 1.6), (HCAP, REG, "home", -.25, 2.42),
                       (HCAP, REG, "away", -.25, 1.44), (TOTAL, REG, "over", 2.75, 2.04), (TOTAL, REG, "under", 2.75, 1.66)}
    assert e.quotes[0].ts == 5 and e.quotes[0].url == "https://duel.com/sports?bt-path=/soccer/israel/israel-cup/a-b-27"
    (e,) = Roobet({}, "", None).parse([p], 5.0)
    assert e.quotes[0].url == "https://roobet.com/sports/soccer/israel/israel-cup/a-b-27"


def test_betby_scopes_and_skips():
    ice = {"1": {"": {"1": {"k": "1.79"}}}, "406": {"": {"4": {"k": "1.47"}}}, "18": {"total=4.5": {"12": {"k": "1.76"}}}, "412": {"total=5.5": {"12": {"k": "2"}}}}
    (e,) = Duel({}, "", None).parse([betby("4", ice)], 1)
    assert rows(e) == {(RESULT, REG, "H", None, 1.79), (RESULT, FULL, "H", None, 1.47), (TOTAL, REG, "over", 4.5, 1.76), (TOTAL, FULL, "over", 5.5, 2)}
    d = Duel({}, "", None)
    assert d.parse([betby("300", {})], 1) == d.parse([betby("1", {}, type="tournament")], 1) == d.parse([betby("1", {}, scheduled=5)], 1) == []


def test_betby_loads_once_and_finds_new_address():
    s = Duel({}, "", None)
    s.jobs()
    seen = []

    async def get(url):
        seen.append(url)
        if "old" in url:
            raise OSError
        return {"version": 7000, "top_events_versions": [1], "rest_events_versions": [1, 2]} if url.endswith("/0") else betby("1", {})
    s.get = get
    assert len(asyncio.run(s.collect())) == 1 and len(seen) == 3
    asyncio.run(s.collect())
    assert len(seen) == 4


def market(kind, outcomes, line=None, title="", desc="90 minutes", n=1, **kw):
    return {"sportsMarketType": kind, "outcomes": json.dumps(outcomes), "line": line, "groupItemTitle": title, "description": desc, "acceptingOrders": True,
            "clobTokenIds": json.dumps([f"{n}a", f"{n}b"]), "feesEnabled": True, "feeSchedule": {"rate": .05}, **kw}


def poly(title, markets, *tags):
    return {"title": title, "slug": "x-more-markets", "startTime": "2036-12-26T15:00:00Z", "tags": [{"slug": t} for t in ("games", *tags)], "markets": markets}


def sides(found):
    return {t: (m, s, k, ln) for m, s, k, ln, _, _, t in found[1]}


def test_polymarket_football():
    f = Polymarket({}, "", None).parse(poly("Ipswich Town FC vs. Brentford FC - More Markets", [
        market("moneyline", ["Yes", "No"], title="Ipswich Town FC"), market("moneyline", ["Yes", "No"], title="Draw (Ipswich Town FC vs. Brentford FC)", n=2),
        market("moneyline", ["Yes", "No"], title="Brentford FC", n=3), market("spreads", ["Brentford FC", "Ipswich Town FC"], -1.5, n=4),
        market("totals", ["Over", "Under"], 2.5, n=5), market("totals", ["Over", "Under"], 1.5, n=6, desc="first half"),
        market("first_half_totals", ["Over", "Under"], 1.5, n=7), market("totals", ["Over", "Under"], 3.5, n=8, acceptingOrders=False)]), "football")
    assert f[0].id == "x" and (f[0].home, f[0].away) == ("Ipswich Town FC", "Brentford FC")
    assert sides(f) == {"1a": (RESULT, REG, "H", None), "1b": (RESULT, REG, "DA", None), "2a": (RESULT, REG, "D", None), "2b": (RESULT, REG, "HA", None),
                        "3a": (RESULT, REG, "A", None), "3b": (RESULT, REG, "HD", None), "4a": (HCAP, REG, "away", 1.5), "4b": (HCAP, REG, "home", 1.5),
                        "5a": (TOTAL, REG, "over", 2.5), "5b": (TOTAL, REG, "under", 2.5)}


def test_polymarket_nicknames_and_overtime():
    p = Polymarket({}, "", None)
    f = p.parse(poly("Spurs vs. Hornets", [market("moneyline", ["Spurs", "Hornets"], desc="including any overtime"),
                                           market("spreads", ["Spurs", "Hornets"], -3.5, desc="overtime", n=2)], "nba"), "basketball")
    assert (f[0].home, f[0].away) == ("San Antonio Spurs", "Charlotte Hornets")
    assert sides(f) == {"1a": (RESULT, FULL, "H", None), "1b": (RESULT, FULL, "A", None), "2a": (HCAP, FULL, "home", -3.5), "2b": (HCAP, FULL, "away", -3.5)}
    assert p.parse(poly("A vs. B", [market("moneyline", ["A", "B"], desc="regulation")]), "hockey") is None
    assert p.parse(poly("Dota 2: A vs B (BO2)", [market("moneyline", ["A", "B"])], "dota-2"), "esports") is None


def test_polymarket_price_includes_fee_and_depth():
    assert best_level([(.5, 10), (.6, 100)], 20) == (.6, 65) and best_level([(.5, 10)], 20) is None
    e = Event("polymarket", "x", "tennis", "", "A", "B", 1)
    out = Polymarket({}, "", None).price(e, [(RESULT, FULL, "H", None, .05, .5, "t")], {"t": ([{"price": "0.99", "size": "9"}, {"price": "0.5", "size": "100"}], 7)})
    (q,) = out.quotes
    assert q.odds == 2 and q.max_stake == 50 and q.net == pytest.approx(1 / (.5 + .05 * .25), abs=1e-3) and q.void == .5
    out = Polymarket({}, "", None).price(e, [(RESULT, FULL, "H", None, .05, "ринкова ціна", "t")], {"t": ([{"price": "0.4", "size": "100"}], 7)})
    assert out.quotes[0].void == .4
    assert all(share_fee(p / 100, .07) < .1 for p in range(1, 100))


def kalshi(ticker, *markets, title="X at Y"):
    return {"event_ticker": ticker, "series_ticker": ticker.partition("-")[0], "title": title, "markets": [
        {"ticker": f"{ticker}-{i}", "yes_sub_title": s, "floor_strike": f, "rules_primary": "after 90 minutes"} for i, (s, f) in enumerate(markets)]}


def test_kalshi_football_and_nba():
    k, games = Kalshi({}, "", None), {}
    k.add(games, kalshi("KXEPLGAME-1", ("Brentford", None), ("Tie", None), ("Ipswich", None), title="Ipswich vs Brentford"), "football", "KXEPL", "GAME", 9)
    k.add(games, kalshi("KXEPLTOTAL-1", ("Over 2.5 goals", 2.5)), "football", "KXEPL", "TOTAL", 9)
    k.add(games, kalshi("KXEPLSPREAD-1", ("Brentford wins by over 1.5 goals", 1.5)), "football", "KXEPL", "SPREAD", 9)
    e, plan = games["KXEPL-1"]
    assert (e.home, e.away) == ("Ipswich", "Brentford")
    assert [[x[:4] for x in v] for v in plan.values()] == [
        [(RESULT, REG, "A", None), (RESULT, REG, "HD", None)], [(RESULT, REG, "D", None), (RESULT, REG, "HA", None)],
        [(RESULT, REG, "H", None), (RESULT, REG, "DA", None)], [(TOTAL, REG, "over", 2.5), (TOTAL, REG, "under", 2.5)],
        [(HCAP, REG, "away", 1.5), (HCAP, REG, "home", 1.5)]]
    k.add(games, kalshi("KXNBAGAME-2", ("Los Angeles L", None), ("Boston", None), title="Los Angeles L at Boston"), "basketball", "KXNBA", "GAME", 9)
    e, plan = games["KXNBA-2"]
    assert (e.home, e.away) == ("Los Angeles Lakers", "Boston Celtics")
    t = next(iter(plan))
    out = k.price(e, plan, {t: ({"status": "active", "yes_ask_dollars": "0.40", "no_ask_dollars": "0.62", "yes_ask_size_fp": "100.00", "yes_bid_size_fp": "10"}, 5)})
    assert [(q.outcome, q.odds, q.max_stake) for q in out.quotes] == [("H", 2.5, 40)]


def test_ambiguous_city_is_skipped():
    assert full_name("nhl", "New York") == "" and full_name("nfl", "New York J") == "New York Jets" and full_name("", "Any") == "Any"


def test_note_about_cancelled_match():
    q = [Quote("VBET", RESULT, FULL, "H", 2.2, 1), Quote("Kalshi", RESULT, FULL, "A", 2.2, 1, commission=.07)]
    m = type("M", (), dict(id="1", sport="tennis", league="", home="A", away="B", start=1))
    (i,) = find_arbs("tennis", q, 0)
    assert any("Kalshi розрахує" in n for n in build(m, False, i, 12).notes)


def test_one_broken_sport_does_not_hide_the_rest():
    p = Polymarket({}, "", None)
    p.jobs()
    p.pause = 0

    async def get(path, tag_id, **kw):
        if tag_id == 28:
            raise TimeoutError
        return [poly("A vs. B", [market("moneyline", ["A", "B"])])] if tag_id == 864 else []
    p.get = get
    assert asyncio.run(p.load_catalog()) == [] and len(p.catalog) == 1 and p.ready.is_set() and p.note == "basketball: TimeoutError"

    async def broken(path, **kw):
        raise TimeoutError
    p.get = broken
    with pytest.raises(TimeoutError):
        asyncio.run(p.load_catalog())
    assert len(p.catalog) == 1                       # матчі, знайдені минулого разу, лишились


def test_polymarket_pages_and_retries():
    p = Polymarket({}, "", None)
    p.jobs()
    p.pause, calls = 0, []

    async def get(path, tag_id, offset, limit, **kw):
        if tag_id != 864:
            return []
        calls.append(offset)
        if len(calls) % 2:                           # кожен другий запит зривається
            raise TimeoutError
        rows = [poly("A vs. B", [market("moneyline", ["A", "B"])]) | {"slug": f"g{i}"} for i in range(60)]
        rows[7]["startTime"] = "казна-що"            # один зламаний матч не заважає решті
        return rows[offset:offset + limit]
    p.get = get
    asyncio.run(p.load_catalog())
    assert len(p.catalog) == 59 and not p.note


def test_protection_page_is_explained_in_words():
    from arb.sources.base import ApiError
    assert str(ApiError(403, " <!DOCTYPE html>...")) == "HTTP 403: сайт не пускає сервер"


def shuffle(**kw):
    sel = lambda pid, n, **k: {"providerId": f"sr:match:1/{pid}", "oddsNumerator": str(n), "oddsDenominator": "100", "status": "TRADING", "boost": None, **k}
    odds = lambda *s, status="OPEN": {"odds": [{"status": status, "inPlay": False, "selections": list(s)}]}
    return {"id": "u", "slug": "1-a-vs-b", "startTime": "2030-12-25T15:00:00.000Z", "status": "PREMATCH", "isOutrightLike": False,
            "competitors": [{"displayName": "Leeds", "isHome": False}, {"displayName": "Aston Villa", "isHome": True}],
            "competition": {"slug": "17-premier-league", "name": "Premier League", "category": {"slug": "1-england"}},
            "defaultMarketsInfo": {"threewayDefaultMarkets": [
                odds(sel("1/1", 175), sel("1/2", 260), sel("1/3", 135, status="SUSPENDED")), odds(sel("16/1714?hcp=-0.5", 91), sel("16/1715?hcp=-0.5", 77)),
                odds(sel("18/12?total=2.5", 90)), odds(sel("18/13?total=2.5", 74), status="CLOSED"), odds(sel("1601/1?xup=2", 195)), odds(sel("2/4", 138))]}, **kw}


def test_shuffle():
    from arb.sources.shuffle import Shuffle
    s = Shuffle({}, "", None)
    e = s.parse(shuffle(), "SOCCER", 5.0)
    assert (e.home, e.away) == ("Aston Villa", "Leeds") and e.quotes[0].url == "https://shuffle.com/sports/soccer/1-england/17-premier-league/1-a-vs-b"
    assert rows(e) == {(RESULT, REG, "H", None, 2.75), (RESULT, REG, "D", None, 3.6), (HCAP, REG, "home", -.5, 1.91), (HCAP, REG, "away", -.5, 1.77),
                       (TOTAL, REG, "over", 2.5, 1.9)}
    assert s.parse(shuffle(status="LIVE"), "SOCCER", 5) is None
    assert s.parse(shuffle(competition={"slug": "x", "category": {"slug": "2158-simulated-reality-women"}}), "SOCCER", 5) is None
    assert s.meaning("od:match:3/1/2?variant=way:two&way=two", "esports") == (RESULT, FULL, "A", None)
    assert s.meaning("od:match:3/2/2?handicap=1.5", "esports") is s.meaning("sr:match:3/202/4?setnr=1", "tennis") is None
    assert s.meaning("sr:match:3/412/12?total=4.5", "hockey") == (TOTAL, FULL, "over", 4.5)


def test_cancelled_match_note():
    from arb.sources.polymarket import CANCELED
    rule = lambda t: (m := CANCELED.search(t.lower())) and m[1]
    base = "If the game is postponed, this market will remain open until the game has been completed. If the game is canceled entirely, with no make-up game, this market will resolve "
    assert [rule(base + x) for x in ('50-50.', '50–50.', '"No".', 'to "Yes".')] == ["50-50", "50–50", "no", "yes"] and rule("Nothing here.") is None
    assert rule("If the match is canceled, delayed, or is abandoned and not resumed within 48 hours, this market will resolve to the last fair market price.") == "the last fair market price"
    m = Event("x", "1", "hockey", "", "A", "B", 9)
    def note(price, void):
        legs = [Quote("Polymarket", RESULT, FULL, "H", 1 / price, 1, void=void), Quote("VBET", RESULT, FULL, "A", 1 / (.95 - price), 1)]
        return next(n for n in build(m, False, find_arbs("hockey", legs, 0)[0], 12).notes if "скасу" in n)
    # 41 цент за частку, повертають 50: плюс 9 центів з 95. За 62 центи: мінус 12.
    assert "плюс приблизно 9%" in note(.41, .5) and "мінус приблизно 13%" in note(.62, .5)
    assert "приблизно в нуль" in note(.41, .41)
    assert "мінус приблизно 43%" in note(.41, 0) and "за своїми правилами" in note(.41, None)
