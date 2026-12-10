"""Гео акції: для яких регіонів вона доступна і чи підходить Україна.

Результат extract_geo(): dict
  ua:       "yes" | "partial" | "no" | "likely" | "unknown"
            yes      — Україна прямо дозволена або є список заборонених країн без України
            partial  — доступно, крім тимчасово окупованих територій
            no       — акція лише для інших регіонів або Україну прямо виключено
            likely   — в умовах немає жодних гео-обмежень
            unknown  — біржа пише «лише в окремих регіонах», але не уточнює
  only:     [регіони, для яких акція] (українською)
  excluded: [регіони/країни, де недоступна]
  note:     коротке пояснення українською
  quote:    рядок з умов, звідки це взято (оригінал)
"""
import re

# регулярка -> (назва українською, чи входить Україна)
REGIONS = [
    (r"\bEEA\b|European Economic Area|\bEU\b(?! ?stocks)|European Union|OKX Europe|\bEurope\b", "ЄЕЗ (ЄС, Норвегія, Ісландія, Ліхтенштейн)", False),
    (r"\bAPAC\b|Asia[- ]Pacific", "Азійсько-Тихоокеанський регіон", False),
    (r"\bMENA\b|Middle East", "Близький Схід і Північна Африка", False),
    (r"\bSEA\b|South[- ]?East Asia|Southeast Asia", "Південно-Східна Азія", False),
    (r"South Asia", "Південна Азія", False),
    (r"\bAfrica\b|\bAfrican\b", "Африка", False),
    (r"\bLATAM\b|Latin America", "Латинська Америка", False),
    (r"\bCIS\b", "СНД", None),
    (r"\bUkrain\w*|\bUAH\b", "Україна", True),
    (r"\bBrazil\w*|\bBRL\b", "Бразилія", False),
    (r"\bT[uü]rk(ey|iye)\b|\bTRY\b", "Туреччина", False),
    (r"\bIndia\b|\bINR\b", "Індія", False),
    (r"\bPakistan\b|\bPKR\b", "Пакистан", False),
    (r"\bBangladesh\b|\bBDT\b", "Бангладеш", False),
    (r"\bNigeria\b|\bNGN\b", "Нігерія", False),
    (r"\bIndonesia\b|\bIDR\b", "Індонезія", False),
    (r"\bVietnam\b|\bVND\b", "Вʼєтнам", False),
    (r"\bPhilippines\b|\bPHP\b", "Філіппіни", False),
    (r"\bThailand\b|\bTHB\b", "Таїланд", False),
    (r"\bMalaysia\b", "Малайзія", False),
    (r"\bCambodia\b|\bKHR\b|KHQR", "Камбоджа", False),
    (r"\bJapan\b", "Японія", False),
    (r"\bKorea\b", "Корея", False),
    (r"\bKazakhstan\b|\bKZT\b", "Казахстан", False),
    (r"\bArgentin\w*", "Аргентина", False),
    (r"\bMexic\w*", "Мексика", False),
    (r"\bColombia\b", "Колумбія", False),
    (r"\bGeorgia\b", "Грузія", False),
    (r"\bUAE\b|United Arab Emirates", "ОАЕ", False),
    (r"United States|\bUSA\b|\bU\.S\.", "США", False),
    (r"United Kingdom|\bUK\b", "Велика Британія", False),
    (r"Hong Kong", "Гонконг", False),
    (r"Singapore", "Сінгапур", False),
    (r"\bCanada\b", "Канада", False),
    (r"\bAustralia\b", "Австралія", False),
    (r"\bPoland\b", "Польща", False),
    (r"\bNetherlands\b", "Нідерланди", False),
    (r"\bFrance\b", "Франція", False),
    (r"\bGermany\b", "Німеччина", False),
    (r"\bItaly\b", "Італія", False),
    (r"\bSpain\b", "Іспанія", False),
    (r"\bCuba\b", "Куба", False),
    (r"\bIran\b", "Іран", False),
    (r"North Korea", "Північна Корея", False),
    (r"\bSyria\b", "Сирія", False),
    (r"\bRussia\w*", "росія", False),
    (r"\bBelarus\b", "білорусь", False),
    (r"\bCrimea\b", "Крим", False),
]
REGIONS = [(re.compile(rx, re.I), name, ua) for rx, name, ua in REGIONS]

GENERIC = re.compile(r"general announcement|may not be available in (your|users[’'] |certain)|"
                     r"not available in your (region|jurisdiction)|subject to product", re.I)
SELECT = re.compile(r"only (available|open)[^.]{0,30}(in )?(select|certain|eligible) (regions|countries|jurisdictions)|"
                    r"only users in certain regions|users in restricted regions|eligible countries/regions", re.I)
ONLY_RX = re.compile(
    r"(only (be )?(available|open|applicable|valid)|exclusively|is available)[^.]{0,60}?\b(to|for|in)\b[^.]{0,50}?"
    r"(users?|residents?|customers?|card users|traders)?[^.]{0,40}?\b(in|from|of|located in|with)\b\s+(?P<list>[^.;]{2,160})|"
    r"(open to|exclusive(ly)? for)[^.]{0,40}?\b(users?|residents?)\b[^.]{0,20}?\b(in|from)\b\s+(?P<list2>[^.;]{2,120})|"
    r"KYC country(/region)? is (?P<list3>[A-Z][\w ]{2,30})", re.I)
EXCL_RX = re.compile(
    r"(not (be )?(open|available|eligible)|ineligible|excluded|restricted|prohibited|will not be able)[^.:]{0,80}?"
    r"\b(residents?|citizens?|users?|individuals?|nationals?)\b[^.:]{0,60}?\b(of|from|in|residing in)\b\s*(?P<list>[^.]{2,900})|"
    r"(users|residents)[^.:]{0,30}(from|in|residing in) the following (countries|regions|jurisdictions)[^:]{0,120}:\s*(?P<list2>[^.]*)",
    re.I)
