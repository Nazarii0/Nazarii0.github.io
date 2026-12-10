"""Розбір тексту: очищення HTML, пошук дат і дедлайнів, призового фонду, типу акції."""
import html as _html
import re
from datetime import datetime, timedelta, timezone

UTC = timezone.utc

# ---------- HTML -> текст ----------

def html_to_text(s: str) -> str:
    if not s:
        return ""
    s = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?is)<!--.*?-->", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</(p|li|h\d|tr|div|section|td|th)>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = _html.unescape(s).replace("\xa0", " ").replace("​", "")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r" *\n *", "\n", s)
    return re.sub(r"\n{2,}", "\n", s).strip()


def clean(s: str, limit: int = 0) -> str:
    s = re.sub(r"\s+", " ", _html.unescape(s or "")).strip()
    if limit and len(s) > limit:
        s = s[: limit - 1].rsplit(" ", 1)[0].rstrip(",.;:—-") + "…"
    return s

# ---------- Дати ----------

MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
MON = r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?"
TIME = r"(\d{1,2})(?::(\d{2}))?(?::\d{2})?\s*(AM|PM|am|pm)?"

RE_ISO = re.compile(r"(?<!\d)(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T,]+(\d{1,2}):(\d{2})(?::\d{2})?)?")
RE_MDY = re.compile(MON + r"\s+(\d{1,2})(?:st|nd|rd|th)?(?!\d)(?:\s*,?\s*(20\d{2}))?", re.I)
RE_DMY = re.compile(r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?\s+" + MON + r"(?:\s*,?\s*(20\d{2}))?", re.I)
RE_TZ = re.compile(r"\(?\s*(?:UTC|GMT)\s*([+-]\s*\d{1,2})?(?::?(\d{2}))?\s*\)?", re.I)
RE_TIME_NEAR = re.compile(r"(?<![\d.])(\d{1,2})(?::(\d{2}))(?::\d{2})?\s*(AM|PM|am|pm)?|(?<![\d.:])(\d{1,2})\s*(AM|PM|am|pm)\b")


def _tz_offset(line: str) -> timedelta:
    m = RE_TZ.search(line)
    if not m or not m.group(1):
        return timedelta(0)
    h = int(m.group(1).replace(" ", ""))
    mins = int(m.group(2) or 0) * (1 if h >= 0 else -1)
    return timedelta(hours=h, minutes=mins)


def _hm(h, mi, ampm):
    h = int(h)
    mi = int(mi or 0)
    if ampm:
        ampm = ampm.lower()
        if ampm == "pm" and h < 12:
            h += 12
        if ampm == "am" and h == 12:
            h = 0
    if h > 23 or mi > 59:
        return None
    return h, mi


def find_dates(line: str, ref: datetime):
    """Повертає список (datetime UTC, має_час) у порядку появи в рядку."""
    out = []
    off = _tz_offset(line)
    taken = []

    def add(pos_end, y, mo, d, hm, pos_start):
        try:
            dt = datetime(y, mo, d, *(hm or (0, 0)), tzinfo=UTC) - off
        except ValueError:
            return
        taken.append((pos_start, pos_end))
        out.append((pos_start, dt, bool(hm)))

    for m in RE_ISO.finditer(line):
        hm = _hm(m.group(4), m.group(5), None) if m.group(4) else None
        if not hm:
            hm = _time_around(line, m.start(), m.end())
        add(m.end(), int(m.group(1)), int(m.group(2)), int(m.group(3)), hm, m.start())

    def overlaps(a, b):
        return any(not (b <= s or a >= e) for s, e in taken)

    for rx, order in ((RE_MDY, "mdy"), (RE_DMY, "dmy")):
        for m in rx.finditer(line):
            if overlaps(m.start(), m.end()):
                continue
            if order == "mdy":
                mo, d, y = m.group(1), m.group(2), m.group(3)
            else:
                d, mo, y = m.group(1), m.group(2), m.group(3)
            mo = MONTHS.get(mo[:3].lower())
            d = int(d)
            if not mo or not 1 <= d <= 31:
                continue
            if y:
                y = int(y)
            else:  # рік не вказаний: найближчий до дати публікації
                y = ref.year
                try:
                    if datetime(y, mo, d, tzinfo=UTC) < ref - timedelta(days=60):
                        y += 1
                except ValueError:
                    continue
            hm = _time_around(line, m.start(), m.end())
            add(m.end(), y, mo, d, hm, m.start())
    out.sort(key=lambda x: x[0])
    return [(dt, has_t) for _, dt, has_t in out]


def _time_around(line, s, e):
    after = line[e:e + 16]
    before = line[max(0, s - 16):s]
    for chunk in (after, before):
        m = RE_TIME_NEAR.search(chunk)
        if m:
            if m.group(1):
                hm = _hm(m.group(1), m.group(2), m.group(3))
            else:
                hm = _hm(m.group(4), 0, m.group(5))
            if hm:
                return hm
    return None


PERIOD_KW = re.compile(
    r"(promotion|activity|campaign|event|competition|tournament|task|subscription|trading|staking|registration|airdrop|claim)?\s*"
    r"(period|duration|time\s*frame|timeline|dates?|time)\s*[:：]|"
    r"\b(ends?|ending|until|deadline|valid until|available until|through|runs? (?:from|until))\b", re.I)
SKIP_KW = re.compile(r"(distribut|credited|airdropp?ed to|snapshot|listing time|opening time|deposit opens|withdrawals? open|"
                     r"review|within \w+ (days|weeks)|after the (campaign|promotion|event) ends)", re.I)


CUT_RX = re.compile(r"\n(related articles|you may also like|disclaimer|risk warning|more announcements|latest articles)\b", re.I)
STRONG_KW = re.compile(r"(period|duration|time\s*frame|timeline)\b", re.I)


def extract_period(text: str, published: datetime):
    """Шукає період акції у тексті. Повертає (start, end) у UTC або (None, None).
    Рядки з «period/duration» мають пріоритет над «until/through/ends»."""
    if not text:
        return None, None
    m = CUT_RX.search(text)
    if m and m.start() > 200:
        text = text[:m.start()]
    found = {True: ([], []), False: ([], [])}  # strong -> (starts, ends)
    lines = [l for l in text.split("\n") if l.strip()]
    for i, line in enumerate(lines[:400]):
        if not PERIOD_KW.search(line) or SKIP_KW.search(line):
            continue
        chunk = line if len(line) > 25 else line + " " + " ".join(lines[i + 1:i + 3])
        ds = find_dates(chunk, published)
        if not ds:
            continue
        strong = bool(STRONG_KW.search(line))
        starts, ends = found[strong]
        if len(ds) >= 2:
            starts.append(ds[0])
            ends.append(ds[-1])
        elif re.search(r"\b(ends?|until|deadline|through|by)\b", chunk, re.I):
            ends.append(ds[0])
        else:
            starts.append(ds[0])
    lo = published - timedelta(days=30)
    hi = published + timedelta(days=400)
    for strong in (True, False):
        starts, ends = found[strong]
        ends = [e for e in ends if lo <= e[0] <= hi]
        starts = [s for s in starts if lo <= s[0] <= hi]
        if not ends and not starts:
            continue
        end = None
        if ends:
            dt, has_t = max(ends, key=lambda x: x[0])
            end = dt if has_t else dt + timedelta(hours=23, minutes=59)
        start = min(starts, key=lambda x: x[0])[0] if starts else None
        if start and end and start > end:
            start = None
        if end or strong:
            return start, end
    return None, None

# ---------- Призовий фонд ----------

NUM = r"(\d{1,3}(?:[,\s]\d{3})+|\d+(?:\.\d+)?)\s*(K|M|million|thousand)?"
RE_PRIZE_USD = re.compile(r"\$\s?" + NUM, re.I)
RE_PRIZE_TOKEN = re.compile(NUM + r"\s+(?:worth of\s+|in\s+)?([A-Z][A-Z0-9]{1,9})\b")
SKIP_TOKENS = {"UTC", "GMT", "AM", "PM", "APR", "APY", "VIP", "KYC", "API", "P2P", "NFT", "AI", "ID", "PDT", "EST", "HKT", "SGT"}


def _num(n, mult):
    v = float(re.sub(r"[,\s]", "", n))
    if mult:
        m = mult.lower()
        v *= 1_000 if m in ("k", "thousand") else 1_000_000
    return v


def fmt_num(v: float) -> str:
    if v >= 1_000_000 and v % 100_000 == 0:
        s = f"{v / 1_000_000:.1f}".rstrip("0").rstrip(".")
        return f"{s} млн"
    return f"{int(v):,}".replace(",", " ") if v == int(v) else f"{v:,.2f}".replace(",", " ")


def extract_prize(title: str, text: str = ""):
    raw = extract_prize_raw(title, text)
    if not raw:
        return None
    v, unit = raw
    return f"{fmt_num(v)} $" if unit == "$" else f"{fmt_num(v)} {unit}"


def fmt_usd(v: float) -> str:
    """Коротко: $1.2 млн, $350 тис., $12 400."""
    if v >= 1_000_000:
        return "$" + f"{v / 1_000_000:.1f}".rstrip("0").rstrip(".") + " млн"
    if v >= 100_000:
        return "$" + f"{round(v / 1000):,}".replace(",", " ") + " тис."
    if v >= 100:
        return "$" + f"{round(v / 10) * 10:,}".replace(",", " ")
    return "$" + f"{v:.0f}" if v >= 1 else "<$1"


def extract_prize_raw(title: str, text: str = ""):
    """Найбільша сума з заголовка (або з першого абзацу тексту): (значення, '$' або тікер)."""
    for src in (title, (text or "")[:1200]):
        best = None
        for m in RE_PRIZE_USD.finditer(src):
            v = _num(m.group(1), m.group(2))
            if v >= 100 and (not best or v > best[0]):
                best = (v, "$")
        if best:
            return best
        for m in RE_PRIZE_TOKEN.finditer(src):
            tok = m.group(3)
            if tok in SKIP_TOKENS:
                continue
            v = _num(m.group(1), m.group(2))
            if v >= 10 and (not best or (tok in ("USDT", "USDC") and best[1] not in ("USDT", "USDC")) or v > best[0]):
                best = (v, tok)
        if best:
            return best
    return None

# ---------- Тип акції ----------

# (тип, сильні ознаки, слабкі ознаки). Заголовок важить утричі більше за текст.
TYPES = [
    ("rewards", r"\b(winners?|results?)\b.*\b(announce|list|are out)|rewards? (have|has) been|have been distributed|distribution (is )?complete|reward distribution|announcement of (the )?winners|winners? list", None),
    ("competition", r"competition|tournament|championship|leaderboard|showdown|\bleague\b|battle|\barena\b|trading challenge|challenge round|wsot|trading festival", r"\brace\b|\bpk\b|\brank"),
    ("airdrop", r"airdrop|candy ?bomb|launchpool|hodler|megadrop|launchpad|giveaway|\bclaim\b|lucky draw|mystery box|red packet|jumpstart|poolx", r"voucher|\bdrop\b|trade to (share|earn|win)|share (up to )?\$?\d|split|prize pool|booster"),
    ("quiz", r"quiz|word of the day|learn (&|and) earn|\bquest\b|check-?in|puzzle", r"\btasks?\b|\bguess\b"),
    ("earn", r"\bapr\b|\bapy\b|staking|savings|dual investment|\bvault\b", r"\bearn\b|\bstake\b|yield|lending|wealth"),
    ("newuser", r"new users?|newcomer|first deposit|welcome (bonus|gift)", None),
    ("referral", r"invite|referral|refer (a )?friend", None),
    ("cashback", r"cashback|cash back|fee (discount|rebate)|zero[- ]fee|0 fee|rebate", None),
]
TYPES = [(k, re.compile(a, re.I), re.compile(b, re.I) if b else None) for k, a, b in TYPES]


def classify(title: str, text: str = "") -> str:
    head = (text or "")[:800]
    if TYPES[0][1].search(title) or re.search(r"(meet|announc\w*) the winners|winners of", title + " " + head[:200], re.I):
        return "rewards"
    best, best_score = "other", 0
    for i, (key, strong, weak) in enumerate(TYPES[1:]):
        score = 0
        if strong.search(title):
            score += 6
        elif weak and weak.search(title):
            score += 2
        if strong.search(head):
            score += 3
        elif weak and weak.search(head):
            score += 1
        if score > best_score:
            best, best_score = key, score
    return best


# Для «загальних» джерел (Telegram-канали, розділ «Інше») — сильні ознаки акції.
PROMO_RX = re.compile(
    r"campaign|promotion|promo\b|competition|tournament|championship|airdrop|giveaway|prize|cashback|bonus|voucher|"
    r"quiz|\bclaim\b|leaderboard|lucky draw|reward pool|rewards? worth|share (up to )?[$€]?\d|win (up to )?[$€]?\d|"
    r"\d+(\.\d+)?% (total |base )?apr|launchpool|jumpstart|candy ?bomb|megadrop|hodler|spend (&|and) win|"
    r"(meet|announc\w*) the winners|winners of|trading festival", re.I)
NOT_PROMO_RX = re.compile(
    r"delist|maintenance|suspen|will list\b|listing of|dividend|api (update|change)|migration|upgrade|removal|"
    r"notice of|adjust|contract swap|hard ?fork|rebrand|terminat|discontinu|careers?|openings|vacanc|"
    r"we'?re live|livestream|\bama\b|dictionary|now supports|update android", re.I)


def looks_like_promo(title: str, text: str = "") -> bool:
    if NOT_PROMO_RX.search(title):
        return False
    return bool(PROMO_RX.search(title + " " + (text or "")[:400]))


# ---------- Короткий опис українською ----------

TYPE_UK = {
    "competition": "Торговий турнір",
    "airdrop": "Аірдроп / клейм",
    "rewards": "Нагороди нараховано",
    "earn": "Earn / стейкінг",
    "quiz": "Квіз / завдання",
    "newuser": "Для нових користувачів",
    "referral": "Запроси друга",
    "cashback": "Кешбек / знижка",
    "other": "Акція",
}

WHAT_UK = {
    "competition": "Торгуй у межах акції й піднімайся в лідерборді: нагороди отримують найкращі за обсягом або прибутком.",
    "airdrop": "Виконай умови (торгівля, стейк чи реєстрація) і забери свою частку роздачі.",
    "rewards": "Біржа підбила підсумки акції: перевір акаунт, нагороди вже нараховані або нараховуються.",
    "earn": "Поклади монети в Earn або стейкінг і отримуй підвищений відсоток.",
    "quiz": "Пройди квіз або прості завдання й отримай нагороду.",
    "newuser": "Бонус для нових користувачів: зареєструйся, пройди KYC і виконай умови.",
    "referral": "Запрошуй друзів і отримуй бонуси за їхню реєстрацію та торгівлю.",
    "cashback": "Повертай частину комісій або витрат завдяки акції.",
    "other": "Акція біржі: деталі й умови за посиланням.",
}


def summary_uk(kind: str, title: str, text: str, prize: str | None) -> str:
    parts = [WHAT_UK.get(kind, WHAT_UK["other"])]
    t = (title + " " + (text or "")[:1500]).lower()
    extra = []
    if re.search(r"new users?|newcomer", t) and kind != "newuser":
        extra.append("Є окремі нагороди для нових користувачів.")
    if re.search(r"\bkyc\b|identity verification|verified users", t):
        extra.append("Потрібна верифікація (KYC).")
    if re.search(r"register|\[join now\]|join now|sign up for the (campaign|event)|enroll", t) and kind not in ("rewards",):
        extra.append("Не забудь натиснути «Join / Register» на сторінці акції.")
    return " ".join(parts + extra[:3])


def first_sentence(text: str, title: str = "", limit: int = 220) -> str:
    """Перше змістовне речення з тексту оголошення (оригінал, англійською)."""
    for line in (text or "").split("\n"):
        l = line.strip()
        if len(l) < 40 or l.lower().startswith(("this is a general announcement", "dear", "fellow", "hi ", "hello",
                                                "disclaimer", "note:", "please note", "*", "activity :", "activity:")):
            continue
        if title and l.startswith(title[:30]):
            continue
        if re.match(r"^[\w ]{0,30}(period|duration|time)\s*[:：]", l, re.I):
            continue
        return clean(l, limit)
    return ""

# ---------- Нарахування нагород / оголошення переможців ----------

WORDNUM = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
WORDNUM.update({"thirty": 30, "twenty-one": 21, "a": 1, "an": 1})
_N = r"(\d{1,3}|[a-z\-]+)"
RE_DIST_REL = re.compile(
    r"(distribut\w*|credited|issued|sent|airdrop\w*|announced)[^.\n]{0,90}?\bwithin\s+(?:\(?" + _N + r"\)?\s*(?:to|-|–)\s*)?\(?" + _N +
    r"\)?\s*(working |business |calendar )?(hours?|days?|weeks?)\s*(after|of|following|from)?\s*([^.\n]{0,60})", re.I)
RE_DIST_ABS = re.compile(r"(distribut\w*|credited|issued|sent out|airdrop\w*)[^.\n]{0,100}?\b(by|on|before)\b", re.I)
RE_WIN_ABS = re.compile(r"winners?[^.\n]{0,60}?(announced|published|revealed)[^.\n]{0,40}?\b(on|by|before)\b", re.I)


def _wn(s):
    if s is None:
        return None
    s = s.lower()
    if s.isdigit():
        return int(s)
    return WORDNUM.get(s)


def extract_payouts(text: str, end, published):
    """Події після акції: [(kind, datetime, approx)] де kind — 'payout' або 'winners'."""
    out = []
    if not text:
        return out
    m = CUT_RX.search(text)
    if m and m.start() > 200:
        text = text[:m.start()]
    for line in text.split("\n")[:400]:
        if len(line) > 600:
            continue
        low = line.lower()
        kind = "winners" if re.search(r"winners?[^.]{0,40}(announced|published|revealed)", low) else "payout"
        # явна дата: «Rewards will be distributed by 2026-12-30»
        if RE_DIST_ABS.search(line) or RE_WIN_ABS.search(line):
            ds = find_dates(line, published)
            if ds:
                dt, has_t = ds[-1]
                if published - timedelta(days=1) <= dt <= published + timedelta(days=400):
                    out.append((kind, dt if has_t else dt + timedelta(hours=23, minutes=59), False))
                    continue
        # відносна: «within 7 working days after the promotion ends»
        m = RE_DIST_REL.search(line)
        if m:
            n = _wn(m.group(3))
            if n is None or n > 90:
                continue
            unit = m.group(5).lower()
            delta = timedelta(hours=n) if unit.startswith("hour") else timedelta(weeks=n) if unit.startswith("week") else \
                timedelta(days=-(-n * 7 // 5) if (m.group(4) or "").strip() in ("working", "business") else n)
            rest = (m.group(6) or "") + " " + (m.group(7) or "")
            if re.search(r"announcement|publication|this", rest, re.I):
                base = published
            elif re.search(r"each|every|weekly|daily|period ends|round", rest, re.I) and not re.search(r"promotion|campaign|event|activity", rest, re.I):
                continue  # регулярні щотижневі виплати не показуємо як одну подію
            else:
                base = end
            if base:
                out.append((kind, base + delta, True))
    # залишаємо найпізнішу подію кожного виду (зазвичай це головна виплата)
    best = {}
    for k, dt, approx in out:
        if k not in best or dt > best[k][0]:
            best[k] = (dt, approx)
    return [(k, v[0], v[1]) for k, v in best.items()]

# ---------- Дохідність (APR/APY) для Earn / стейкінгу ----------

RE_PCT = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,2})?)\s?%")
RE_APR = re.compile(r"\b(APR|APY)\b", re.I)
PCT_SKIP = re.compile(r"fee|discount|cashback|cash back|rebate|commission|off\b|bonus share|probability|ratio|"
                      r"tax|slippage|liquidat|margin|leverage|price|drop|chance", re.I)


