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
  const st = { live: false, sport: "all", min: 0, bank: 1000, step: 1, off: [], odd: false, sound: false, hours: 0, fit: false, hide: {}, bets: [], tg: { id: "", min: 1, sports: [], live: false, repeat: 60 } };
  const HOURS = [[0, "Будь-коли"], [1, "до 1 години"], [6, "до 6 годин"], [24, "до доби"]];
  const REPEAT = [[15, "раз на 15 хв"], [60, "раз на годину"], [360, "раз на 6 годин"], [1440, "раз на добу"]];
  const options = (xs, now) => xs.map(([v, t]) => `<option value="${v}"${v === now ? " selected" : ""}>${t}</option>`).join("");
  try { const { tg, ...old } = JSON.parse(localStorage.getItem(KEY)) || {}; Object.assign(st, old); Object.assign(st.tg, tg); } catch { /* налаштувань ще немає */ }
  if (!Array.isArray(st.off)) st.off = [];
  if (!Array.isArray(st.bets)) st.bets = [];
  for (const k in st.hide) if (st.hide[k] < Date.now() / 1000 - 21600) delete st.hide[k];     // матч давно минув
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

  const gameKey = a => [a.home, a.away, a.start].join("|");
  const soon = a => !st.hours || a.live || a.start - Date.now() / 1000 - shift <= st.hours * 3600;
  const fits = a => { const top = st.fit ? maxBank(a) : 0; return !top || top >= st.bank; };
  const visible = () => data.arbs.filter(a => !st.hide[gameKey(a)] && soon(a) && fits(a) && a.live === st.live && (st.sport === "all" || a.sport === st.sport) &&
    a.profit >= st.min && (st.odd || !a.suspicious) && !a.legs.some(l => st.off.includes(l.book)));

  /* Один матч = одна картка з найкращою вилкою, решта варіантів ховається під кнопкою. */
  function groups(xs) {
    const m = new Map();
    for (const a of xs) m.has(a.match) ? m.get(a.match).push(a) : m.set(a.match, [a]);
    return [...m.values()];
  }

  /* Ліміт знаємо лише від бірж: це сума, яка стоїть за цим коефіцієнтом. Решта контор показує його в купоні після входу. */
  const uah = l => l.limit * (data.rates?.[l.cur] || 0);
  const limitTxt = l => !l.limit ? "невідома, дивись у купоні" :
    `${money(Math.floor(l.limit))} ${esc(l.cur)}${uah(l) ? ` ≈ ${money(Math.floor(uah(l)))} ₴` : ""}`;
  /* Найбільший банк, за якого кожна ставка вміщається у відомий ліміт. */
  function maxBank(a) {
    const inv = a.legs.reduce((s, l) => s + 1 / l.net, 0), caps = a.legs.filter(uah).map(l => uah(l) * l.net * inv);
    return caps.length ? Math.floor(Math.min(...caps)) : 0;
  }

  function card(a, more = 0, isOpen = false) {
    const s = split(a);
    const legs = a.legs.map((l, i) => `<div class="ar-leg">
      <span class="ar-bk"><b>${esc(l.book)}</b><small>перевірено <i data-ts="${l.ts}">${ageTxt(age(l.ts))}</i> тому</small>${l.since && age(l.since) >= 60 ? `<small>без змін <i data-ts="${l.since}">${ageTxt(age(l.since))}</i></small>` : ""}</span>
      <span class="ar-pick">${esc(l.label)}<small>Макс. ставка: ${limitTxt(l)}</small></span>
      <span class="ar-odds">${n2(l.odds)}</span>
      <span class="ar-bet"><small>Постав</small><b>${money(Math.round(s.bets[i] * 100) / 100)} ₴</b></span>
      <span class="ar-back"><small>Повернеться</small>${money(Math.round(s.back[i] * 100) / 100)} ₴</span>
      ${l.url ? `<a class="ar-go" href="${esc(l.url)}" target="_blank" rel="noopener nofollow">Відкрити</a>` : `<span></span>`}
    </div>`).join("");
    const top = maxBank(a);
    return `<article class="ar-card${a.suspicious ? " odd" : ""}">
      <div class="ar-top"><div><h3>${esc(a.home)} – ${esc(a.away)}</h3>
        <p>${a.live ? `<em class="ar-live">LIVE</em>` : esc(when.format(a.start * 1000))} · ${esc(data.sports[a.sport] || a.sport)} · ${esc(a.league)}</p>
        <p>${MARKET[a.market] || ""}, ${a.scope === "reg" ? "основний час" : "увесь матч"} · знайдено <i data-ts="${a.seen}">${ageTxt(age(a.seen))}</i> тому</p></div>
        <div class="ar-profit"><b>${n2(a.profit)}%</b><span class="${s.win < 0 ? "bad" : ""}">${s.win < 0 ? "−" : "+"}${money(Math.abs(Math.round(s.win * 100) / 100))} ₴</span><small>з ${money(Math.round(s.total * 100) / 100)} ₴</small></div></div>
      <div class="ar-legs">${legs}</div>
      ${s.win < 0 ? `<p class="ar-note bad">Через округлення ставок вилка стає збитковою. Збільш банк або вимкни округлення.</p>` : ""}
      ${top ? `<p class="ar-note${st.bank > top ? " bad" : ""}">Максимум на всю вилку: ${money(top)} ₴${a.legs.every(l => l.limit) ? "" : ", а контора без відомого ліміту може дозволити менше"}.${st.bank > top ? " Твій банк більший: зменш його, інакше всю суму не приймуть." : ""}</p>` : ""}
      ${a.notes.map(x => `<p class="ar-note">${esc(x)}</p>`).join("")}
      <div class="ar-act"><button data-calc="${esc(a.id)}">Калькулятор</button><button data-hide="${esc(a.id)}">Сховати матч</button>${more ? `<button data-more="${esc(a.match)}">${isOpen ? "Сховати інші варіанти" : `Ще варіантів на цей матч: ${more}`}</button>` : ""}</div>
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
          <label>Округляти ставки<select id="arStep">${options([[0, "Ні"], [1, "до 1 ₴"], [5, "до 5 ₴"], [10, "до 10 ₴"], [50, "до 50 ₴"]], st.step)}</select></label>
          <label>Час до матчу<select id="arHours">${options(HOURS, st.hours)}</select></label>
          <label class="ar-check"><input id="arSound" type="checkbox"${st.sound ? " checked" : ""}>Звук, коли зʼявилась вилка</label>
          <label class="ar-check"><input id="arFit" type="checkbox"${st.fit ? " checked" : ""}>Ховати, якщо ліміт менший за мій банк</label>
          <label class="ar-check"><input id="arOdd" type="checkbox"${st.odd ? " checked" : ""}>Показувати підозрілі</label>
        </div><button class="ar-link" id="arUnhide" hidden></button></details>
      ${data.bot ? `<details class="ar-more" id="arTg"><summary>Сповіщення в Telegram <span id="arTgN"></span></summary>
        <p class="ar-lbl">Бот напише, щойно зʼявиться вилка за цими фільтрами. Банк, контори, час до матчу й ліміт беру з налаштувань вище. Скільки можна було заробити, покаже команда /stats у боті.</p>
        <div class="ar-set"><label>Писати про вилки від, %<input id="tgMin" type="number" inputmode="decimal" min="0" step="0.5" value="${st.tg.min}"></label>
          <label>Про той самий матч<select id="tgRepeat">${options(REPEAT, st.tg.repeat)}</select></label>
          ${data.live ? `<label class="ar-check"><input id="tgLive" type="checkbox"${st.tg.live ? " checked" : ""}>Лайв теж</label>` : ""}</div>
        <p class="ar-lbl">Спорт</p><div class="ar-pills" id="tgSports"></div>
        <div class="ar-act" id="tgAct"></div></details>` : ""}
      <details class="ar-more" id="arBets"${st.bets.length ? "" : " hidden"}><summary>Мої ставки <span id="arBetsN"></span></summary><div class="ar-act" id="arBetsSum"></div><div id="arBetsList"></div>
        <p class="ar-lbl">Журнал зберігається лише в цьому браузері. Прибуток пораховано за найгіршим результатом.</p></details>
      <details class="ar-more"><summary>Як користуватись</summary><ol class="ar-how">
        <li>У «Налаштуваннях» залиш лише контори, де в тебе є рахунок і гроші. У кожній вимкни автоматичне прийняття зміненого коефіцієнта.</li>
        <li>Відкрий обидві контори і звір команди, дату, ставку й коефіцієнти. У купоні має бути лише одна подія.</li>
        <li>Спершу став у звичайній конторі й подивись, яку суму та коефіцієнт вона справді прийняла. Одразу після цього став на біржі чи в другій конторі.</li>
        <li>Прийняли менше або за іншим коефіцієнтом? Впиши це в «Калькулятор», він перерахує другу ставку.</li>
        <li>Друга ставка не пройшла? Не чекай кращого коефіцієнта: закрий її за поточною ціною або в іншій конторі. Малий мінус кращий за голу ставку.</li>
        <li>Перші 5–10 вилок роби на малі суми й записуй у «Мої ставки». Контори з часом зменшують ліміти тим, хто грає лише вилки.</li>
        <li>Фразу відновлення криптогаманця не давай нікому й ніде не вводь.</li></ol></details>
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
    calc.game = `${a.home} – ${a.away}`;
    dlg.innerHTML = `<form method="dialog"><button class="ar-x" aria-label="Закрити">✕</button></form>
      <h3>${esc(a.home)} – ${esc(a.away)}</h3>
      <p>Коефіцієнт змінився? Впиши новий. Уже поставив в одній конторі? Впиши туди свою суму, решту перерахую.</p>
      ${calc.map((l, i) => `<div class="ar-row"><div><b>${esc(l.book)}</b><small>${esc(l.label)}</small><small>Макс. ставка: ${limitTxt(l)}</small></div>
        <label>Коефіцієнт<input data-odds="${i}" type="number" inputmode="decimal" min="1.01" step="0.01" value="${l.odds}"></label>
        <label>Ставка, ₴<input data-stake="${i}" type="number" inputmode="decimal" min="0" step="any"></label></div>`).join("")}
      <div class="ar-sum" id="arSum"></div>
      <div class="ar-act"><button id="arNote">Записати в «Мої ставки»</button></div>`;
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
    calc.result = ok && total > 0 ? { bets, total, win } : null;
    dlg.querySelector("#arNote").disabled = !calc.result;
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
  dlg.addEventListener("click", e => { 
    if (e.target === dlg) return dlg.close();
    if (e.target.id !== "arNote" || !calc.result) return;
    const r = calc.result, cents = x => Math.round(x * 100) / 100;
    st.bets.unshift({ t: Date.now(), game: calc.game, total: cents(r.total), win: cents(r.win),
      legs: calc.map((l, i) => `${l.book}: ${l.label}, ${n2(l.now)} × ${money(cents(r.bets[i]))} ₴`) });
    st.bets.length = Math.min(st.bets.length, 500);
    save(); journal(); dlg.close();
  });

  const signed = v => `${v < 0 ? "−" : "+"}${money(Math.abs(Math.round(v * 100) / 100))} ₴`;
  function journal() {
    const box = document.getElementById("arBets");
    if (!box) return;
    box.hidden = !st.bets.length;
    document.getElementById("arBetsN").textContent = `· ${st.bets.length} · ${signed(st.bets.reduce((s, b) => s + b.win, 0))}`;
    const sum = days => signed(st.bets.filter(b => Date.now() - b.t < days * 864e5).reduce((s, b) => s + b.win, 0));
    document.getElementById("arBetsSum").innerHTML = `<small>7 днів: <b>${sum(7)}</b></small><small>30 днів: <b>${sum(30)}</b></small><button data-csv="1">Завантажити таблицю</button>`;
    document.getElementById("arBetsList").innerHTML = st.bets.map(b => `<div class="ar-betrow"><div><b>${esc(b.game)}</b>
      <small>${esc(when.format(b.t))} · разом ${money(b.total)} ₴</small>${b.legs.map(l => `<small>${esc(l)}</small>`).join("")}</div>
      <b class="${b.win < 0 ? "bad" : "good"}">${signed(b.win)}</b><button class="ar-x" data-del="${b.t}" aria-label="Видалити запис">✕</button></div>`).join("");
  }

  /* Таблиця для Excel. Текст, що починається зі знака формули, екрануємо. */
  function csv() {
    const cell = v => `"${(typeof v === "string" && /^[=+\-@]/.test(v) ? "'" + v : String(v).replace(".", typeof v === "number" ? "," : ".")).replace(/"/g, '""')}"`;
    const rows = [["Дата", "Матч", "Ставки", "Разом, ₴", "Прибуток, ₴"], ...st.bets.map(b => [new Date(b.t).toLocaleString("uk-UA"), b.game, b.legs.join("; "), b.total, b.win])];
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob(["\ufeff" + rows.map(r => r.map(cell).join(";")).join("\r\n")], { type: "text/csv" }));
    a.download = "moi-stavky.csv"; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }

  /* Telegram: код знає лише цей браузер і бот, за ним сервер впізнає, чиї фільтри змінювати. */
  let linked = false, tgTimer = null, tgTries = 0, tgErr = "";
  const tgSet = () => ({ min: st.tg.min, sports: st.tg.sports, live: st.tg.live, repeat: st.tg.repeat, hours: st.hours, fit: st.fit, off: st.off, bank: st.bank });
  const tgCall = body => fetch(api + "/api/telegram", { method: "POST", body: JSON.stringify({ id: st.tg.id, ...body }) })
    .then(r => r.ok ? r.json() : Promise.reject()).then(r => { linked = r.linked; tgErr = ""; return r; });
  function tgPush() {
    if (!linked) return;
    clearTimeout(tgTimer);
    tgTimer = setTimeout(() => tgCall({ set: tgSet() }).catch(() => { tgErr = "Не вдалося зберегти фільтри, спробуй ще раз."; }).then(tgDraw), 600);
  }
  /* Людина натиснула «Старт» у Telegram: чекаємо, поки бот це побачить, і передаємо фільтри. */
  function tgWait() {
    clearTimeout(tgTimer);
    if (linked || tgTries-- <= 0) return;
    tgTimer = setTimeout(() => tgCall({ set: tgSet() }).catch(() => {}).then(() => { tgDraw(); tgWait(); }), 3000);
  }
  function tgDraw() {
    if (!document.getElementById("arTg")) return;
    const $ = id => document.getElementById(id);
    $("arTgN").textContent = linked ? `· увімкнено, від ${String(st.tg.min).replace(".", ",")}%` : "· вимкнено";
    put($("tgSports"), `<button data-tgs="" class="${st.tg.sports.length ? "" : "on"}">Усі</button>` + Object.entries(data.sports)
      .map(([k, v]) => `<button data-tgs="${k}" class="${st.tg.sports.includes(k) ? "on" : ""}">${esc(v)}</button>`).join(""));
    put($("tgAct"), (linked ? `<button data-tgoff="1">Вимкнути сповіщення</button>` :
      `<a class="ar-go" id="tgGo" href="https://t.me/${esc(data.bot)}?start=${st.tg.id}" target="_blank" rel="noopener">Підключити Telegram</a><small>Відкриється бот. Натисни в ньому «Старт» і повертайся сюди.</small>`) +
      (tgErr ? `<small class="bad">${esc(tgErr)}</small>` : ""));
  }
  function tgStart() {
    if (!/^[\w-]{20,64}$/.test(st.tg.id || "")) {
      st.tg.id = [...crypto.getRandomValues(new Uint8Array(16))].map(x => x.toString(16).padStart(2, "0")).join("");
      save();
    } else tgCall({}).then(r => { if (r.linked) { Object.assign(st.tg, { min: r.set.min, sports: r.set.sports, live: r.set.live, repeat: r.set.repeat || 60 }); save(); $min(); } tgDraw(); }).catch(() => {});
    tgDraw();
  }
  const $min = () => { const a = document.getElementById("tgMin"), b = document.getElementById("tgLive"); if (a) a.value = st.tg.min; if (b) b.checked = st.tg.live; const c = document.getElementById("tgRepeat"); if (c) c.value = st.tg.repeat; };

  function render() {
    if (held) return;
    if (!document.getElementById("arList") || !!data.bot !== !!document.getElementById("arTg")) { controls(); journal(); if (data.bot) tgStart(); }
    const $ = id => document.getElementById(id);
    const count = live => data.arbs.filter(a => a.live === live && !st.hide[gameKey(a)] && soon(a) && fits(a) && (st.odd || !a.suspicious)).length;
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
    const hid = Object.keys(st.hide).length;
    $("arUnhide").hidden = !hid;
    $("arUnhide").textContent = `Повернути сховані матчі: ${hid}`;
    let html;
    if (stale()) html = `<div class="ar-empty"><b>Немає звʼязку із сервером</b><p>Старі вилки сховано, щоб ти не поставив за неактуальним коефіцієнтом. Пробую підключитись знову.</p></div>`;
    else {
      const gs = groups(visible());
      ring(gs);
      /* Контору, яка на цьому сервері ще жодного разу не відповіла, відвідувачу не показуємо. */
      const down = data.sources.filter(x => !x.ok && x.updated).map(x => x.name);
      const near = data.near.filter(a => soon(a) && a.live === st.live && !a.legs.some(l => st.off.includes(l.book)));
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
    if (b.id === "arUnhide") st.hide = {};
    else if (b.dataset.hide) { const a = data.arbs.find(x => x.id === b.dataset.hide); if (a) st.hide[gameKey(a)] = a.start; }
    else if (b.dataset.del) { st.bets = st.bets.filter(x => x.t !== +b.dataset.del); save(); return journal(); }
    else if (b.dataset.csv) return csv();
    else if (b.dataset.tgoff) return void tgCall({ stop: true }).catch(() => { tgErr = "Сервер не відповів, спробуй ще раз."; }).then(tgDraw);
    else if ("tgs" in b.dataset) {
      const k = b.dataset.tgs, on = st.tg.sports;
      st.tg.sports = !k ? [] : on.includes(k) ? on.filter(x => x !== k) : [...on, k];
      save(); tgDraw(); return tgPush();
    } else if (b.dataset.live) st.live = b.dataset.live === "1";
    else if (b.dataset.sport) st.sport = b.dataset.sport;
    else if (b.dataset.book) st.off = st.off.includes(b.dataset.book) ? st.off.filter(x => x !== b.dataset.book) : [...st.off, b.dataset.book];
    held = false; heard = null; save(); render();
    if (b.dataset.book) tgPush();
  });
  feed.addEventListener("click", e => { if (e.target.id === "tgGo") { tgTries = 60; tgWait(); } });
  feed.addEventListener("input", e => {
    const v = parseFloat(e.target.value);
    if (e.target.id === "arBank" && v > 0) st.bank = v;
    else if (e.target.id === "arMin") st.min = v > 0 ? v : 0;
    else if (e.target.id === "arStep") st.step = v;
    else if (e.target.id === "arOdd") st.odd = e.target.checked;
    else if (e.target.id === "tgMin") st.tg.min = v >= 0 ? Math.min(v, 100) : 1;
    else if (e.target.id === "arHours") st.hours = v;
    else if (e.target.id === "arFit") st.fit = e.target.checked;
    else if (e.target.id === "tgRepeat") st.tg.repeat = v;
    else if (e.target.id === "tgLive") st.tg.live = e.target.checked;
    else if (e.target.id === "arSound") { st.sound = e.target.checked; if (st.sound) beep(); }
    else return;
    if (e.target.id !== "arSound") heard = null;
    save(); render();
    if (["arBank", "arHours", "arFit", "tgMin", "tgLive", "tgRepeat"].includes(e.target.id)) { tgDraw(); tgPush(); }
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
