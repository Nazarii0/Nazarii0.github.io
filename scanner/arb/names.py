"""Порівняння назв команд і гравців з різних контор.

Помилка тут коштує грошей: якщо склеїти два різні матчі, «вилка» буде вигадана.
Тому правило просте: сумніваємось, отже не склеюємо.
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from rapidfuzz.fuzz import ratio

CYR = {
    "а": "a", "б": "b", "в": "v", "г": "g", "ґ": "g", "д": "d", "е": "e", "є": "ie", "ж": "zh",
    "з": "z", "и": "i", "і": "i", "ї": "i", "й": "i", "к": "k", "л": "l", "м": "m", "н": "n",
    "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ь": "", "ю": "iu", "я": "ia", "ъ": "", "ы": "i",
    "э": "e", "ё": "e", "ʼ": "", "'": "", "’": "",
}
LATIN = str.maketrans({"ø": "o", "ł": "l", "đ": "d", "ß": "ss", "æ": "ae", "œ": "oe", "ı": "i", "ð": "d", "þ": "th"})

# Цілі фрази, які контори скорочують по-різному (вже без діакритики, малими літерами).
PHRASES = {
    "paris saint germain": "psg", "paris sg": "psg", "paris st germain": "psg",
    "man utd": "manchester united", "man united": "manchester united", "manchester utd": "manchester united",
    "man city": "manchester city", "internazionale": "inter milan", "olympique lyonnais": "lyon", "wolves": "wolverhampton",
    "wolverhampton wanderers": "wolverhampton", "spurs": "tottenham", "tottenham hotspur": "tottenham",
    "nottm forest": "nottingham forest", "sheff utd": "sheffield united", "sheff wed": "sheffield wednesday",
    "atl madrid": "atletico madrid", "athletic club": "athletic bilbao", "brighton hove albion": "brighton",
    "west ham united": "west ham", "newcastle united": "newcastle", "leicester city": "leicester",
    "united states": "usa", "korea republic": "south korea", "czechia": "czech republic",
    "ivory coast": "cote divoire", "la clippers": "los angeles clippers", "la lakers": "los angeles lakers",
    "ny knicks": "new york knicks", "ninjas in pyjamas": "nip", "natus vincere": "navi",
}
TOKENS = {
    "munchen": "munich", "muenchen": "munich", "koln": "cologne", "koeln": "cologne", "wien": "vienna",
    "kiev": "kiiv", "moskva": "moscow", "praha": "prague", "milano": "milan", "roma": "roma",
    "utd": "united", "st": "saint", "sankt": "saint", "dinamo": "dinamo", "beograd": "belgrade",
    "bucuresti": "bucharest", "warszawa": "warsaw", "kobenhavn": "copenhagen", "athletico": "atletico",
}
NOISE = {
    "fc", "cf", "sc", "ac", "afc", "cfc", "bc", "bk", "fk", "sk", "kk", "ssc", "as", "cd", "ud", "sv", "vfl", "vfb",
    "tsg", "rc", "if", "ff", "hc", "bbc", "club", "de", "the", "team", "esports", "gaming", "calcio", "e", "v",
    "fk", "nk", "ks", "sd", "rcd", "ca", "ec", "fbc", "basket", "basketball", "hockey", "fk", "1", "and",
}
# Слова, які мають десятки клубів: збігу лише за ними замало.
GENERIC = {
    "real", "united", "city", "athletic", "atletico", "sporting", "dinamo", "racing", "deportivo",
    "olimpik", "olimpique", "olimpiakos", "spartak", "lokomotiv", "cska", "saint", "new", "los", "san", "north",
    "south", "west", "east", "union", "borussia", "manchester", "sheffield", "bristol", "american", "nacional",
    "independiente", "universidad", "al", "el", "la", "rapid", "torpedo", "metalist", "zenit", "town", "rovers",
}
WOMEN = re.compile(r"\s(?:w|zh)$|\b(women|womens|ladies|fem|femenino|feminine|femminile|frauen|zhinki)\b|\((?:w|ж|f)\)")
YOUTH = re.compile(r"\b(?:u|under|sub)[ -]?(\d{2})\b")
RESERVE = re.compile(r"\b(ii|iii|reserves?|res)\b|\sb$")
VIRTUAL = re.compile(r"\b(cyber|virtual|srl|simulated|esoccer|ebasketball|e-soccer|2x\d|3x3|4x4|5x5)\b|\([a-z0-9_]{3,}\)\s*(?:esports)?$")


@lru_cache(maxsize=50_000)
def fold(name: str) -> str:
    s = name.lower().strip()
    s = "".join(CYR.get(c, c) for c in s).translate(LATIN)
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c))


@lru_cache(maxsize=50_000)
def parse(name: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Повертає (слова назви, позначки). Позначки: жінки, вік, дубль, пара."""
    s = fold(name)
    marks = []
    if WOMEN.search(s):
        marks.append("women")
        s = WOMEN.sub(" ", s)
    if m := YOUTH.search(s):
        marks.append("u" + m[1])
        s = YOUTH.sub(" ", s)
    if RESERVE.search(s):
        marks.append("reserve")
        s = RESERVE.sub(" ", s)
    if "/" in s or " & " in s and len(s.split()) <= 5:
        marks.append("pair")
    if VIRTUAL.search(name.lower()):
        marks.append("virtual")
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    for a, b in PHRASES.items():
        s = re.sub(rf"\b{a}\b", b, s)
    out = []
    for t in s.split():
        t = TOKENS.get(t, t).replace("y", "i")
        if t in NOISE or (t.isdigit() and len(t) != 3):   # «Bayer 04», «Schalke 04», «Hannover 96»
            continue
        out.append(t)
    return tuple(out or s.split()), tuple(sorted(marks))


def _same(a: str, b: str) -> bool:
    if a == b:
        return True
    return min(len(a), len(b)) >= 6 and ratio(a, b) >= 90


@lru_cache(maxsize=200_000)
def similarity(a: str, b: str) -> int:
    """100: та сама назва, 90: одна назва коротша за іншу, 0: різні."""
    (ta, ma), (tb, mb) = parse(a), parse(b)
    if ma != mb or not ta or not tb:
        return 0
    left_b, left_a, shared = list(tb), [], []
    for t in ta:
        hit = next((x for x in left_b if _same(t, x)), None)
        if hit is None:
            left_a.append(t)
        else:
            left_b.remove(hit)
            shared.append(t)
    # Ініціали: «N. Djokovic» і «Novak Djokovic»
    initials = False
    for t in list(left_a):
        hit = next((x for x in left_b if x[0] == t[0] and (len(x) == 1) != (len(t) == 1)), None)
        if hit and shared:
            left_a.remove(t)
            left_b.remove(hit)
            initials = True
    if left_a and left_b or not shared:
        return 0
    if not left_a and not left_b:
        return 95 if initials else 100
    return 90 if any(t not in GENERIC and len(t) > 2 for t in shared) else 0


def is_virtual(*names: str) -> bool:
    return any("virtual" in parse(n)[1] for n in names)