def extract_apr(title: str, text: str):
    """Дохідність: {'min','max','kind','why','lines'} або None."""
    text = text or ""
    lines = [l.strip() for l in text.split("\n") if l.strip()][:500]
    vals, ctx, kind = [], [], None

    def take(line, weight_ok=True):
        nonlocal kind
        if PCT_SKIP.search(line) and not RE_APR.search(line):
            return
        for m in RE_PCT.finditer(line):
            v = float(m.group(1))
            if 0.1 <= v <= 500:
                vals.append(v)
        k = RE_APR.search(line)
        if k:
            kind = kind or k.group(1).upper()

    if RE_APR.search(title) and RE_PCT.search(title):
        take(title)
    for i, line in enumerate(lines):
        if RE_APR.search(line):
            if RE_PCT.search(line):
                take(line)
                if len(ctx) < 4 and len(line) < 220:
                    ctx.append(line)
            elif len(line) < 60:  # заголовок колонки таблиці: дивимося наступні рядки
                for nxt in lines[i + 1:i + 30]:
                    if len(nxt) < 30 and RE_PCT.search(nxt):
                        take(nxt)
                    elif len(nxt) > 120:
                        break
    if not vals:
        return None
    lo, hi = min(vals), max(vals)
    t = (title + " " + text[:4000]).lower()
    why = []
    if re.search(r"tier|threshold|subscription amount|up to [\d,]+ (usdt|usdc)|first [\d,]+|amount", t):
        why.append("залежить від суми внеску: підвищений відсоток діє лише на певну суму")
    if re.search(r"new users?|newcomer", t):
        why.append("підвищений відсоток для нових користувачів")
    if re.search(r"locked (products?|savings|staking|earn)|\b\d+[- ]day (locked|term|product)", t):
        why.append("залежить від строку блокування")
    if re.search(r"variable|real-time|floating|estimated", t):
        why.append("частина ставки плаваюча і може змінюватись")
    if re.search(r"net deposit", t):
        why.append("потрібен чистий депозит на біржу")
    return {"min": lo, "max": hi, "kind": kind or "APR", "why": why[:3], "lines": ctx}


