"""Основа для джерел коефіцієнтів. Нова контора = новий клас з методом jobs()."""
from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime

import aiohttp

log = logging.getLogger("arb.source")


@dataclass
class Job:
    """Одна регулярна задача джерела: що збирати і як часто."""
    part: str
    every: float
    fetch: Callable[[], Awaitable[list]]


class ApiError(Exception):
    def __init__(self, status: int, text: str, retry_after: float = 0) -> None:
        # Сторінка замість даних означає, що захист сайту не пускає наш сервер.
        text = "сайт не пускає сервер" if text.lstrip().startswith("<") else " ".join(text.split())[:120]
        super().__init__(f"HTTP {status}: {text}")
        self.status, self.retry_after = status, retry_after


class Source:
    name = ""
    book = ""       # назва контори на сайті
    base = ""
    env = ""        # змінна середовища з ключем
    note = ""       # що зараз працює не повністю: видно в /api/health
    auto = False    # вмикати, навіть якщо в config.toml про джерело нічого немає (додане вже після встановлення)

    def __init__(self, cfg: dict, key: str, http: aiohttp.ClientSession) -> None:
        self.cfg, self.key, self.http = cfg, key, http

    def jobs(self) -> list[Job]:
        raise NotImplementedError

    def headers(self) -> dict:
        return {}

    async def get(self, path: str, **params):
        flat = [(k, str(x)) for k, v in params.items() if v is not None
                for x in (v if isinstance(v, (list, tuple)) else [v])]
        async with self.http.get(path if path.startswith("https://") else self.base + path, params=flat, headers=self.headers()) as r:
            if r.status != 200:
                wait = r.headers.get("Retry-After", "")
                raise ApiError(r.status, self.hide(await r.text()), float(wait) if wait.isdigit() else 0)
            self.on_headers(r.headers)
            return await r.json(content_type=None)

    async def post(self, url: str, body):
        async with self.http.post(url, json=body, headers=self.headers()) as r:
            if r.status != 200:
                raise ApiError(r.status, self.hide(await r.text()))
            return await r.json(content_type=None)

    def hide(self, text: str) -> str:
        """Ключ не має потрапити ні в лог, ні на сторінку."""
        return text.replace(self.key, "***") if self.key else text

    def on_headers(self, headers) -> None:
        pass

    async def run(self, engine) -> None:
        await asyncio.gather(*(self._loop(j, engine) for j in self.jobs()))

    async def _loop(self, job: Job, engine) -> None:
        fails = 0
        while True:
            t = time.monotonic()
            try:
                events = await job.fetch()
                engine.update(self.name, job.part, events)
                engine.status[self.name]["note"] = self.note
                fails, wait = 0, job.every
            except asyncio.CancelledError:
                raise
            except Exception as e:
                fails += 1
                text = self.hide(str(e) or type(e).__name__)
                engine.fail(self.name, text)
                log.warning("%s/%s: %s", self.name, job.part, text)
                # Чим більше помилок поспіль, тим довша пауза: не тиснемо на чужий сервер.
                wait = max(job.every, min(600, 5 * 2 ** min(fails, 7)), getattr(e, "retry_after", 0))
                if getattr(e, "status", 0) in (401, 403):
                    wait = 600
            await asyncio.sleep(max(0.2, wait - (time.monotonic() - t)) + random.uniform(0, 0.2))


def iso(s: str) -> float:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None
