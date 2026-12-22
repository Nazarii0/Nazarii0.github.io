"""Склеювання того самого матчу з різних контор."""
from __future__ import annotations

import itertools
from collections import defaultdict
from dataclasses import dataclass, field

from .models import Event
from .names import is_virtual, parse, similarity

# На скільки секунд може відрізнятись час початку в різних контор.
TOLERANCE = {"tennis": 3 * 3600, "esports": 3600}
DEFAULT_TOLERANCE = 20 * 60
STRICT = 5 * 60


@dataclass(slots=True)
class Match:
    id: str
    sport: str
    home: str
    away: str
    start: float
    league: str
    members: dict[tuple[str, str], bool] = field(default_factory=dict)  # (джерело, id) -> команди переставлені
    names: list[tuple[str, str]] = field(default_factory=list)


def pair_score(e: Event, home: str, away: str) -> tuple[int, bool]:
    """(оцінка, чи переставлені команди)."""
    best = (0, False)
    for swapped, (h, a) in ((False, (home, away)), (True, (away, home))):
        sh, sa = similarity(e.home, h), similarity(e.away, a)
        if sh and sa and sh + sa > best[0]:
            best = (sh + sa, swapped)
    return best


class Matcher:
    def __init__(self) -> None:
        self.matches: dict[str, Match] = {}
        self.index: dict[tuple[str, str], set[str]] = defaultdict(set)
        self.assigned: dict[tuple[str, str], tuple[str, tuple]] = {}
        self._ids = itertools.count(1)

    def assign(self, e: Event) -> tuple[Match, bool] | None:
        """Матч для події та чи треба міняти місцями команди."""
        if is_virtual(e.home, e.away) or not e.home or not e.away:
            return None
        key, sig = (e.source, e.id), (e.home, e.away, e.start)
        if (old := self.assigned.get(key)):
            m = self.matches.get(old[0])
            if m and old[1] == sig:
                return m, m.members[key]
            if m:
                self._detach(m, key)
        m, swapped = self._find(e)
        if m is None:
            m = Match(f"m{next(self._ids)}", e.sport, e.home, e.away, e.start, e.league)
            self.matches[m.id] = m
            swapped = False
        m.members[key] = swapped
        m.names.append((e.away, e.home) if swapped else (e.home, e.away))
        for t in self._tokens(e):
            self.index[e.sport, t].add(m.id)
        self.assigned[key] = (m.id, sig)
        return m, swapped

    @staticmethod
    def _tokens(e: Event) -> set[str]:
        return {t[:4] for t in parse(e.home)[0] + parse(e.away)[0] if len(t) > 2}

    def _find(self, e: Event) -> tuple[Match | None, bool]:
        ids = set().union(*(self.index.get((e.sport, t), ()) for t in self._tokens(e)))
        tol = TOLERANCE.get(e.sport, DEFAULT_TOLERANCE)
        found = []
        for i in ids:
            m = self.matches.get(i)
            if not m or abs(m.start - e.start) > tol:
                continue
            score, swapped = max((pair_score(e, h, a) for h, a in m.names[:6]), default=(0, False))
            # Обидві назви збіглись лише частково: вимагаємо майже точного часу.
            if not score or score <= 180 and abs(m.start - e.start) > STRICT:
                continue
            found.append((score, m, swapped))
        found.sort(key=lambda x: -x[0])
        if not found:
            return None, False
        if len(found) > 1 and found[0][0] == found[1][0]:
            return None, False               # два однаково схожі матчі: не вгадуємо
        score, m, swapped = found[0]
        if any(src == e.source for src, _ in m.members):
            return None, False               # джерело вже має в цьому матчі іншу подію
        return m, swapped

    def _detach(self, m: Match, key: tuple[str, str]) -> None:
        m.members.pop(key, None)
        self.assigned.pop(key, None)
        if not m.members:
            self._drop(m)

    def _drop(self, m: Match) -> None:
        self.matches.pop(m.id, None)
        for ids in self.index.values():
            ids.discard(m.id)

    def prune(self, alive: set[tuple[str, str]]) -> None:
        for key in [k for k in self.assigned if k not in alive]:
            if m := self.matches.get(self.assigned[key][0]):
                self._detach(m, key)
            else:
                self.assigned.pop(key, None)
        for k in [k for k, v in self.index.items() if not v]:
            del self.index[k]