def fmt_apr(a) -> str | None:
    if not a:
        return None
    f = lambda v: (f"{v:.2f}".rstrip("0").rstrip("."))
    if abs(a["max"] - a["min"]) < 0.01:
        return f"{f(a['max'])}% {a['kind']}"
    return f"від {f(a['min'])} до {f(a['max'])}% {a['kind']}"

# ---------- Чи підходить акція для ворку (фарм/абуз) ----------

WORK_HIDE = re.compile(
    r"\bvip\b|affiliate|merchant|\bcard\b|creator|streamer|insights|ambassador|institution|kol\b|"
    r"market maker|\bbroker\b|partner program|product officer|community program|careers?|webinar|livestream|"
    r"\bp2p\b|wealth radar|strategy series|invite friends|referral|refer a friend", re.I)
WORK_CORE = re.compile(
    r"candy ?bomb|airdrop|hodler|launchpool|launchpad|megadrop|poolx|jumpstart|listing campaign|giveaway|"
    r"\bclaim\b|word of the day|quiz|learn (&|and) earn|\bquest\b|\btasks?\b|lucky draw|mystery box|red packet|"
    r"new users?|newcomer|alpha|trade to (share|win|earn)|onchain trading challenge|booster|"
    r"voucher|check-?in|spin|\bdraw\b", re.I)