OCCUPIED = re.compile(r"(non-?government[- ]controlled|temporarily occupied|occupied)[^.]{0,40}Ukrain|Ukrain\w*[^.]{0,40}\((Crimea|Donetsk|Luhansk)|"
                      r"Crimea|Donetsk|Luhansk|DNR|LNR", re.I)
TITLE_EXCL = re.compile(r"\[?\s*([A-Z][A-Za-z&/ -]{1,25}?)[\s-]+(?:New Users? |VIP |P2P )?Excl\w*ve\s*\]?", re.I)
# назва починається з регіону: «MENA Demo Arena», «LATAM Futures Fiesta», «Türkiye ...»
TITLE_PREFIX = re.compile(r"^\W*(MENA|APAC|SEA|LATAM|Africa|Brazil|T[uü]rkiye|Turkey|EEA|Europe|CIS|South Asia|India|Pakistan|Nigeria|"
                          r"Indonesia|Vietnam|Philippines|Thailand|Japan|Korea|Kazakhstan|Argentina|Mexico|Ukraine)\b", re.I)


def _regions_in(s: str):
    found = []
    for rx, name, ua in REGIONS:
        if rx.search(s) and name not in [f[0] for f in found]:
            found.append((name, ua))
    return found


def _split_list(s: str):
    s = re.split(r"\bor any other\b|\bfor the avoidance\b|\bplease note\b|\bsubject to\b", s, flags=re.I)[0]
    s = re.sub(r"\([^)]*\)", "", s)
    parts = [p.strip(" ,;:-–") for p in re.split(r",|;|\band\b|\bor\b", s)]
    out = []
    for p in parts:
        p = re.sub(r"^(the|all|any)\s+", "", p, flags=re.I).strip()
        if 2 < len(p) < 50 and not re.search(r"\b(users?|promotion|campaign|activity|verification|jurisdiction on)\b", p, re.I) \
                and not re.fullmatch(r"(ineligible |other |restricted |certain )?(jurisdictions?|countries|regions?|territories)", p, re.I):
            out.append(p)
    return out


def _labels(items):
    res = []
    for p in items:
        r = _regions_in(p)
        name = r[0][0] if r else p
        if name not in res:
            res.append(name)
    return res


def extract_geo(title: str, text: str, url: str = "") -> dict:
    text = text or ""
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    only, excluded, quote, ua_occupied, generic, select = [], [], "", False, False, False

    # 1) заголовок: «APAC Exclusive», «[MENA Exclusive]», «Brazil New User Exclusive», «BDT & PKR Exclusive»
    m = TITLE_EXCL.search(title)
    if m and not re.search(r"^(an?|the|new|vip|p2p|limited|bitget|binance|okx|bybit)$", m.group(1).strip(), re.I):
        regs = _regions_in(m.group(1))
        if regs:
            only += [r for r in regs]
            quote = title
    mp = TITLE_PREFIX.search(title)
    if mp and not only:
        only += _regions_in(mp.group(1))
        quote = title
    if "/en-eu/" in url or re.search(r"\bOKX Europe\b", text[:300]):
        only.append(("ЄЕЗ (ЄС, Норвегія, Ісландія, Ліхтенштейн)", False))
        quote = quote or "OKX Europe"

    # 2) текст умов
    for i, line in enumerate(lines[:500]):
        if GENERIC.search(line) and not EXCL_RX.search(line) and not ONLY_RX.search(line):
            generic = True
            continue
        if SELECT.search(line):
            select = True
            quote = quote or line
        mo = ONLY_RX.search(line)
        if mo:
            lst = mo.group("list") or mo.group("list2") or mo.group("list3") or ""
            regs = _regions_in(lst)
            if regs:
                only += regs
                quote = quote or line
        me = EXCL_RX.search(line)
        if me:
            lst = me.group("list") or me.group("list2") or ""
            if line.rstrip().endswith(":") or len(lst.strip()) < 3:
                lst = " ".join(lines[i + 1:i + 3])
            items = _split_list(lst)
            if items:
                excluded += items
                quote = quote or line
                if OCCUPIED.search(lst):
                    ua_occupied = True

    # прибираємо повтори
    seen = set()
    only = [(n, u) for n, u in only if not (n in seen or seen.add(n))]
    ex_labels = _labels(excluded)[:30]
    ex_has_ua_full = any(l == "Україна" for l in ex_labels) and not ua_occupied

    if ex_has_ua_full:
        ua, note = "no", "Україну прямо виключено з акції."
    elif only:
        if any(u is True for _, u in only):
            ua, note = "yes", "Акція доступна для України."
        elif any(u is None for _, u in only):
            ua, note = "unknown", "Акція для окремого регіону, перевір умови щодо України."
        else:
            ua, note = "no", "Акція лише для: " + ", ".join(n for n, _ in only) + "."
    elif ex_labels:
        if ua_occupied:
            ua, note = "partial", "Україна підходить, крім тимчасово окупованих територій."
        else:
            ua, note = "yes", "України немає в списку заборонених країн."
    elif select:
        ua, note = "unknown", "Біржа пише, що акція лише для окремих регіонів, але список не вказує."
    else:
        ua, note = "likely", "Гео-обмежень в умовах не знайдено."

    return {
        "ua": ua,
        "only": [n for n, _ in only],
        "excluded": [l for l in ex_labels if l not in ("Крим",)] + (["окуповані території України"] if ua_occupied else []),
        "note": note,
        "generic": generic,
        "quote": re.sub(r"\s+", " ", quote)[:400],
    }
