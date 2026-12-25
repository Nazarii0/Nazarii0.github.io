import asyncio
import json
import time
from dataclasses import replace

from aiohttp.test_utils import TestClient, TestServer

from arb.engine import Engine
from arb.models import FULL, HCAP, REG, RESULT, Event, Quote
from arb.server import Api

NOW = 1_800_000_000


def ev(src, book, h, a, oh, oa, start=NOW + 3600, ts=NOW, live=False):
    return Event(src, "1", "tennis", "ATP", h, a, start, live, [
        Quote(book, RESULT, FULL, "H", oh, ts), Quote(book, RESULT, FULL, "A", oa, ts)])


def make(tmp_path=None, **kw):
    e = Engine({"min_profit": .5}, tmp_path / "h.csv" if tmp_path else None)
    e.update("s1", "p", [ev("s1", "A", "Novak Djokovic", "Jannik Sinner", 2.1, 1.7, **kw)])
    e.update("s2", "p", [ev("s2", "B", "J. Sinner", "N. Djokovic", 2.1, 1.7, **kw)])
    return e


def test_finds_arb_across_sources_with_swapped_teams():
    (a,) = make().recompute(NOW)
    assert a.profit == 5 and [(x.quote.book, x.label) for x in a.legs] == [
        ("A", "Перемога Novak Djokovic"), ("B", "Перемога Jannik Sinner")]


def test_stale_odds_disappear_and_are_logged(tmp_path):
    e = make(tmp_path)
    assert e.recompute(NOW + 170)
    assert not e.recompute(NOW + 190)
    assert len((tmp_path / "h.csv").read_text().splitlines()) == 2


def test_live_needs_fresher_odds():
    e = make(start=NOW - 60)
    assert e.recompute(NOW + 10)[0].live
    assert not e.recompute(NOW + 20)


def test_match_that_started_uses_live_limit():
    e = make(start=NOW + 100)
    assert e.recompute(NOW + 90) and not e.recompute(NOW + 110)


def test_live_football_handicap_is_ignored():
    e = Engine({})
    for s, b, o in (("s1", "A", 2.2), ("s2", "B", 2.2)):
        e.update(s, "p", [Event(s, "1", "football", "", "Arsenal", "Chelsea", NOW + 60, False, [
            Quote(b, HCAP, REG, "home", 2.2 if b == "A" else 1.6, NOW, -1.0),
            Quote(b, HCAP, REG, "away", 2.2 if b == "B" else 1.6, NOW, -1.0)])])
    assert e.recompute(NOW)
    for evs in e.parts.values():
        evs[0].live = True
    assert not e.recompute(NOW)


def test_first_seen_is_kept():
    e = make()
    e.recompute(NOW)
    assert e.recompute(NOW + 50)[0].first_seen == NOW


def test_speed():
    e = Engine({})
    words = [f"{a}{b}{c}" for a in ("bra", "kel", "mon", "tur", "vis") for b in "aeiou" for c in ("dan", "lup", "mar", "sok")]
    for s in range(6):
        e.update(f"s{s}", "p", [Event(f"s{s}", str(i), "football", "", f"{words[i % 100]} {words[i * 7 % 100]}",
                 f"{words[(i * 3 + 1) % 100]} {words[(i + i // 100) % 100]}", NOW + 3600 * (1 + i % 20), False,
                 [Quote(f"b{s}", RESULT, REG, o, v, NOW) for o, v in (("H", 2.6), ("D", 3.3), ("A", 2.7))])
                 for i in range(1000)])
    e.recompute(NOW)
    t = time.perf_counter()
    e.recompute(NOW)
    assert time.perf_counter() - t < 1.5


