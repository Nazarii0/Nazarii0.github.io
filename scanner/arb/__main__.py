"""Запуск: python -m arb [--config config.toml] [--demo]"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import tomllib
from pathlib import Path

import aiohttp
from aiohttp import web

from . import rates
from .bot import Bot
from .engine import Engine
from .server import Api
from .sources.altenar import Betking, Beton
from .sources.betby import BcGame, CsgoEmpire, Duel, Roobet
from .sources.cloudbet import Cloudbet
from .sources.demo import Demo
from .sources.kalshi import Kalshi
from .sources.kambi import Kambi
from .sources.matchbook import Matchbook
from .sources.odds_api_io import OddsApiIo
from .sources.pinnacle import Pinnacle
from .sources.polymarket import Polymarket
from .sources.shuffle import Shuffle
from .sources.smarkets import Smarkets
from .sources.sxbet import SxBet
from .sources.the_odds_api import TheOddsApi
from .sources.vbet import Vbet

SOURCES = [Vbet, Betking, Beton, Duel, BcGame, CsgoEmpire, Roobet, Shuffle, Polymarket, Kalshi, Kambi, Matchbook, Smarkets,
           Pinnacle, OddsApiIo, TheOddsApi, Cloudbet, SxBet]
log = logging.getLogger("arb")


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.toml")
    ap.add_argument("--demo", action="store_true", help="навчальні дані замість справжніх")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = tomllib.loads(Path(args.config).read_text(encoding="utf-8"))
    srv = cfg.get("server", {})
    data = Path(srv.get("data_dir", "data"))
    data.mkdir(parents=True, exist_ok=True)
    engine = Engine(cfg.get("engine", {}), None if args.demo else data / "history.csv")

    timeout = aiohttp.ClientTimeout(total=25, sock_connect=10)
    async with aiohttp.ClientSession(timeout=timeout, trust_env=True) as http:
        sources = []
        if args.demo:
            sources.append(Demo({}, "", http))
        else:
            engine.titles = {c.name: c.book or c.name for c in SOURCES}
            for cls in SOURCES:
                c = cfg.get("sources", {}).get(cls.name, {"enabled": cls.auto})
                key = os.environ.get(cls.env, "").strip()
                if not c.get("enabled"):
                    continue
                if cls.env and not key:
                    log.warning("%s увімкнено, але ключа %s немає в .env: пропускаю", cls.name, cls.env)
                    engine.fail(cls.name, "немає ключа")
                    continue
                sources.append(cls(c, key, http))
        engine.live = args.demo or any(s.cfg.get("live") for s in sources)
        tasks = [engine.run(), rates.run(http, engine.rates), *(s.run(engine) for s in sources)]
        token, bot = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(), None
        if token and not args.demo:
            bot = Bot(cfg.get("bot", {}), token, http, data / "telegram.json")
            tasks.append(bot.run(engine))
        if not sources:
            log.warning("Жодного джерела не підключено: вилок не буде. Дивись README.md")
        runner = web.AppRunner(Api(engine, srv.get("origins", []), args.demo, bot).app())
        await runner.setup()
        await web.TCPSite(runner, os.environ.get("ARB_HOST") or srv.get("host", "127.0.0.1"), srv.get("port", 8090)).start()
        log.info("працюю: джерел %d", len(sources))
        await asyncio.gather(*tasks)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
