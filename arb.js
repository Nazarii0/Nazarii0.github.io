/* Сторінка «Вилки»: живі дані з власного сервера (папка scanner/). Адреса сервера в data/arb.json */
(() => {
  const feed = document.getElementById("arbFeed");
  if (!feed) return;
  const upd = document.getElementById("arbUpdated");
  const esc = s => String(s ?? "").replace(/[&<>"']/g, m => "&#" + m.charCodeAt(0) + ";");
  const n2 = v => v.toLocaleString("uk-UA", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).replace("-", "−");
  const money = v => v.toLocaleString("uk-UA", { maximumFractionDigits: v % 1 ? 2 : 0 });
  const when = new Intl.DateTimeFormat("uk-UA", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const MARKET = { result: "Результат", total: "Тотал", hcap: "Фора" };
  const KEY = "arb-settings";
  const st = { live: false, sport: "all", min: 0, bank: 1000, step: 1, off: [], odd: false, sound: false };
  try { Object.assign(st, JSON.parse(localStorage.getItem(KEY)) || {}); } catch { /* налаштувань ще немає */ }
  if (!Array.isArray(st.off)) st.off = [];
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch { /* приватний режим */ } };

  let api = "", data = null, got = 0, shift = 0, es = null, poll = null, held = false, last = "", heard = null, ctx = null;
  const open = new Set();            // матчі, де розгорнуто всі варіанти

  /* Комісія контори: net це коефіцієнт після неї. */
  const net = (l, odds) => 1 + (odds - 1) * (l.odds > 1 ? (l.net - 1) / (l.odds - 1) : 1);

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

  /* Один матч = одна картка з найкращою вилкою, решта варіантів ховається під кнопкою. */
  function groups(xs) {
    const m = new Map();
    for (const a of xs) m.has(a.match) ? m.get(a.match).push(a) : m.set(a.match, [a]);
    return [...m.values()];
  }

  function card(a, more = 0, isOpen = false) {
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
      <div class="ar-act"><button data-calc="${esc(a.id)}">Калькулятор</button>${more ? `<button data-more="${esc(a.match)}">${isOpen ? "Сховати інші варіанти" : `Ще варіантів на цей матч: ${more}`}</button>` : ""}</div>
    </article>`;
  }

  function controls() {
    feed.innerHTML = `${data.demo ? `<div class="ar-demo"><b>Навчальні дані.</b> Матчі й коефіцієнти вигадані, ставити за ними не можна.</div>` : ""}
      <div class="ar-bar">
        <label class="ar-bank">Мій банк, ₴<input id="arBank" type="number" inputmode="decimal" min="1" step="100" value="${st.bank}"></label>
        ${data.live ? `<div class="ar-tabs"><button data-live="0"></button><button data-live="1"></button></div>` : ""}
        <div class="ar-chips" id="arSports"></div></div>
      <details class="ar-more"><summary>Налаштування <span id="arBooksN"></span></summary>
        <p class="ar-lbl">Контори, де в мене є рахунок</p><div id="arBooks"></div>
        <div class="ar-set">
          <label>Прибуток від, %<input id="arMin" type="number" inputmode="decimal" min="0" step="0.5" value="${st.min}"></label>
          <label>Округляти ставки<select id="arStep">${[[0, "Ні"], [1, "до 1 ₴"], [5, "до 5 ₴"], [10, "до 10 ₴"], [50, "до 50 ₴"]].map(([v, t]) => `<option value="${v}"${v === st.step ? " selected" : ""}>${t}</option>`).join("")}</select></label>
          <label class="ar-check"><input id="arSound" type="checkbox"${st.sound ? " checked" : ""}>Звук, коли зʼявилась вилка</label>
          <label class="ar-check"><input id="arOdd" type="checkbox"${st.odd ? " checked" : ""}>Показувати підозрілі</label>
        </div></details>
      <div id="arList" class="ar-list"></div>
      <p class="fine ar-fine">Перед ставкою завжди звір коефіцієнт, матч і правила в обох конторах. Коефіцієнти змінюються за секунди, а контора може обмежити ліміт або скасувати ставку. Грай відповідально, 21+.</p>`;
    last = "";
  }

  const put = (el, h) => { if (el.dataset.h !== h) { el.innerHTML = h; el.dataset.h = h; } };

  /* Звук лише для матчів, яких щойно не було. Перше завантаження мовчить. */
  function ring(gs) {
    const now = new Set(gs.map(g => g[0].match));
    if (st.sound && heard && [...now].some(m => !heard.has(m))) beep();
    heard = now;
  }
  function beep() {
    try {
      ctx = ctx || new AudioContext();
      ctx.resume();
      [880, 1175].forEach((f, i) => {
        const o = ctx.createOscillator(), g = ctx.createGain(), t = ctx.currentTime + i * .16;
        o.frequency.value = f;
        g.gain.setValueAtTime(.15, t); g.gain.exponentialRampToValueAtTime(.001, t + .15);
        o.connect(g).connect(ctx.destination); o.start(t); o.stop(t + .16);
      });
    } catch { /* браузер без звуку */ }
  }

  /* Калькулятор: коефіцієнт змінився або одну ставку вже зроблено. Дані вилки тут заморожені. */
  const dlg = document.createElement("dialog");
  dlg.className = "ar-dlg";
  feed.after(dlg);
  let calc = null;
  function openCalc(a) {
    calc = a.legs.map(l => ({ ...l, now: l.odds, fixed: null }));
    dlg.innerHTML = `<form method="dialog"><button class="ar-x" aria-label="Закрити">✕</button></form>
      <h3>${esc(a.home)} – ${esc(a.away)}</h3>
      <p>Коефіцієнт змінився? Впиши новий. Уже поставив в одній конторі? Впиши туди свою суму, решту перерахую.</p>
      ${calc.map((l, i) => `<div class="ar-row"><div><b>${esc(l.book)}</b><small>${esc(l.label)}</small></div>
        <label>Коефіцієнт<input data-odds="${i}" type="number" inputmode="decimal" min="1.01" step="0.01" value="${l.odds}"></label>
        <label>Ставка, ₴<input data-stake="${i}" type="number" inputmode="decimal" min="0" step="any"></label></div>`).join("")}
      <div class="ar-sum" id="arSum"></div>`;
    recalc();
    dlg.showModal();
  }
  function recalc() {
    const nets = calc.map(l => net(l, l.now)), ok = nets.every(x => x > 1);
    const inv = nets.reduce((s, x) => s + 1 / x, 0);
    const done = calc.map((l, i) => l.fixed === null ? null : l.fixed * nets[i]).filter(x => x !== null);
    const target = done.length ? Math.min(...done) : st.bank / inv;
    const bets = calc.map((l, i) => {
      if (l.fixed !== null) return l.fixed;
      const x = target / nets[i];
      return st.step ? Math.max(st.step, Math.round(x / st.step) * st.step) : Math.round(x * 100) / 100;
    });
    calc.forEach((l, i) => {
      const el = dlg.querySelector(`[data-stake="${i}"]`);
      el.classList.toggle("fixed", l.fixed !== null);
      if (l.fixed === null) el.value = ok ? bets[i] : "";
    });
    const total = bets.reduce((s, x) => s + x, 0), win = Math.min(...bets.map((x, i) => x * nets[i])) - total;
    dlg.querySelector("#arSum").innerHTML = !ok || !(total > 0) ? "Впиши коефіцієнти більші за 1." :
      `<span>Усього ставок <b>${money(Math.round(total * 100) / 100)} ₴</b></span>
       <span>За найгіршого результату <b class="${win < 0 ? "bad" : "good"}">${win < 0 ? "−" : "+"}${money(Math.abs(Math.round(win * 100) / 100))} ₴ (${n2(win / total * 100)}%)</b></span>`;
  }
  dlg.addEventListener("input", e => {
    const v = parseFloat(e.target.value), d = e.target.dataset;
    if (d.odds) calc[d.odds].now = v || 0;
    else if (d.stake) calc[d.stake].fixed = v >= 0 ? v : null;       // порожнє поле = знову рахую сам
    recalc();
  });
  dlg.addEventListener("click", e => { if (e.target === dlg) dlg.close(); });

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
    if (!data.live) st.live = false;
    const books = data.stats.books;
    /* Фільтр спорту потрібен, лише коли є з чого вибирати. */
    const have = Object.keys(data.sports).filter(k => k === st.sport || data.arbs.some(a => a.sport === k && a.live === st.live));
    put($("arSports"), have.length > 1 || st.sport !== "all" ? ["all", ...have].map(k => `<button data-sport="${k}" class="${k === st.sport ? "on" : ""}">${k === "all" ? "Усі" : esc(data.sports[k])}</button>`).join("") : "");
    $("arBooksN").textContent = `· контор ${books.filter(b => !st.off.includes(b)).length} з ${books.length}`;
    put($("arBooks"), books.map(b => `<button data-book="${esc(b)}" class="${st.off.includes(b) ? "" : "on"}">${esc(b)}</button>`).join("") || "Поки жодна контора не відповіла.");
    let html;
    if (stale()) html = `<div class="ar-empty"><b>Немає звʼязку із сервером</b><p>Старі вилки сховано, щоб ти не поставив за неактуальним коефіцієнтом. Пробую підключитись знову.</p></div>`;
    else {
      const gs = groups(visible());
      ring(gs);
      const down = data.sources.filter(x => !x.ok).map(x => x.name);
      const near = data.near.filter(a => a.live === st.live && !a.legs.some(l => st.off.includes(l.book)));
      html = (down.length ? `<p class="ar-down">Не відповідають: ${esc(down.join(", "))}. Вилок із ними зараз не буде.</p>` : "") +
        (gs.map(g => {
          const on = open.has(g[0].match);
          return card(g[0], g.length - 1, on) + (on ? g.slice(1).map(a => card(a)).join("") : "");
        }).join("") || `<div class="ar-empty"><b>Зараз вилок немає</b><p>Перевіряю ${data.stats.matched} спільних матчів у ${books.length} конторах. Щойно вилка зʼявиться, вона буде тут.</p>
          ${near.length ? `<div class="ar-near"><span>Найближче до вилки</span>${near.map(a => `<p><b>${n2(a.profit)}%</b> ${esc(a.home)} – ${esc(a.away)} <small>${esc([...new Set(a.legs.map(l => l.book))].join(" + "))}</small></p>`).join("")}</div>` : ""}</div>`);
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

  // Зі звуком слухаємо сервер і тоді, коли вкладка згорнута.
  const active = () => location.hash === "#arb" && (!document.hidden || st.sound);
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
    if (b.dataset.calc) { const a = data.arbs.find(x => x.id === b.dataset.calc); return a && openCalc(a); }
    if (b.dataset.more) { const m = b.dataset.more; open.has(m) ? open.delete(m) : open.add(m); held = false; return render(); }
    if (b.dataset.live) st.live = b.dataset.live === "1";
    else if (b.dataset.sport) st.sport = b.dataset.sport;
    else if (b.dataset.book) st.off = st.off.includes(b.dataset.book) ? st.off.filter(x => x !== b.dataset.book) : [...st.off, b.dataset.book];
    held = false; heard = null; save(); render();
  });
  feed.addEventListener("input", e => {
    const v = parseFloat(e.target.value);
    if (e.target.id === "arBank" && v > 0) st.bank = v;
    else if (e.target.id === "arMin") st.min = v > 0 ? v : 0;
    else if (e.target.id === "arStep") st.step = v;
    else if (e.target.id === "arOdd") st.odd = e.target.checked;
    else if (e.target.id === "arSound") { st.sound = e.target.checked; if (st.sound) beep(); }
    else return;
    if (e.target.id !== "arSound") heard = null;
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