BIG_TOURNAMENT = re.compile(r"wsot|championship|cfd|world series|\bleague\b|team (up|trading)|vip|institution", re.I)


def work_level(item: dict) -> str:
    """'core' — для ворку (показуємо за замовчуванням), 'extra' — другорядне, 'hide' — непотрібне."""
    title = item.get("title", "")
    kind = item.get("type")
    geo = (item.get("geo") or {}).get("ua")
    if geo == "no" or kind in ("cashback", "referral") or WORK_HIDE.search(title):
        return "hide"
    if item.get("community"):
        return "core"
    if kind == "rewards":
        return "core"
    if kind == "competition" and BIG_TOURNAMENT.search(title):
        return "extra"
    if kind == "earn":
        apr = item.get("apr") or {}
        newbie = re.search(r"new users?|newcomer|journey|welcome", title, re.I)
        return "core" if newbie and (apr.get("max", 0) >= 10 or not apr) else "extra"
    if kind in ("airdrop", "quiz", "newuser") or WORK_CORE.search(title):
        return "core"
    if kind == "competition":
        return "core"
    return "extra"


# ---- «Без вкладень»: акції, де не треба вносити власні гроші
PAY_RX = re.compile(r"\btrad(e|es|ing)\b|deposit|\bstak(e|ing)\b|subscri|\bhold(ing|ers?)?\b|hodler|volume|launchpool|launchpad|megadrop|poolx|"
                    r"savings|futures|copy|\bspot\b|\bbuy\b|purchase|convert|\block|swap|bridge|\bmint|\bearn\b|invest|\bapr\b|\bapy\b|"
                    r"loan|margin|inflow|top.?up|\bcard\b|candy ?bomb|\bvip\b|jumpstart|trade to|net (buy|deposit)|\bp2p\b|"
                    r"booster|alpha points|listing campaign|fiat|leaderboard|tournament|competition|challenge|prize pool", re.I)
