"""Дати акцій Binance, які існують лише як сторінки /activity/... (без анонсу).

Сторінки рендеряться через JavaScript, тому відкриваємо їх headless-браузером (Playwright)
і беремо період «2026/11/05 08:00 – 2026/12/04 23:59» та заголовок. Результат: data/activity-dates.json.
Запуск: `render_activity.py --need` → код 0, якщо є нові сторінки без дат (тоді варто ставити браузер).
"""
import asyncio, json, os, re, sys
from datetime import datetime, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA = os.path.join(ROOT, "data", "promos.json")
OUT = os.path.join(ROOT, "data", "activity-dates.json")


def load(p, d):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def todo():
    known = load(OUT, {})
    items = load(DATA, {}).get("items", [])
    return [it["activity_slug"] for it in items if it.get("activity_slug") and it["activity_slug"] not in known]


async def render(slugs):
    from playwright.async_api import async_playwright
    known = load(OUT, {})
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(locale="en-US", timezone_id="UTC")
        for slug in slugs:
            pg = await ctx.new_page()
            try:
                await pg.goto(f"https://www.binance.com/en/activity/{slug}", wait_until="networkidle", timeout=60000)
                await pg.wait_for_timeout(3000)
                txt = re.sub(r"\s+", " ", await pg.inner_text("body"))
                m = re.search(r"(\d{4}/\d{2}/\d{2} \d{2}:\d{2})\s*[–-]\s*(\d{4}/\d{2}/\d{2} \d{2}:\d{2})", txt)
                rec = {"checked": datetime.now(timezone.utc).isoformat(timespec="minutes"), "title": (await pg.title())[:160]}
                if m:
                    f = lambda s: datetime.strptime(s, "%Y/%m/%d %H:%M").strftime("%Y-%m-%dT%H:%M:%SZ")
                    rec["start"], rec["end"] = f(m.group(1)), f(m.group(2))
                known[slug] = rec
                print("сторінка", slug, rec)
            except Exception as e:
                print("не вдалося", slug, e)
            await pg.close()
        await b.close()
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(known, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    need = todo()
    if "--need" in sys.argv:
        print("нових сторінок без дат:", len(need))
        sys.exit(0 if need else 1)
    if need:
        asyncio.run(render(need[:15]))
