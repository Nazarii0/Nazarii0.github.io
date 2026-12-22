/* Сторінка «Вилки»: живі дані з власного сервера (папка scanner/). Адреса сервера в data/arb.json */
(() => {
  const feed = document.getElementById("arbFeed");
  if (!feed) return;
  const upd = document.getElementById("arbUpdated");
  const esc = s => String(s ?? "").replace(/[&<>"']/g, m => "&#" + m.charCodeAt(0) + ";");
  const n2 = v => v.toLocaleString("uk-UA", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const money = v => v.toLocaleString("uk-UA", { maximumFractionDigits: v % 1 ? 2 : 0 });
  const when = new Intl.DateTimeFormat("uk-UA", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const MARKET = { result: "Результат", total: "Тотал", hcap: "Фора" };
  const KEY = "arb-settings";
  const st = { live: false, sport: "all", min: 0, bank: 1000, step: 1, off: [], odd: false };
  try { Object.assign(st, JSON.parse(localStorage.getItem(KEY)) || {}); } catch { /* налаштувань ще немає */ }
  if (!Array.isArray(st.off)) st.off = [];
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch { /* приватний режим */ } };

  let api = "", data = null, got = 0, shift = 0, es = null, poll = null, held = false, last = "";

  /* Суми ставок. Після округлення прибуток рахуємо заново, за найгіршим результатом. */
  function split(a) {
    const inv = a.legs.reduce((s, l) => s + 1 / l.net, 0);
    const bets = a.legs.map(l => {
      const x = st.bank / l.net / inv;
      return st.step ? Math.max(st.step, Math.round(x / st.step) * st.step) : x;
    });
    const total = bets.reduce((s, x) => s + x, 0);
    const back = a.legs.map((l, i) => bets[i] * l.net);
    return { bets, total, back, win: Math.min(...back) - total };
  }

  const age = ts => Math.max(0, Math.round(Date.now() / 1000 + shift - ts));
  const ageTxt = s => s < 60 ? `${s} с` : s < 3600 ? `${Math.floor(s / 60)} хв` : `${Math.floor(s / 3600)} год`;
  const stale = () => !data || Date.now() - got > 15000;

  const visible = () => data.arbs.filter(a => a.live === st.live && (st.sport === "all" || a.sport === st.sport) &&
    a.profit >= st.min && (st.odd || !a.suspicious) && !a.legs.some(l => st.off.includes(l.book)));

  function card(a) {
    const s = split(a);
    const legs = a.legs.map((l, i) => `<div class="ar-leg">
      <span class="ar-bk"><b>${esc(l.book)}</b><small>дані <i data-ts="${l.ts}">${ageTxt(age(l.ts))}</i> тому</small></span>
      <span class="ar-pick">${esc(l.label)}</span>
      <span class="ar-odds">${n2(l.odds)}${l.limit ? `<small>до ${money(Math.floor(l.limit))} ${esc(l.cur)}</small>` : ""}</span>
      <span class="ar-bet"><small>Постав</small><b>${money(Math.round(s.bets[i] * 100) / 100)} ₴</b></span>
      <span class="ar-back"><small>Повернеться</small>${money(Math.round(s.back[i] * 100) / 100)} ₴</span>
      ${l.url ? `<a class="ar-go" href="${esc(l.url)}" target="_blank" rel="noopener nofollow">Відкрити</a>` : `<span></span>`}
    </div>`).join("");
    return `<article class="ar-card${a.suspicious ? " odd" : ""}">
      <div class="ar-top"><div><h3>${esc(a.home)} – ${esc(a.away)}</h3>
        <p>${a.live ? `<em class="ar-live">LIVE</em>` : esc(when.format(a.start * 1000))} · ${esc(data.sports[a.sport] || a.sport)} · ${esc(a.league)}</p>
        <p>${MARKET[a.market] || ""}, ${a.scope === "reg" ? "основний час" : "увесь матч"} · знайдено <i data-ts="${a.seen}">${ageTxt(age(a.seen))}</i> тому</p></div>
        <div class="ar-profit"><b>${n2(a.profit)}%</b><span class="${s.win < 0 ? "bad" : ""}">${s.win < 0 ? "−" : "+"}${money(Math.abs(Math.round(s.win * 100) / 100))} ₴</span><small>з ${money(Math.round(s.total * 100) / 100)} ₴</small></div></div>
      <div class="ar-legs">${legs}</div>
      ${s.win < 0 ? `<p class="ar-note bad">Через округлення ставок вилка стає збитковою. Збільш банк або вимкни округлення.</p>` : ""}
      ${a.notes.map(x => `<p class="ar-note">${esc(x)}</p>`).join("")}
    </article>`;
  }

  function controls() {
    const sports = Object.entries(data.sports);
    feed.innerHTML = `${data.demo ? `<div class="ar-demo"><b>Навчальні дані.</b> Матчі й коефіцієнти вигадані, ставити за ними не можна.</div>` : ""}
      <div class="ar-bar"><div class="ar-tabs"><button data-live="0"></button><button data-live="1"></button></div>
        <div class="ar-chips">${[["all", "Усі"], ...sports].map(([k, v]) => `<button data-sport="${k}">${esc(v)}</button>`).join("")}</div></div>
      <div class="ar-set">
        <label>Мій банк, ₴<input id="arBank" type="number" inputmode="decimal" min="1" step="100" value="${st.bank}"></label>
        <label>Округляти ставки<select id="arStep">${[[0, "Ні"], [1, "до 1 ₴"], [5, "до 5 ₴"], [10, "до 10 ₴"], [50, "до 50 ₴"]].map(([v, t]) => `<option value="${v}"${v === st.step ? " selected" : ""}>${t}</option>`).join("")}</select></label>
        <label>Прибуток від, %<input id="arMin" type="number" inputmode="decimal" min="0" step="0.5" value="${st.min}"></label>
        <label class="ar-check"><input id="arOdd" type="checkbox"${st.odd ? " checked" : ""}>Показувати підозрілі</label>
      </div>
      <details class="ar-books"><summary>Мої букмекери <span id="arBooksN"></span></summary><div id="arBooks"></div></details>
      <div id="arList" class="ar-list"></div>
      <p class="fine ar-fine">Перед ставкою завжди звір коефіцієнт, матч і правила в обох конторах. Коефіцієнти змінюються за секунди, а контора може обмежити ліміт або скасувати ставку. Грай відповідально, 21+.</p>`;
    last = "";
  }

  function render() {
    if (held) return;
    if (!document.getElementById("arList")) controls();
    const $ = id => document.getElementById(id);
    const count = live => data.arbs.filter(a => a.live === live && (st.odd || !a.suspicious)).length;
    feed.querySelectorAll("[data-live]").forEach(b => {
      const live = b.dataset.live === "1";
      b.textContent = `${live ? "Лайв" : "Прематч"} ${stale() ? "" : count(live)}`;
      b.classList.toggle("on", live === st.live);
    });
    feed.querySelectorAll("[data-sport]").forEach(b => b.classList.toggle("on", b.dataset.sport === st.sport));
    const books = data.stats.books;
    $("arBooksN").textContent = `${books.filter(b => !st.off.includes(b)).length} з ${books.length}`;
    const bh = books.map(b => `<button data-book="${esc(b)}" class="${st.off.includes(b) ? "" : "on"}">${esc(b)}</button>`).join("") || "Поки жодної контори не підключено.";
    if ($("arBooks").innerHTML !== bh && $("arBooks").dataset.h !== bh) { $("arBooks").innerHTML = bh; $("arBooks").dataset.h = bh; }
    let html;
    if (stale()) html = `<div class="ar-empty"><b>Немає звʼязку із сервером</b><p>Старі вилки сховано, щоб ти не поставив за неактуальним коефіцієнтом. Пробую підключитись знову.</p></div>`;
    else {
      const xs = visible();
      html = xs.map(card).join("") || `<div class="ar-empty"><b>Зараз вилок немає</b><p>Перевіряю ${data.stats.matched} спільних матчів у ${books.length} конторах. Щойно вилка зʼявиться, вона буде тут.</p></div>`;
    }
    if (html !== last) { $("arList").innerHTML = html; last = html; }
    if (upd) upd.textContent = stale() ? "Сервер не відповідає" : `Оновлено ${ageTxt(Math.round((Date.now() - got) / 1000))} тому`;
  }

  function take(text) {
    try { data = JSON.parse(text); } catch { return; }
    got = Date.now();
    shift = data.now - got / 1000;
    render();
  }

  const active = () => location.hash === "#arb" && !document.hidden;
  const pull = () => fetch(api + "/api/arbs", { cache: "no-store" }).then(r => r.ok ? r.text() : Promise.reject()).then(take).catch(() => {});

  /* Зʼєднання тримаємо лише тоді, коли сторінку «Вилки» справді дивляться. */
  function sync() {
    if (!api) return;
    if (!active()) { es?.close(); es = null; clearInterval(poll); poll = null; return; }
    if (es) return;
    es = new EventSource(api + "/api/stream");
    es.onmessage = e => take(e.data);
    es.onerror = () => { if (es?.readyState === 2) { es = null; setTimeout(sync, 4000); } };
    pull();
    poll = poll || setInterval(() => { if (Date.now() - got > 8000) pull(); }, 5000);
  }

  feed.addEventListener("click", e => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.live) st.live = b.dataset.live === "1";
    else if (b.dataset.sport) st.sport = b.dataset.sport;
    else if (b.dataset.book) st.off = st.off.includes(b.dataset.book) ? st.off.filter(x => x !== b.dataset.book) : [...st.off, b.dataset.book];
    save(); render();
  });
  feed.addEventListener("input", e => {
    const v = parseFloat(e.target.value);
    if (e.target.id === "arBank" && v > 0) st.bank = v;
    else if (e.target.id === "arMin") st.min = v > 0 ? v : 0;
    else if (e.target.id === "arStep") st.step = v;
    else if (e.target.id === "arOdd") st.odd = e.target.checked;
    else return;
    save(); render();
  });
  /* Не перемальовуємо картки, поки палець на кнопці: інакше натискання губиться. */
  feed.addEventListener("pointerdown", () => { held = true; });
  for (const t of ["pointerup", "pointercancel"]) addEventListener(t, () => setTimeout(() => { held = false; }, 50));

  setInterval(() => {
    if (!data || !active()) return;
    if (stale()) return render();
    feed.querySelectorAll("[data-ts]").forEach(i => { i.textContent = ageTxt(age(+i.dataset.ts)); });
    if (upd) upd.textContent = `Оновлено ${ageTxt(Math.round((Date.now() - got) / 1000))} тому`;
  }, 1000);

  const wait = (h, p) => { feed.innerHTML = `<div class="ar-empty"><b>${h}</b><p>${p}</p></div>`; };
  wait("Завантажую вилки…", "Підключаюсь до сервера.");
  fetch("data/arb.json", { cache: "no-store" }).then(r => r.json()).then(c => {
    api = String(c.api || "").replace(/\/+$/, "");
    if (!api) return wait("Скоро тут будуть вилки", "Сканер готовий, лишилось підключити сервер.");
    addEventListener("hashchange", sync);
    document.addEventListener("visibilitychange", sync);
    setTimeout(() => { if (!data && active()) wait("Немає звʼязку із сервером", "Пробую підключитись знову."); }, 12000);
    sync();
  }).catch(() => wait("Не вдалося завантажити", "Онови сторінку трохи згодом."));
})();