def test_api_and_stream():
    async def go():
        e = make()
        e.recompute(NOW)
        async with TestClient(TestServer(Api(e, ["https://nazarii0.github.io"]).app())) as c:
            r = await c.get("/api/arbs", headers={"Origin": "https://nazarii0.github.io"})
            assert r.headers["Access-Control-Allow-Origin"] == "https://nazarii0.github.io"
            assert (await r.json())["arbs"][0]["profit"] == 5
            r = await c.get("/api/arbs", headers={"Origin": "https://evil.example"})
            assert "Access-Control-Allow-Origin" not in r.headers
            s = await c.get("/api/stream")
            assert json.loads((await s.content.readline())[6:])["arbs"]
            await s.content.readline()
            e.recompute(NOW + 500)
            async with e.changed:
                e.changed.notify_all()
            assert json.loads((await asyncio.wait_for(s.content.readline(), 2))[6:])["arbs"] == []
            s.close()
    asyncio.run(go())


def test_search_runs_only_for_changed_matches(monkeypatch):
    from arb import calc
    e, runs, find = make(), [], calc.find_arbs
    monkeypatch.setattr(calc, "find_arbs", lambda *a, **k: runs.append(1) or find(*a, **k))
    (a,) = e.recompute(NOW)
    assert e.recompute(NOW + 5) == [a] and len(runs) == 1                # нових даних не було
    for (src, part), evs in list(e.parts.items()):                       # ті самі ціни, перевірені пізніше
        e.update(src, part, [replace(x, quotes=[replace(y, ts=NOW + 100, max_stake=7) for y in x.quotes]) for x in evs])
    (a,) = e.recompute(NOW + 101)
    assert len(runs) == 1 and {(x.quote.ts, x.quote.max_stake) for x in a.legs} == {(NOW + 100, 7)} and a.first_seen == NOW
    assert e.recompute(NOW + 270) and not e.recompute(NOW + 290)         # вік рахуємо від нової перевірки
    e = make()
    e.recompute(NOW)
    n = len(runs)
    (src, part), evs = list(e.parts.items())[0]
    e.update(src, part, [replace(x, quotes=[replace(y, odds=1.5) for y in x.quotes]) for x in evs])
    assert not e.recompute(NOW + 1) and len(runs) == n + 1               # ціна змінилась


def test_cache_gives_the_same_as_counting_from_scratch():
    """Випадкове життя лінії: зміни цін, мовчання джерела, початок матчу, дублікати, фора ±0.5, поміняні місцями команди."""
    import random
    from arb.models import HCAP, REG, TOTAL
    r = random.Random(3)
    fast, slow = Engine({"min_profit": 1, "max_age_prematch": 60, "max_age_live": 9}), Engine({"min_profit": 1, "max_age_prematch": 60, "max_age_live": 9})
    teams = [("Alpha One", "Bravo Two"), ("Charlie Red", "Delta Blue"), ("Echo North", "Foxtrot South")]
    odds, some, none = {}, 0, 0
    for step in range(400):
        now = NOW + step * 3
        for b in range(4):
            if r.random() > (.05 if step // 40 % 4 == b else .4):
                continue
            evs = []
            for i, (h, a) in enumerate(teams):
                x = Event(f"s{b}", str(i), "football", "L", *((a, h) if b == 1 else (h, a)), NOW + 300 + i * 400)
                for m, o, line in ((RESULT, "H", None), (RESULT, "D", None), (RESULT, "A", None), (HCAP, "home", -.5), (HCAP, "away", -.5),
                                   (TOTAL, "over", 2.5), (TOTAL, "under", 2.5)):
                    if (b, i, m, o) not in odds or r.random() < .05:
                        odds[b, i, m, o] = round((2.9 if m == RESULT else 1.92) * r.uniform(.93, 1.05), 2)
                    for _ in range(1 + (r.random() < .03)):
                        x.quotes.append(Quote(f"B{b}", m, REG, o, round(odds[b, i, m, o] + _ * .1, 2), now - r.uniform(-7, 5), line, r.choice([None, 9]), "USDC"))
                evs.append(x)
            fast.update(f"s{b}", "p", evs)
            slow.update(f"s{b}", "p", evs)
        slow.cache = {}
        assert fast.recompute(now) == slow.recompute(now) and fast.near == slow.near and fast.stats == slow.stats
        some += bool(fast.arbs)
        none += bool(fast.near)
    assert some > 50 and none > 20
