"""Duel, BC.Game, CSGOEmpire і Roobet: спортрозділ усім робить платформа Betby.

Сайти контор читають лінію з цих адрес без входу. Ціни звірено із сайтами 24.12.2026.
BC.Game, CSGOEmpire і Roobet мають однакові коефіцієнти, Duel зазвичай трохи кращі.
"""
from __future__ import annotations

import asyncio
import re
import time

from ..models import FULL, HCAP, REG, RESULT, TOTAL, Event, Quote
from .base import ApiError, Job, Source, num

SPORTS = {"1": "football", "2": "basketball", "4": "hockey", "5": "tennis", "16": "amfootball",
          "109": "esports", "110": "esports", "111": "esports", "194": "esports"}
WIN, SIDE, OU = {"4": "H", "5": "A"}, {"1714": "home", "1715": "away"}, {"12": "over", "13": "under"}
BALL, ICE = ("basketball", "amfootball"), ("hockey",)
# номер ринку -> (види спорту, ринок, період, сторони)
MARKETS = {
    "1": (("football", "hockey"), RESULT, REG, {"1": "H", "2": "D", "3": "A"}),
    "10": (("football", "hockey"), RESULT, REG, {"9": "HD", "10": "HA", "11": "DA"}),
    "11": (("football",), HCAP, REG, {"4": "home", "5": "away"}),        # нічия = повернення, тобто фора 0
    "16": (("football", "hockey"), HCAP, REG, SIDE), "18": (("football", "hockey"), TOTAL, REG, OU),
    "186": (("tennis", "esports"), RESULT, FULL, WIN),
    "219": (BALL, RESULT, FULL, WIN), "223": (BALL, HCAP, FULL, SIDE), "225": (BALL, TOTAL, FULL, OU),
    "406": (ICE, RESULT, FULL, WIN), "410": (ICE, HCAP, FULL, SIDE), "412": (ICE, TOTAL, FULL, OU),
}


class Betby(Source):
    brand = ""       # номер контори на платформі
    host = ""        # адреса лінії; якщо зміниться, нову беремо з файлу renderer
    renderer = ""
    link = ""

    def jobs(self) -> list[Job]:
        self.version, self.events = 0, []
        return [Job("pre", self.cfg.get("every", 30), self.collect)]

    async def collect(self) -> list[Event]:
        try:
            return await self.load()
        except Exception:
            async with self.http.get(self.renderer) as r:
                found = re.search(r"api-[a-z]-[\w-]+", await r.text()) if r.status == 200 else None
            if not found or found[0] == self.host:
                raise
            self.host = found[0]
            return await self.load()

    async def load(self) -> list[Event]:
        url = f"https://{self.host}.sptpub.com/api/v4/prematch/brand/{self.brand}/en/"
        head = await self.get(url + "0")
        # Лінія приходить знімками. Поки знімок той самий, вдруге його не качаємо.
        if head["version"] != self.version:
            ids = dict.fromkeys(head["top_events_versions"] + head["rest_events_versions"])
            parts = await asyncio.gather(*(self.get(url + str(v)) for v in ids))
            if not parts:
                raise ApiError(502, "порожня лінія")
            self.events, self.version = self.parse(parts, head["version"] / 1000), head["version"]
        return self.events

    def parse(self, parts: list[dict], ts: float) -> list[Event]:
        names: dict[str, dict] = {k: {} for k in ("sports", "categories", "tournaments")}
        raw: dict[str, dict] = {}
        for p in parts:
            for k, d in names.items():
                d.update(p.get(k) or {})
            for i, e in (p.get("events") or {}).items():
                old = raw.setdefault(i, {"markets": {}})
                old["markets"].update(e.get("markets") or {})
                old.update({k: v for k, v in e.items() if k != "markets"})
        now, out = time.time(), []
        for i, g in raw.items():
            d = g.get("desc") or {}
            sport, teams = SPORTS.get(d.get("sport")), d.get("competitors") or []
            if not sport or d.get("type") != "match" or len(teams) != 2 or (g.get("state") or {}).get("status") != 0 \
                    or not now < d["scheduled"] <= now + self.cfg.get("hours", 72) * 3600:
                continue
            league = names["tournaments"].get(d["tournament"], {})
            path = [names["sports"].get(d["sport"], {}).get("slug"), names["categories"].get(d["category"], {}).get("slug"),
                    league.get("slug"), f"{d['slug']}-{i}"]
            url = self.link + "/".join(path) if all(path) else self.link.partition("?")[0].rstrip("/")
            e = Event(self.name, i, sport, league.get("name", ""), teams[0]["name"], teams[1]["name"], float(d["scheduled"]))
            for mid, variants in g["markets"].items():
                kinds, market, scope, sides = MARKETS.get(mid, ((), "", "", {}))
                if sport not in kinds:
                    continue
                for spec, odds in variants.items():
                    line = None if market == RESULT else 0.0 if mid == "11" else num(spec.partition("=")[2])
                    if market == RESULT and spec or market != RESULT and line is None:
                        continue
                    for o, v in odds.items():
                        # Поле «b» поруч із ціною означає особливий стан ставки: такі пропускаємо.
                        if o in sides and (price := num(v.get("k"))) and set(v) == {"k"}:
                            e.quotes.append(Quote(self.book, market, scope, sides[o], price, ts, line, url=url))
            out.append(e)
        return out


class Duel(Betby):
    name, book, brand, host = "duel", "Duel", "2482975601191952386", "api-a-c7818b61-600"
    renderer, link = "https://duel.sptpub.com/bt-renderer.min.js", "https://duel.com/sports?bt-path=/"


class BcGame(Betby):
    name, book, brand, host = "bcgame", "BC.Game", "2103509236163162112", "api-k-c7818b61-623"
    renderer, link = "https://bcgame.sptsportscdn.com/bt-renderer.min.js", "https://bc.game/sports/"


class CsgoEmpire(Betby):
    name, book, brand, host = "csgoempire", "CSGOEmpire", "2432911154364948480", "api-h-c7818b61-608"
    renderer, link = "https://csgoempire.sptpub.com/bt-renderer.min.js", "https://csgoempire.com/match-betting?bt-path=/"


class Roobet(Betby):
    name, book, brand, host = "roobet", "Roobet", "2186449803775455232", "api-g-c7818b61-607"
    renderer, link = "https://roobet.sptpub.com/bt-renderer.min.js", "https://roobet.com/sports/"
