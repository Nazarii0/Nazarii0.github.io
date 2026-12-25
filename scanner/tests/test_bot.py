import asyncio
import json

from aiohttp.test_utils import TestClient, TestServer

from arb.bot import Bot, clean
from arb.engine import Engine
from arb.models import FULL, RESULT, Event, Quote
from arb.server import Api

NOW, A, B = 1_797_940_000, "a" * 24, "b" * 24


def bot(tmp_path):
    b = Bot({"site": "https://site.test/#arb"}, "SECRET", None, tmp_path / "t.json")
    b.name = "my_bot"
    return b


def engine():
    e = Engine({"min_profit": .5})
    for book, h, a in (("X", 2.1, 1.7), ("Y", 1.7, 2.1)):
        e.update(book, "all", [Event(book, "1", "tennis", "", "Ann Lee", "Eva <Kim>", NOW + 9000, quotes=[
            Quote(book, RESULT, FULL, "H", h, NOW, url="https://x.test/1"), Quote(book, RESULT, FULL, "A", a, NOW)])])
    e.recompute(NOW)
    return e


def test_link_filters_and_stop(tmp_path):
    b = bot(tmp_path)
    assert b.web({"id": A}) == {"bot": "my_bot", "linked": False}
    assert "Готово" in b.command("7", f"/start {A}", NOW) and b.web({"id": A})["linked"]
    b.command("7", f"/start {B}", NOW)                                    # другий пристрій того самого Telegram
    assert b.web({"id": A, "set": {"min": 3, "sports": ["tennis", "x"], "off": ["Z"]}})["set"]["min"] == 3
    assert b.web({"id": B})["set"]["sports"] == ["tennis"] and "від 3%" in b.command("7", "hi", NOW)
    assert "вже використали" in b.command("8", f"/start {A}", NOW) and list(b.users) == ["7"]
    assert bot(tmp_path).web({"id": A})["linked"]                         # після перезапуску памʼятає
    assert not b.web({"id": A, "stop": True})["linked"] and not b.users and not b.codes
    assert "SECRET" not in (tmp_path / "t.json").read_text()
    assert "відкрий сайт" in b.command("7", "/start", NOW) and "відкрий сайт" in b.command("7", "/start short", NOW)


def test_everyone_gets_own_filters(tmp_path):
    b, arbs = bot(tmp_path), engine().sorted()
    for i, s in enumerate(({"min": 1}, {"min": 6}, {"off": ["Y"]}, {"sports": ["football"]}, {"sports": ["tennis"]})):
        code = str(i) * 24
        b.command(str(i), f"/start {code}", NOW - 60)
        b.web({"id": code, "set": s})
    assert b.pick(arbs, NOW + 5) == []                                    # вилка ще надто свіжа
    assert [c for c, _ in b.pick(arbs, NOW + 11)] == ["0", "4"]
    assert b.pick(arbs, NOW + 12) == [] and len(b.pick(arbs, NOW + 4000)) == 2
    arbs[0].suspicious = True
    assert b.pick(arbs, NOW + 9000) == []


def test_message_and_blocked_user(tmp_path):
    b, e, sent = bot(tmp_path), engine(), []

    async def call(method, **body):
        sent.append(body)
        return {"ok": False, "error_code": 403}
    b.call = call
    b.command("7", f"/start {A}", NOW)

    async def go():
        b.queue.put_nowait(("7", e.sorted()[0]))
        try:
            await asyncio.wait_for(b.deliver(e), .2)
        except TimeoutError:
            pass
    asyncio.run(go())
    (m,) = sent
    assert "5.00%" in m["text"] and "+50 ₴ з 1000 ₴" in m["text"] and "Eva &lt;Kim&gt;" in m["text"] and "постав <b>500 ₴</b>" in m["text"]
    assert [r[0]["url"] for r in m["reply_markup"]["inline_keyboard"]] == ["https://x.test/1", "https://site.test/#arb"]
    assert not b.users


def test_limits_and_rates():
    from arb.bot import limit
    from arb.rates import parse
    assert parse([{"cc": "USD", "rate": 42.5}, {"cc": "XAU", "rate": 9}]) == {"USD": 42.5, "USDC": 42.5} and parse([]) == {}
    q = Quote("Polymarket", RESULT, FULL, "H", 2, NOW, max_stake=40.4, currency="USDC")
    assert "40 USDC" in limit(q) and "купоні" in limit(Quote("VBET", RESULT, FULL, "H", 2, NOW))


