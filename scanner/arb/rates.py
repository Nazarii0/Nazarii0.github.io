"""Курси НБУ, щоб показати ліміти в гривні. Офіційна відкрита адреса, ключ не потрібен."""
from __future__ import annotations

import asyncio
import logging

import aiohttp

log = logging.getLogger("arb.rates")
URL = "https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange?json"


def parse(rows: list[dict]) -> dict[str, float]:
    out = {r["cc"]: round(float(r["rate"]), 4) for r in rows if r["cc"] in ("USD", "EUR", "GBP")}
    if "USD" in out:
        out["USDC"] = out["USD"]
    return out


async def run(http: aiohttp.ClientSession, rates: dict[str, float]) -> None:
    """Оновлює словник на місці. Без звʼязку лишається попередній курс, а без жодного сайт показує валюту контори."""
    while True:
        wait = 6 * 3600
        try:
            async with http.get(URL) as r:
                r.raise_for_status()
                rates.update(parse(await r.json(content_type=None)))
        except Exception as e:
            log.warning("курс НБУ недоступний: %s", type(e).__name__)
            wait = 600
        await asyncio.sleep(wait)
