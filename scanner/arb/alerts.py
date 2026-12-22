"""Повідомлення про нові вилки в Telegram. Працює, лише якщо в .env є токен бота і номер чату."""
from __future__ import annotations

import logging
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import aiohttp

from .calc import stakes
from .engine import Engine
from .models import Arb

log = logging.getLogger("arb.alerts")
KYIV = ZoneInfo("Europe/Kyiv")


def text(a: Arb, bank: float) -> str:
    bets, win = stakes([x.quote.net for x in a.legs], bank)
    rows = [f"{x.quote.book}: {x.label}\nкоеф. {x.quote.odds:.2f}, постав {b:.0f} ₴\n{x.quote.url}".strip()
            for x, b in zip(a.legs, bets)]
    when = "LIVE" if a.live else datetime.fromtimestamp(a.start, KYIV).strftime("%d.%m о %H:%M")
    return "\n\n".join([f"Вилка {a.profit:.2f}% (+{win:.0f} ₴ з {bank:.0f} ₴)\n{a.home} – {a.away}, {when}", *rows, *a.notes])


class Alerts:
    def __init__(self, cfg: dict, token: str, chat: str, http: aiohttp.ClientSession) -> None:
        self.min_profit, self.lived = cfg.get("min_profit", 1), cfg.get("lived", 10)
        self.bank, self.repeat = cfg.get("bank", 1000), cfg.get("repeat", 3600)
        self.url, self.chat, self.http = f"https://api.telegram.org/bot{token}/sendMessage", chat, http
        self.sent: dict[tuple, float] = {}

    def pick(self, arbs: list[Arb], now: float) -> list[Arb]:
        """Одна вилка на матч і ринок, не частіше ніж раз на годину. Миттєві спалахи пропускаємо."""
        self.sent = {k: t for k, t in self.sent.items() if now - t < self.repeat}
        out = []
        for a in arbs:
            key = a.match_id, a.market
            if a.suspicious or a.profit < self.min_profit or now - a.first_seen < self.lived or key in self.sent:
                continue
            self.sent[key] = now
            out.append(a)
        return out[:5]

    async def run(self, engine: Engine) -> None:
        while True:
            async with engine.changed:
                await engine.changed.wait()
            for a in self.pick(engine.sorted(), time.time()):
                try:
                    async with self.http.post(self.url, json={"chat_id": self.chat, "text": text(a, self.bank),
                                                              "disable_web_page_preview": True}) as r:
                        if r.status != 200:
                            log.warning("Telegram не прийняв повідомлення: %s", r.status)
                except Exception as e:           # адресу з токеном у лог не пишемо
                    log.warning("Telegram недоступний: %s", type(e).__name__)