FREE_RX = re.compile(r"quiz|word of the day|learn (&|and) earn|giveaway|lucky draw|red packet|check-?in|mystery box|\bspin\b|social|"
                     r"follow|retweet|repost|survey|feedback|\bama\b|free|no deposit|sign.?up|register|\bkyc\b|verif|meme|"
                     r"writ(e|ing)|answer|puzzle|guess|predict|vote|community|telegram|quest|badge|\bpoap\b|share (and|&) win|"
                     r"comment|like|invite|welcome gift|newcomer gift", re.I)
FREE_TEXT_RX = re.compile(r"no deposit (is )?required|without (any |making a )?deposit|free to (join|participate)|no (trading|purchase) (is )?required", re.I)


def no_deposit(title: str, text: str, kind: str) -> bool:
    """Чи можна взяти участь без власних грошей (евристика)."""
    if kind in ("earn", "competition", "cashback", "referral", "rewards"):
        return False
    if re.search(r"invite|referr|refer a friend", title, re.I):
        return False
    if PAY_RX.search(title):
        return False
    if kind == "quiz" or FREE_RX.search(title):
        return True
    return bool(FREE_TEXT_RX.search(text or ""))


# ---- кількість переможців
_N = r"(\d{1,3}(?:,\d{3})+|\d+)"
WIN_RX = re.compile(r"(?:\btop|\bfirst|randomly (?:selected|chosen|drawn|pick(?:ed)?)|\blucky|\bup to|\btotal of)\s+" + _N +
                    r"\s+(?:eligible\s+|qualified\s+|valid\s+|new\s+|verified\s+|lucky\s+|qualifying\s+)?(?:users?|participants?|winners?|traders?|kols?|creators?|referrers?|people|entries|accounts)\b", re.I)
