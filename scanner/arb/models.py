"""Спільний формат даних: кожне джерело перетворює свої відповіді саме на ці обʼєкти."""
from __future__ import annotations

from dataclasses import dataclass, field

# Види спорту, які вміє сканер. Значення: чи буває нічия в основний час.
SPORTS = {
    "football": "Футбол", "basketball": "Баскетбол", "tennis": "Теніс",
    "hockey": "Хокей", "baseball": "Бейсбол", "esports": "Кіберспорт",
    "amfootball": "Амер. футбол",
}

# Період, на який приймається ставка. Різні періоди НІКОЛИ не змішуються в одній вилці:
# «перемога в основний час» і «перемога з овертаймом» це різні ставки.
REG = "reg"      # основний час
FULL = "full"    # увесь матч (з овертаймом, якщо він буває)

# Ринки
RESULT = "result"   # результати: H, D, A і подвійні шанси HD, DA, HA
TOTAL = "total"     # over / under
HCAP = "hcap"       # фора, лінія завжди від імені господарів: home / away


@dataclass(slots=True)
class Quote:
    """Один коефіцієнт в одній конторі."""
    book: str
    market: str
    scope: str
    outcome: str
    odds: float                      # десятковий, як його показує контора
    ts: float                        # коли коефіцієнт востаннє підтверджено (unix)
    line: float | None = None
    max_stake: float | None = None   # скільки можна поставити за цією ціною
    currency: str = ""
    commission: float = 0.0          # комісія біржі з виграшу, частка
    url: str = ""
    since: float = 0.0               # відколи коефіцієнт не змінювався
    void: float | None = None        # біржа прогнозів: скільки заплатить за частку (0, 0.5 або 1), якщо матч скасують

    @property
    def net(self) -> float:
        """Коефіцієнт після комісії. Саме за ним рахується вилка."""
        return 1 + (self.odds - 1) * (1 - self.commission)


@dataclass(slots=True)
class Event:
    """Матч у тому вигляді, як його бачить одне джерело."""
    source: str
    id: str
    sport: str
    league: str
    home: str
    away: str
    start: float
    live: bool = False
    quotes: list[Quote] = field(default_factory=list)


@dataclass(slots=True)
class Leg:
    quote: Quote
    label: str
    share: float     # частка банку на це плече


@dataclass(slots=True)
class Arb:
    id: str
    match_id: str
    sport: str
    league: str
    home: str
    away: str
    start: float
    live: bool
    market: str
    scope: str
    profit: float                    # гарантований прибуток, % (якщо ніхто не поверне ставку)
    legs: list[Leg]
    notes: list[str]
    suspicious: bool = False
    max_total: float | None = None
    first_seen: float = 0.0
