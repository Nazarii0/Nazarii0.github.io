"""Telegram-бот: кожен відвідувач сайту підключає свій Telegram і сам обирає, про які вилки писати.

Сторінка вигадує довгий випадковий код і відкриває t.me/<бот>?start=<код>. Бот бачить код і запамʼятовує чат.
Далі сторінка за цим самим кодом змінює фільтри. Код знає лише браузер цієї людини.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from datetime import datetime
from statistics import median
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

import aiohttp

from .calc import stakes
from .engine import Engine
from .models import SPORTS, Arb, Quote

log = logging.getLogger("arb.bot")
KYIV = ZoneInfo("Europe/Kyiv")
CODE = re.compile(r"[A-Za-z0-9_-]{20,64}")
DEFAULT = {"min": 1.0, "bank": 1000.0, "sports": [], "off": [], "live": False, "hours": 0, "fit": False, "repeat": 60}
HOURS, REPEAT = (0, 1, 6, 24), (15, 60, 360, 1440)    # до матчу, годин (0 = будь-коли); пауза між повторами, хвилин
KEEP, MONTH = 500, 30 * 86400        # скільки вилок памʼятаємо для статистики
HELP = "Щоб отримувати вилки, відкрий сайт, розділ «Вилки», і натисни «Підключити Telegram»."


def clean(raw: dict) -> dict:
    """Лише відомі поля й розумні межі: надіслати сюди можна що завгодно."""
    def number(key: str, low: float, high: float) -> float:
        v = raw.get(key)
        ok = isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high
        return round(float(v), 2) if ok else DEFAULT[key]
    texts = lambda key: [x[:40] for x in raw.get(key) or [] if isinstance(x, str)][:60] if isinstance(raw.get(key), list) else []
    return {"min": number("min", 0, 100), "bank": number("bank", 1, 1e8), "live": raw.get("live") is True,
            "fit": raw.get("fit") is True, "hours": raw["hours"] if raw.get("hours") in HOURS else 0,
            "repeat": raw["repeat"] if raw.get("repeat") in REPEAT else 60,
            "sports": [s for s in texts("sports") if s in SPORTS], "off": texts("off")}


def capacity(a: Arb, rates: dict[str, float]) -> float:
    """Найбільший банк у гривнях, який уміщається у відомі ліміти. 0 = ліміти невідомі."""
    inv = sum(1 / x.quote.net for x in a.legs)
    return min((q.max_stake * rates[q.currency] * q.net * inv for q in (x.quote for x in a.legs)
                if q.max_stake and q.currency in rates), default=0)


def limit(q: Quote) -> str:
    return f"\nмакс. ставка {q.max_stake:.0f} {q.currency}" if q.max_stake else "\nмакс. ставку дивись у купоні"


def message(a: Arb, bank: float, site: str) -> dict:
    bets, win = stakes([x.quote.net for x in a.legs], bank)
    when = "LIVE" if a.live else datetime.fromtimestamp(a.start, KYIV).strftime("%d.%m о %H:%M")
    head = f"<b>Вилка {a.profit:.2f}%</b> (+{win:.0f} ₴ з {bank:.0f} ₴)\n{escape(a.home)} – {escape(a.away)}\n{SPORTS.get(a.sport, a.sport)}, {when}"
    rows = [f"<b>{escape(x.quote.book)}</b>: {escape(x.label)}\nкоеф. {x.quote.odds:.2f}, постав <b>{b:.0f} ₴</b>" + limit(x.quote) for x, b in zip(a.legs, bets)]
    links = list({x.quote.book: x.quote.url for x in a.legs if x.quote.url.startswith("https://")}.items())
    keys = [[{"text": f"Відкрити {b}", "url": u}] for b, u in links] + ([[{"text": "Усі вилки на сайті", "url": site}]] if site else [])
    return {"text": "\n\n".join([head, *rows, *(escape(n) for n in a.notes), "Перед ставкою звір коефіцієнти в обох конторах."]),
            "parse_mode": "HTML", "disable_web_page_preview": True, "reply_markup": {"inline_keyboard": keys}}


def money(x: float) -> str:
    return f"{'+' if x >= 0 else '−'}{abs(x):,.0f} ₴".replace(",", " ")


def span(sec: float) -> str:
    return f"{sec:.0f} с" if sec < 90 else f"{sec / 60:.0f} хв" if sec < 5400 else f"{sec / 3600:.1f} год".replace(".", ",")


def stats(rows: list[dict], open_ids: set[str], now: float) -> str:
    """Що було б, якби людина зайшла в кожну вилку, про яку їй написали."""
    rows = [r for r in rows if now - r["t"] < MONTH]
    if not rows:
        return "Статистики ще немає: вона зʼявиться після першої вилки, про яку я напишу."
    won = lambda days: money(sum(r["win"] for r in rows if now - r["t"] < days * 86400))
    lived = [r["end"] - r["t"] for r in rows if r.get("end")]
    out = [f"<b>Якби ти зайшов у всі вилки</b>\nЗа добу: {won(1)}\nЗа 7 днів: {won(7)}\nЗа 30 днів: <b>{won(30)}</b>, вилок: {len(rows)}"]
    if lived:
        out.append(f"<b>Скільки було часу на вхід</b>\nЗазвичай {span(median(lived))}, найменше {span(min(lived))}, найбільше {span(max(lived))}\n"
                   f"Довше 2 хвилин прожили {sum(x >= 120 for x in lived)} з {len(lived)}")
    last = []
    for r in rows[:-11:-1]:
        life = span(r["end"] - r["t"]) if r.get("end") else "ще діє" if r["id"] in open_ids else "час невідомий"
        last.append(f"{datetime.fromtimestamp(r['t'], KYIV):%d.%m %H:%M} · {r['p']:.2f}% · {money(r['win'])} · <b>{life}</b>\n{escape(r['game'])}")
    out.append("<b>Останні вилки</b>\n" + "\n".join(last))
    out.append("Це найбільше, що могло вийти: рахую з твоїм банком і відомими лімітами, ніби гроші завжди вільні, а контори прийняли всю суму. "
               "Час приблизний, до пів хвилини.")
    return "\n\n".join(out)


class Bot:
    def __init__(self, cfg: dict, token: str, http: aiohttp.ClientSession, path: Path) -> None:
        self.lived = cfg.get("lived", 10)
        self.limit, self.site = cfg.get("max_users", 5000), cfg.get("site", "")
        self.api, self.http, self.path, self.name = f"https://api.telegram.org/bot{token}/", http, path, ""
        # чат -> {"codes": [...], "set": {...}, "since": коли підключився}
        self.users: dict[str, dict] = json.loads(path.read_text("utf-8")) if path.exists() else {}
        for u in self.users.values():            # фільтри, яких не було, коли людина підключилась
            u["set"] = {**DEFAULT, **u["set"]}
        self.codes = {c: chat for chat, u in self.users.items() for c in u["codes"]}
        self.sent: dict[tuple, float] = {}
        self.open: dict[str, list[dict]] = {}    # вилка -> записи статистики, які ще чекають її кінця
        self.gone: dict[str, float] = {}         # коли вилка зникла
        self.queue: asyncio.Queue = asyncio.Queue(2000)

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.users, ensure_ascii=False), "utf-8")
        tmp.replace(self.path)

    def drop(self, chat: str) -> bool:
        user = self.users.pop(chat, None)
        for c in user["codes"] if user else []:
            self.codes.pop(c, None)
        if user:
            self.save()
        return bool(user)

    def web(self, body: dict) -> dict:
        """Запит від сторінки: показати стан, зберегти фільтри або відключити."""
        code = body.get("id")
        chat = self.codes.get(code) if isinstance(code, str) else None
        if chat and body.get("stop"):
            self.drop(chat)
            chat = None
        if not chat:
            return {"bot": self.name, "linked": False}
        user = self.users[chat]
        if isinstance(body.get("set"), dict) and (new := clean(body["set"])) != user["set"]:
            user["set"] = new
            self.save()
        return {"bot": self.name, "linked": True, "set": user["set"]}

    def command(self, chat: str, text: str, now: float) -> str:
        """Відповідь на повідомлення боту."""
        cmd, _, arg = text.strip().partition(" ")
        if cmd == "/stop":
            return "Готово, більше не пишу. Твої дані видалено." if self.drop(chat) else "Сповіщення й так вимкнено."
        user = self.users.get(chat)
        if cmd == "/start" and CODE.fullmatch(arg):
            if self.codes.get(arg, chat) != chat:
                return "Це посилання вже використали. Натисни «Підключити Telegram» на сайті ще раз."
            if not user and len(self.users) >= self.limit:
                return "Зараз забагато підписників, спробуй пізніше."
            user = self.users.setdefault(chat, {"codes": [], "set": dict(DEFAULT), "since": int(now)})
            if arg not in user["codes"]:
                # Один Telegram може бути підключений з телефону й компʼютера.
                user["codes"].append(arg)
                for old in user["codes"][:-5]:
                    self.codes.pop(old, None)
                user["codes"] = user["codes"][-5:]
                self.codes[arg] = chat
                self.save()
            return "Готово! Щойно зʼявиться вилка за твоїми фільтрами, я напишу.\n\nФільтри міняй на сайті, у розділі «Вилки». Статистика: /stats. Вимкнути: /stop"
        if not user:
            return HELP
        if cmd == "/stats":
            return stats(user.get("log", []), set(self.open), now)
        s = user["set"]
        sports = ", ".join(SPORTS[x] for x in s["sports"]) or "усі види спорту"
        return f"Сповіщення увімкнено: вилки від {s['min']:g}%, {sports}{', разом з лайвом' if s['live'] else ''}.\n\nФільтри міняй на сайті, у розділі «Вилки». Статистика: /stats. Вимкнути: /stop"

    def pick(self, arbs: list[Arb], now: float, rates: dict[str, float] | None = None) -> list[tuple[str, Arb]]:
        """Кому що надіслати. Про один матч і ринок не частіше, ніж обрала людина, миттєві спалахи пропускаємо."""
        self.sent = {k: t for k, t in self.sent.items() if now - t < max(REPEAT) * 60}
        good = [a for a in arbs if not a.suspicious and now - a.first_seen >= self.lived]
        out = []
        for chat, u in self.users.items():
            s, n = u["set"], 0
            if now - u["since"] < 10:           # сторінка ще передає фільтри
                continue
            for a in good:
                key = chat, a.match_id, a.market
                if a.profit < s["min"] or a.live and not s["live"] or s["sports"] and a.sport not in s["sports"] \
                        or now - self.sent.get(key, 0) < s["repeat"] * 60 or any(x.quote.book in s["off"] for x in a.legs) \
                        or s["hours"] and not a.live and a.start - now > s["hours"] * 3600 \
                        or s["fit"] and 0 < capacity(a, rates or {}) < s["bank"]:
                    continue
                self.sent[key] = now
                out.append((chat, a))
                n += 1
                if n == 5:
                    break
        return out

    def note(self, chat: str, a: Arb, now: float, rates: dict[str, float]) -> None:
        """Запамʼятовує надіслану вилку. Повтор про ту саму, ще живу, вдруге не рахуємо."""
        user = self.users[chat]
        log_ = user.setdefault("log", [])
        if any(r["id"] == a.id and r in self.open.get(a.id, ()) for r in log_):
            return
        bank = user["set"]["bank"]
        if top := capacity(a, rates):
            bank = min(bank, top)
        row = {"id": a.id, "t": round(now), "p": a.profit, "win": round(stakes([x.quote.net for x in a.legs], bank)[1], 2), "game": f"{a.home} – {a.away}"}
        log_.append(row)
        user["log"] = [r for r in log_[-KEEP:] if now - r["t"] < MONTH]
        self.open.setdefault(a.id, []).append(row)
        self.save()

    def track(self, alive: dict[str, Arb], now: float) -> None:
        """Ставить час кінця вилкам, що зникли. Якщо вилка блимнула менш ніж на хвилину, вважаємо, що вона жила далі."""
        for i in list(self.open):
            if i in alive:
                self.gone.pop(i, None)
            elif now - self.gone.setdefault(i, now) >= 60:
                end = self.gone.pop(i)
                for r in self.open.pop(i):
                    r["end"] = max(round(end), r["t"] + 1)
                self.save()

    async def call(self, method: str, **body) -> dict:
        async with self.http.post(self.api + method, json=body, timeout=aiohttp.ClientTimeout(total=70)) as r:
            return await r.json(content_type=None)

    async def say(self, chat: str, **body) -> bool:
        for _ in range(3):
            res = await self.call("sendMessage", chat_id=chat, **body)
            code = res.get("error_code")
            if code == 429:
                await asyncio.sleep(min(60, res.get("parameters", {}).get("retry_after", 5)))
                continue
            if code == 403:                      # людина заблокувала бота
                self.drop(chat)
            elif code:
                log.warning("Telegram не прийняв повідомлення: %s", res.get("description"))
            return not code
        return False

    async def listen(self) -> None:
        offset = 0
        self.name = (await self.call("getMe"))["result"]["username"]
        log.info("бот @%s працює, підписників %d", self.name, len(self.users))
        await self.call("setMyCommands", commands=[{"command": "stats", "description": "Скільки можна було заробити"},
                                                   {"command": "stop", "description": "Вимкнути сповіщення"}])
        while True:
            res = await self.call("getUpdates", offset=offset, timeout=50, allowed_updates=["message"])
            for u in res["result"]:
                offset = u["update_id"] + 1
                m = u.get("message") or {}
                if m.get("chat", {}).get("type") == "private" and m.get("text"):
                    chat = str(m["chat"]["id"])
                    await self.say(chat, text=self.command(chat, m["text"], time.time()), parse_mode="HTML")

    async def watch(self, engine: Engine) -> None:
        while True:
            async with engine.changed:
                await engine.changed.wait()
            self.track(engine.arbs, time.time())
            for item in self.pick(engine.sorted(), time.time(), engine.rates):
                if not self.queue.full():
                    self.queue.put_nowait(item)

    async def deliver(self, engine: Engine) -> None:
        while True:
            chat, a = await self.queue.get()
            # Поки черга дійшла, вилка могла зникнути, а людина вимкнути бота.
            if (fresh := engine.arbs.get(a.id)) and chat in self.users:
                if await self.say(chat, **message(fresh, self.users[chat]["set"]["bank"], self.site)) and chat in self.users:
                    self.note(chat, fresh, time.time(), engine.rates)
                await asyncio.sleep(0.05)        # Telegram дозволяє до 30 повідомлень на секунду

    async def run(self, engine: Engine) -> None:
        async def forever(job) -> None:
            while True:
                try:
                    await job()
                except Exception as e:           # адресу з токеном у лог не пишемо
                    log.warning("Telegram недоступний: %s", type(e).__name__)
                    await asyncio.sleep(15)
        await asyncio.gather(*(forever(j) for j in (self.listen, lambda: self.watch(engine), lambda: self.deliver(engine))))