WIN_RX2 = re.compile(_N + r"\s+(?:lucky\s+)?winners\b", re.I)
SHARE_RX = re.compile(r"\btrade to share\b|equal(?:ly)? share|(?:shared?|split|distributed)\s+(?:equally\s+|proportionally\s+|pro.?rata\s+)?among\s+all|among all (?:eligible|qualified)|pro.?rata|proportional(?:ly)? to", re.I)


def extract_winners(text: str) -> dict | None:
    """{'n': макс. кількість переможців, 'single': чи одна цифра (тоді можна рахувати на одного), 'share': пул ділять між усіма}"""
    t = text or ""
    nums = []
    for m in list(WIN_RX.finditer(t)) + list(WIN_RX2.finditer(t)):
        n = int(m.group(1).replace(",", ""))
        if 2 <= n <= 2_000_000 and not (2000 <= n <= 2100 and "," not in m.group(1)):
            nums.append(n)
    share = bool(SHARE_RX.search(t))
    if not nums:
        return {"n": None, "single": False, "share": True} if share else None
    return {"n": max(nums), "single": len(set(nums)) == 1, "share": share}


# ---- профіт на одного учасника (у доларах/стейблах)
_AMT = r"(?:\$\s?(\d[\d,]*(?:\.\d+)?)|(\d[\d,]*(?:\.\d+)?)\s?(?:USDT|USDC|FDUSD|USD1|USDG|USD)\b)"
PER_RX = [
    re.compile(_AMT + r"[^.\n]{0,40}?\b(?:each|per (?:user|winner|person|participant|account|eligible user))", re.I),
    re.compile(r"\b(?:each|per) (?:user|winner|participant|eligible user)s?[^.\n]{0,30}?" + _AMT, re.I),
    re.compile(r"(?:receive|get|win|earn|claim|share of)\s+(?:up to\s+)?(?:a\s+)?" + _AMT + r"[^.\n]{0,25}?(?:voucher|reward|bonus|token voucher|trial fund)", re.I),
]
UPTO_TITLE = re.compile(r"(?:earn|get|win|receive|claim|enjoy)\s+up to\s+" + _AMT, re.I)


