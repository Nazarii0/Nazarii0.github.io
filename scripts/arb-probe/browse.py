"""Відкриває спортивні сторінки українських БК як звичайний відвідувач і показує, звідки сторінка бере коефіцієнти."""
import sys, time
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
SITES = {"betking": ["https://betking.com.ua/", "https://betking.com.ua/sports/"], "ggbet": ["https://ggbet.ua/", "https://ggbet.ua/sports"],
         "vbet": ["https://www.vbet.ua/", "https://www.vbet.ua/uk/sports/pre-match/event-view"], "beton": ["https://beton.ua/", "https://beton.ua/sport"]}
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(locale="uk-UA"); seen = set()
    def resp(r):
        ct = r.headers.get("content-type", ""); s = urlsplit(r.url); k = (s.netloc, s.path)
        if "json" not in ct or k in seen or len(seen) > 70: return
        seen.add(k)
        try: body = r.text()
        except Exception: body = ""
        print(f"JSON {r.status} {r.request.method} {len(body)}b {s.netloc}{s.path} ?{s.query[:120]} :: {body[:220]!r}", flush=True)
    def ws(w):
        n = [0]; print("WS", w.url[:150], flush=True)
        def fr(d, x):
            n[0] += 1
            if n[0] <= 10: print("  ", d, len(x), repr(x[:330]), flush=True)
        w.on("framesent", lambda x: fr(">", x)); w.on("framereceived", lambda x: fr("<", x))
    pg.on("response", resp); pg.on("websocket", ws)
    for u in SITES[sys.argv[1]]:
        try:
            r = pg.goto(u, wait_until="domcontentloaded", timeout=30000); time.sleep(12)
            print("PAGE", r.status, u, "->", pg.url, "|", pg.title(), "|", pg.inner_text("body")[:400].replace("\n", " / "), "| frames", [f.url[:120] for f in pg.frames][1:6], flush=True)
        except Exception as e: print("PAGE ERR", u, str(e)[:200], flush=True)
