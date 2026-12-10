"""Трекер ставок Earn/стейкінгу на біржах для топових монет.

Беремо лише публічні дані, які біржі самі показують на своїх сторінках Earn:
  Binance  — Simple Earn (гнучкі й фіксовані продукти, стейкінг ETH/SOL), з бонусними рівнями;
  OKX      — Simple Earn (ставка позики для гнучкого) та On-chain Earn (стейкінг);
  Bitget   — Savings (гнучкі й фіксовані);
  KuCoin   — Simple Earn / Staking (включно з акціями для нових користувачів).
Складні продукти (Dual, Range Bound, Shark Fin, з плечем) не беремо: це не стейкінг.
Результат: data/staking.json.
"""
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone

UTC = timezone.utc
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "staking.json")
COINS = ["USDT", "USDC", "BTC", "ETH", "SOL", "BNB"]
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36",
      "Accept": "application/json", "clienttype": "web", "lang": "en"}
LINKS = {
    "Binance": "https://www.binance.com/uk-UA/earn/simple-earn",
    "OKX": "https://www.okx.com/uk/earn/simple-earn",
    "Bitget": "https://www.bitget.com/uk/earning/savings",
    "KuCoin": "https://www.kucoin.com/uk/earn",
}
# розумна межа: вище цього лише короткі акції-приманки на мізерну суму, їх показуємо окремо як «для нових»
SANE_APR = 60.0


def get(url, data=None, tries=3):
    body = json.dumps(data).encode() if data is not None else None
    hdr = dict(UA, **({"Content-Type": "application/json"} if body else {}))
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=hdr), timeout=25) as r:
                return json.loads(r.read().decode("utf-8", "ignore"))
        except Exception:  # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep(2 + i * 3)