def _amt_num(m):
    v = m.group(1) or m.group(2)
    try:
        return float(v.replace(",", ""))
    except Exception:
        return None


def extract_per_user(title: str, text: str) -> dict | None:
    vals, caps = [], []
    t = text or ""
    for rx in PER_RX:
        for m in rx.finditer(t):
            v = _amt_num(m)
            if not v or not 0.1 <= v <= 100000:
                continue
            ctx = t[max(0, m.start() - 60):m.start() + 10].lower()
            (caps if re.search(r"max(imum)?|cap(ped)?|limit|up to|not exceed|at most", ctx) else vals).append(v)
    hi_t = None
    m = UPTO_TITLE.search(title or "")
    if m and not re.search(r"\bshare\b|prize pool|pool", title, re.I):
        hi_t = _amt_num(m)
    if not vals and not hi_t:
        return {"lo": None, "hi": None, "cap": max(caps)} if caps else None
    lo = min(vals) if vals else None
    hi = max(vals + ([hi_t] if hi_t else [])) if (vals or hi_t) else None
    if lo and hi and hi / lo > 2000:  # явно різні речі (наприклад, пул і мінімальна угода)
        lo = None
    if hi_t and not vals:
        lo = None
    return {"lo": lo, "hi": hi, "cap": max(caps) if caps else None}