def test_clean_rejects_garbage():
    assert clean({"min": float("nan"), "bank": "9", "sports": 5, "off": [1, "A" * 99], "live": 1}) == {
        "min": 1, "bank": 1000, "sports": [], "off": ["A" * 40], "live": False, "hours": 0, "fit": False, "repeat": 60}


def test_http(tmp_path):
    async def go():
        b = bot(tmp_path)
        async with TestClient(TestServer(Api(Engine({}), ["https://site.test"], bot=b).app())) as c:
            assert (await c.post("/api/telegram", data="{}")).status == 404
            h = {"Origin": "https://site.test"}
            assert (await c.post("/api/telegram", data="[", headers=h)).status == 400
            r = await c.post("/api/telegram", data=json.dumps({"id": A}), headers=h)
            assert await r.json() == {"bot": "my_bot", "linked": False} and r.headers["Access-Control-Allow-Origin"] == "https://site.test"
            assert (await (await c.get("/api/arbs")).json())["bot"] == "my_bot"
    asyncio.run(go())


def test_since_shows_how_long_odds_stay():
    e = Engine({})
    def put(odds, ts):
        q = Quote("X", RESULT, FULL, "H", odds, ts)
        e.update("X", "all", [Event("X", "1", "tennis", "", "A", "B", 1, quotes=[q])])
        return q.since
    assert [put(2, 10), put(2, 40), put(2.1, 70), put(2.1, 90)] == [10, 10, 70, 70]


def test_time_limit_and_pause_filters(tmp_path):
    b, e = bot(tmp_path), engine()
    (a,) = e.sorted()
    a.legs[0].quote.max_stake, a.legs[0].quote.currency = 10, "USDC"
    for i, s in enumerate(({"hours": 1}, {"hours": 6}, {"fit": True}, {"fit": True, "bank": 500}, {"repeat": 15}, {"hours": 5, "repeat": 7})):
        code = str(i) * 24
        b.command(str(i), f"/start {code}", NOW - 60)
        b.web({"id": code, "set": s})
    who = lambda t: [c for c, _ in b.pick([a], t, {"USDC": 40})]
    assert who(NOW + 11) == ["1", "3", "4", "5"]          # до матчу 2,5 год; у ліміт влазить близько 800 ₴
    assert who(NOW + 1000) == ["4"] and who(NOW + 3700) == ["1", "3", "4", "5"]


def test_old_subscribers_get_new_filters(tmp_path):
    (tmp_path / "t.json").write_text(json.dumps({"7": {"codes": [A], "set": {"min": 2, "bank": 5, "sports": [], "off": [], "live": False}, "since": 1}}))
    s = bot(tmp_path).web({"id": A})["set"]
    assert s["min"] == 2 and s["repeat"] == 60 and s["hours"] == 0


def test_statistics_of_sent_arbs(tmp_path):
    b, e = bot(tmp_path), engine()
    (a,) = e.sorted()
    b.command("7", f"/start {A}", NOW - 60)
    assert "ще немає" in b.command("7", "/stats", NOW)
    b.web({"id": A, "set": {"bank": 1000}})
    b.note("7", a, NOW, {})
    b.note("7", a, NOW + 20, {})                            # повтор про ту саму живу вилку
    assert "+50 ₴" in b.command("7", "/stats", NOW + 30) and "ще діє" in b.command("7", "/stats", NOW + 30)
    b.track({}, NOW + 100), b.track({a.id: a}, NOW + 130), b.track({}, NOW + 240), b.track({}, NOW + 299)
    assert b.open
    b.track({}, NOW + 301)
    text = b.command("7", "/stats", NOW + 400)
    assert not b.open and "вилок: 1" in text and "Зазвичай 4 хв" in text and "1 з 1" in text
    a.legs[0].quote.max_stake, a.legs[0].quote.currency = 10, "USDC"     # ліміт менший за банк
    b.note("7", a, NOW + 500, {"USDC": 21})
    assert bot(tmp_path).users["7"]["log"][1]["win"] == 21
    assert "час невідомий" in bot(tmp_path).command("7", "/stats", NOW + 600)    # сервер перезапустили
    assert "ще немає" in b.command("7", "/stats", NOW + 40 * 86400)
    b.command("7", "/stop", NOW)
    assert "log" not in (tmp_path / "t.json").read_text()