def num(x, default=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def amt(x):
    v = num(x)
    if v >= 1e6:
        return f"{v / 1e6:g} млн"
    if v >= 1000:
        return f"{v:,.0f}".replace(",", " ")
    return f"{v:g}"


def offer(ex, coin, apr, days=0, kind=None, base=None, note=None, newbie=False, min_amt=None, cap=None):
    return dict(exchange=ex, coin=coin, apr=round(apr, 2), days=int(days or 0),
                kind=kind or ("flex" if not days else "locked"),
                base=round(base, 2) if base is not None and abs(base - apr) > 0.005 else None,
                note=note, newbie=bool(newbie), min=min_amt, cap=cap, url=LINKS[ex])


# ---------------------------------------------------------------- Binance
def binance():
    out = []
    for page in range(1, 6):
        d = get("https://www.binance.com/bapi/earn/v1/friendly/finance-earn/simple/product/simpleEarnProducts"
                f"?pageIndex={page}&pageSize=100&includeEthStaking=true&includeSolStaking=true")
        lst = (d.get("data") or {}).get("list") or []
        for a in lst:
            coin = a.get("asset")
            if coin not in COINS:
                continue
            for p in a.get("productDetailList") or []:
                if p.get("status") not in (None, "ENABLE", "PURCHASING") or p.get("sellOut"):
                    continue
                apy = num(p.get("apy")) * 100
                if apy <= 0:
                    continue
                days = int(num(p.get("duration")))
                ptype = (p.get("productType") or "").upper()
                market = num(p.get("marketApr")) * 100 if p.get("marketApr") else None
                note, cap = None, None
                tiers = p.get("apyTierOption") or []
                if tiers and market is not None and apy - market > 0.01:
                    t = max(tiers, key=lambda t: num(t.get("ratio")))
                    cap = num(t.get("endAmount")) or None
                    note = f"{apy:.2f}% на перші {amt(cap)} {coin}, далі {market:.2f}%" if cap else None
                kind = "staking" if "STAKING" in ptype or coin in ("SOL",) and "SOL" in ptype else None
                o = offer("Binance", coin, apy, days, kind=kind, base=market, note=note,
                          min_amt=num(p.get("minPurchaseAmount")) or None, cap=cap)
                if p.get("activityType") and p.get("activityType") != "NORMAL":
                    o["newbie"] = "NEW" in p["activityType"].upper()
                out.append(o)
        if len(lst) < 100:
            break
    return out


# ---------------------------------------------------------------- OKX
def okx():
    out = []
    d = get("https://www.okx.com/api/v5/finance/savings/lending-rate-summary")
    for r in d.get("data") or []:
        if r.get("ccy") in COINS and num(r.get("estRate")) > 0:
            out.append(offer("OKX", r["ccy"], num(r["estRate"]) * 100, 0,
                             note="Ставка змінюється щогодини залежно від попиту на позики"))
    try:
        d = get("https://www.okx.com/priapi/v1/earn/onchain-earn/all-products?limit=100")
        for p in ((d.get("data") or {}).get("all") or []):
            coin = ((p.get("investCurrency") or {}).get("currencyName") or "").upper()
            if coin not in COINS or not p.get("subscribable"):
                continue
            vals = [num(v) for v in (((p.get("rate") or {}).get("rate") or {}).get("value") or [])]
            if not vals or max(vals) <= 0:
                continue
            term = str(p.get("term") or "")
            days = int(num(re.sub(r"\D", "", term))) if term and term.lower() != "flexible" else 0
            proto = (p.get("protocol") or {}).get("name") or ""
            out.append(offer("OKX", coin, max(vals), days, kind="staking",
                             note=f"Стейкінг у мережі {proto}" + (f", виведення до {p['redeemDays']} дн." if p.get("redeemDays") else "") if proto else None,
                             min_amt=num(p.get("minStakingAmount")) or None))
    except Exception as e:  # noqa: BLE001
        print("[warn] OKX on-chain:", e)
    return out


# ---------------------------------------------------------------- Bitget
def bitget():
    out = []
    d = get("https://www.bitget.com/v1/finance/savings/product/list", {"pageNo": 1, "pageSize": 100})
    for c in d.get("data") or []:
        coin = c.get("coinName")
        if coin not in COINS:
            continue
        for bl in c.get("bizLineProductList") or []:
            for p in bl.get("productList") or []:
                if p.get("status") not in (2, None) or not p.get("visibleApy", True) or p.get("conditionType"):
                    continue
                apy = num(p.get("maxApy"))
                if apy <= 0:
                    continue
                days = int(num(p.get("period"))) if p.get("periodType") == 2 else 0
                tiers = sorted(p.get("apyList") or [], key=lambda t: num(t.get("apy")), reverse=True)
                note, cap = None, None
                if len(tiers) > 1:
                    cap = num(tiers[0].get("maxStepValue")) or None
                    note = f"{apy:.2f}% до {amt(cap)} {coin}, далі {num(tiers[-1].get('apy')):.2f}%"
                    base = num(tiers[-1].get("apy"))
                else:
                    base = None
                    cap = num(tiers[0].get("maxStepValue")) if tiers else None
                out.append(offer("Bitget", coin, apy, days, base=base, note=note,
                                 newbie=bool(p.get("activities")) and apy > SANE_APR, cap=cap))
    return out


# ---------------------------------------------------------------- KuCoin
KU_SKIP = re.compile(r"DUAL|RANGE|SHARK|SNOWBALL|LEVER|TREND|BOOST|ACCUMUL|DCA", re.I)


def kucoin():
    out = []
    d = get("https://www.kucoin.com/_pxapi/pool-staking/v3/products/search?keyword=&lang=en_US")
    for c in ((d.get("data") or {}).get("products") or []):
        coin = c.get("currency")
        if coin not in COINS:
            continue
        for p in c.get("products") or []:
            cat = f"{p.get('category')} {p.get('category_text')}"
            if KU_SKIP.search(cat) or p.get("status") not in ("ONGOING", None) or p.get("max_leverage") not in (None, "0", "0.00"):
                continue
            apr = num(p.get("max_apr") or p.get("apr"))
            if apr <= 0:
                continue
            newbie = "NEWBIE" in (p.get("tags") or [])
            kind = "staking" if "STAK" in cat.upper() else None
            note = "Лише для нових користувачів, сума обмежена" if newbie else None
            if num(p.get("min_apr")) and num(p.get("min_apr")) < apr - 0.01 and not newbie:
                note = f"Від {num(p['min_apr']):.2f}% до {apr:.2f}% залежно від суми"
            out.append(offer("KuCoin", coin, apr, int(num(p.get("duration"))), kind=kind, note=note, newbie=newbie))
    return out


SOURCES = {"Binance": binance, "OKX": okx, "Bitget": bitget, "KuCoin": kucoin}


def best_per_kind(offers):
    """Від однієї біржі лишаємо найкращу пропозицію кожного типу і терміну, щоб не було повторів."""
    keep = {}
    for o in offers:
        k = (o["exchange"], o["coin"], o["kind"] if o["kind"] != "locked" else "locked", o["days"], o["newbie"])
        if k not in keep or o["apr"] > keep[k]["apr"]:
            keep[k] = o
    return list(keep.values())


def main():
    now = datetime.now(UTC)
    prev = {}
    try:
        with open(OUT, encoding="utf-8") as f:
            prev = json.load(f)
    except Exception:  # noqa: BLE001
        pass
    offers, status = [], {}
    for name, fn in SOURCES.items():
        try:
            got = fn()
            offers += got
            status[name] = {"ok": True, "count": len(got)}
            print(f"[ok]   {name}: {len(got)} пропозицій")
        except Exception as e:  # noqa: BLE001
            print(f"[fail] {name}: {e}")
            status[name] = {"ok": False, "error": str(e)[:160]}
            offers += [o for o in prev.get("offers", []) if o["exchange"] == name]  # беремо останні відомі
    offers = best_per_kind(offers)
    for o in offers:
        if o["apr"] > SANE_APR:
            o["newbie"] = True
    offers.sort(key=lambda o: (COINS.index(o["coin"]), -o["apr"]))
    data = {"generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "coins": COINS, "sources": status, "offers": offers}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"Збережено {len(offers)} пропозицій")
    return 0 if any(s["ok"] for s in status.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