# ---- мінімальне вкладення: скільки своїх грошей треба, щоб узяти участь (у $, лише стейблкоїни)
_AMT = r"(?:\$\s?(?P<a1>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)|(?P<a2>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s?(?:USDT|USDC|FDUSD|USD|U\b|\$))"
_LEAD = r"(?:at least|a minimum of|minimum(?: of)?|min\.?|no less than|≥|>=|more than|over|of|cumulative(?:ly)?|total(?: of)?|)\s*"
MINCOST_DEP = re.compile(r"(?:net |cumulative |first[- ]time |single )?(?:deposit|top[- ]?up|stake|staking|subscribe|subscription|hold|holding|purchase|buy|invest|lock|commit|convert)\w*"
                         r"(?:\s+\w+){0,4}?\s+" + _LEAD + _AMT, re.I)
MINCOST_VOL = re.compile(r"(?:(?P<fut>futures|perpetual|contract|derivatives?)\s+)?trad(?:e|ing)(?:\s+volume)?(?:\s+\w+){0,4}?\s+" + _LEAD + _AMT +
                         r"(?:\s+(?:or more|in|of|worth))?(?:\s+(?:\w+\s+)?(?P<fut2>futures|perpetual|contract|derivatives?))?", re.I)
MINCOST_VOL3 = re.compile(_LEAD.replace(r"|)\s*", r")\s*") + _AMT + r"\s+(?:in|of)\s+(?:cumulative\s+|total\s+)?(?P<fut>futures |perpetual |contract )?(?:spot\s+)?trading volume", re.I)
MINCOST_VOL2 = re.compile(r"(?P<fut>futures |perpetual |contract )?trading volume (?:of |reaches |reaching |≥ ?|>= ?)?" + _AMT, re.I)


def _usd(m):
    v = m.group("a1") or m.group("a2")
    try:
        return float(v.replace(",", ""))
    except (TypeError, ValueError):
        return None


def extract_min_cost(title: str, text: str) -> dict | None:
    """Найменша сума своїх грошей для участі: {'usd': число, 'by': 'deposit'|'volume'}.
    Для обсягу торгівлі: спот ≈ сама сума, ф'ючерси ≈ сума / 20 (з плечем потрібна лише маржа)."""
    t = f"{title}\n{(text or '')[:6000]}"
    best = None
    for m in MINCOST_DEP.finditer(t):
        v = _usd(m)
        if v and 1 <= v <= 1_000_000 and not (2000 <= v <= 2100 and "," not in (m.group("a1") or m.group("a2"))):
            ctx = t[max(0, m.start() - 15):m.end()].lower()
            if re.search(r"reward|prize|pool|\bwin|airdrop|bonus of|voucher|share|get up to|receive", ctx):
                continue
            if best is None or v < best["usd"]:
                best = {"usd": v, "by": "deposit"}
    for rx in (MINCOST_VOL, MINCOST_VOL2, MINCOST_VOL3):
        for m in rx.finditer(t):
            v = _usd(m)
            if not v or not (1 <= v <= 10_000_000) or (2000 <= v <= 2100 and "," not in (m.group("a1") or m.group("a2"))):
                continue
            fut = bool(m.groupdict().get("fut") or m.groupdict().get("fut2"))
            cost = round(v / 20, 2) if fut else v
            if best is None or cost < best["usd"]:
                best = {"usd": cost, "by": "volume_fut" if fut else "volume"}
    return best
