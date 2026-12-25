import asyncio
import json
import time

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
