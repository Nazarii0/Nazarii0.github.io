/* Сторінка «Промки»: завантажує data/promos.json (оновлює GitHub Actions щогодини) і малює картки з фільтрами. */
(() => {
  const root = document.getElementById("promoFeed");
  if (!root) return;

  const EXC = {
    Binance: { c: "#f0b90b", fg: "#17141f" }, OKX: { c: "#f5f6f8", fg: "#000" },
    Bybit: { c: "#17141f", fg: "#f7a600" }, Bitget: { c: "#00c4c4", fg: "#fff" },
    KuCoin: { c: "#23af91", fg: "#fff" }, Gate: { c: "#2354e6", fg: "#fff" },
    BingX: { c: "#2a54ff", fg: "#fff" }, WhiteBIT: { c: "#e9e9ef", fg: "#111" },
  };
  const ORDER = ["Binance", "OKX", "Bybit", "Bitget", "WhiteBIT", "KuCoin", "Gate", "BingX"];
  const TYPES = {
    competition: ["Торговий турнір", "#ffd630", "🏆"], airdrop: ["Аірдроп / клейм", "#d4ff2a", "🎁"],
    rewards: ["Нагороди нараховано", "#38d6ff", "💸"], earn: ["Earn / стейкінг", "#b69cff", "📈"],
    quiz: ["Квіз / завдання", "#ff9f43", "🧩"], newuser: ["Для нових", "#ff6bcb", "✨"],
    referral: ["Запроси друга", "#4ade80", "🤝"], cashback: ["Кешбек / знижка", "#2dd4bf", "💳"],
    other: ["Акція", "#9aa0ad", "📣"],
  };
  const PAGE = 24;
  const st = { exOpen: false, ex: new Set(), type: new Set(), sort: "new", q: "", ua: false, free: false, low: false, comm: false, all: false, shown: PAGE, data: null };
  const UA = {
    yes: ["ok", "UA ✓", "Україна підходить"], partial: ["ok", "UA ✓", "Україна підходить"],
    likely: ["ok", "UA ✓", "Україна підходить"], unknown: ["mid", "UA ?", "Україна: не вказано"],
    no: ["bad", "UA ✗", "Україна не підходить"],
  };

  const LOW_MAX = 110;
  const lowEntry = it => !it.free && it.min_cost && it.min_cost.usd > 0 && it.min_cost.usd <= LOW_MAX;
  const lowTitle = it => it.min_cost.by === "deposit" ? `Мінімальний депозит або сума участі: $${it.min_cost.usd}`
    : it.min_cost.by === "volume_fut" ? `Потрібен обсяг ф'ючерсної торгівлі; з плечем для цього вистачить приблизно $${Math.ceil(it.min_cost.usd)} маржі`
    : `Мінімальний обсяг торгівлі: $${it.min_cost.usd}`;
  const esc = s => String(s ?? "").replace(/[&<>"']/g, m => "&#" + m.charCodeAt(0) + ";");
  const fmt = new Intl.DateTimeFormat("uk-UA", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const fmtDay = new Intl.DateTimeFormat("uk-UA", { day: "numeric", month: "short" });
  const $ = s => root.querySelector(s);

  const left = iso => {
    const ms = new Date(iso) - Date.now();
    if (ms <= 0) return "завершено";
    const h = Math.floor(ms / 36e5), d = Math.floor(h / 24);
    if (h < 1) return "менше години";
    if (d < 1) return `${h} год`;
    if (d < 7) return `${d} дн ${h % 24} год`;
    return `${d} дн`;
  };
  const logo = ex => {
    const e = EXC[ex] || { c: "#333", fg: "#fff" };
    return `<span class="logo" style="background:${e.c};color:${e.fg}">${esc(ex[0])}</span>`;
  };

  root.innerHTML = `
    <div class="pr-bar">
      <div class="pr-row pr-main">
        <div class="pr-exw"><button class="chip pr-exbtn" id="prExBtn" aria-haspopup="true" aria-expanded="false"></button><div class="pr-expop" id="prEx" hidden></div></div>
        <span class="pr-sep" aria-hidden="true"></span>
        <div class="pr-row scroll" id="prType"></div>
        <div class="pr-tools">
          <input id="prQ" type="search" placeholder="Пошук акції" autocomplete="off" aria-label="Пошук акції">
          <select id="prSort" aria-label="Сортування">
            <option value="new">Спершу нові</option>
            <option value="deadline">Скоро дедлайн</option>
            <option value="prize">Призовий фонд</option>
          </select>
        </div>
      </div>
      <div class="pr-row pr-special">
        <div class="pr-row pr-flags">
          <button class="chip" id="prComm" aria-pressed="false" title="Розіграші, конкурси й квізи, які біржі проводять у своїх Telegram-спільнотах">🔥 Гівевеї спільнот</button>
          <button class="chip" id="prFree" aria-pressed="false" title="Лише акції, де не треба вносити свої гроші: квізи, завдання, безкоштовні клейми, розіграші">🆓 Без вкладень</button>
          <button class="chip" id="prLow" aria-pressed="false" title="Акції, де для участі треба вкласти або проторгувати не більше $110 своїх грошей">💵 До $110</button>
          <button class="chip" id="prAll" aria-pressed="false">Показати все</button>
          <button class="chip" id="prUa" aria-pressed="false" title="Показати лише акції, де Україна підходить">🇺🇦 Тільки для України</button>
        </div>

      </div>
    </div>
    <div class="pr-grid" id="prGrid">${'<div class="sk"></div>'.repeat(6)}</div>
    <button class="pill ghost pr-more" id="prMore" hidden>Показати ще</button>
    <div class="pr-src" id="prSrc"></div>`;

  const prizeValue = (p, usd) => {
    if (usd) return usd;
    if (!p) return 0;
    const m = p.match(/([\d\s.]+)\s*(млн)?/);
    if (!m) return 0;
    let v = parseFloat(m[1].replace(/\s/g, "")) * (m[2] ? 1e6 : 1);
    if (!/\$|USDT|USDC|USD/.test(p)) v /= 1000; // токени важко порівняти: ставимо нижче за стейбли
    return v;
  };

  const base = () => st.all ? st.data.items : st.data.items.filter(it => !it.work || it.work === "core");
  const filtered = () => {
    const q = st.q.trim().toLowerCase();
    let a = base().filter(it =>
      (!st.ex.size || st.ex.has(it.exchange)) &&
      (!st.type.size || st.type.has(it.type)) &&
      (!st.free || it.free) &&
      (!st.low || lowEntry(it)) &&
      (!st.comm || it.community) &&
      (!st.ua || ["yes", "partial", "likely"].includes(it.geo?.ua)) &&
      (!q || (it.title + " " + it.exchange + " " + it.summary + " " + (it.excerpt || "")).toLowerCase().includes(q)));
    if (st.sort === "deadline") a = a.slice().sort((x, y) => (x.deadline ? +new Date(x.deadline) : 9e15) - (y.deadline ? +new Date(y.deadline) : 9e15));
    else if (st.sort === "prize") a = a.slice().sort((x, y) => prizeValue(y.prize, y.prize_usd) - prizeValue(x.prize, x.prize_usd));
    return a;
  };

  const chips = () => {
    const all0 = base();
    const items = all0.filter(i => (!st.free || i.free) && (!st.low || lowEntry(i)) && (!st.comm || i.community));
    const hidden = st.data.items.length - all0.length;
    const cbn = $("#prComm");
    if (cbn) { cbn.classList.toggle("on", st.comm); cbn.innerHTML = `🔥 Гівевеї спільнот <small>${all0.filter(i => i.community).length}</small>`; }
    const fbn = $("#prFree");
    if (fbn) { fbn.classList.toggle("on", st.free); fbn.innerHTML = `🆓 Без вкладень <small>${all0.filter(i => i.free).length}</small>`; }
    const lbn = $("#prLow");
    if (lbn) { lbn.classList.toggle("on", st.low); lbn.innerHTML = `💵 До $110 <small>${all0.filter(lowEntry).length}</small>`; }
    const ab = $("#prAll");
    if (ab) { ab.classList.toggle("on", st.all); ab.innerHTML = st.all ? "Лише для ворку" : `Показати все <small>+${hidden}</small>`; ab.title = st.all ? "Сховати другорядні й непотрібні акції" : "Показати також Earn, великі турніри, реферальні, VIP, кешбек і акції для інших регіонів"; }
    const cnt = k => items.filter(i => i.exchange === k).length;
    const exs = ORDER.filter(x => cnt(x) || st.ex.has(x)).concat([...new Set(items.map(i => i.exchange))].filter(x => !ORDER.includes(x)));
    const sel = [...st.ex];
    const eb = $("#prExBtn");
    eb.classList.toggle("on", !!sel.length);
    eb.setAttribute("aria-expanded", st.exOpen);
    eb.innerHTML = `${sel.length ? sel.slice(0, 3).map(x => { const e = EXC[x] || {}; return `<span class="dot" style="background:${e.c};color:${e.fg}">${esc(x[0])}</span>`; }).join("") : "🏦"} ${sel.length === 0 ? "Усі біржі" : sel.length === 1 ? esc(sel[0]) : sel.length + " біржі"} <small>${items.filter(i => !st.ex.size || st.ex.has(i.exchange)).length}</small><svg class="car" viewBox="0 0 24 24"><path d="m6 9 6 6 6-6"/></svg>`;
    const pop = $("#prEx");
    pop.hidden = !st.exOpen;
    pop.innerHTML = `<div class="pe-head"><b>Обери біржі</b>${sel.length ? `<button type="button" data-ex="all">Скинути</button>` : ""}</div>` +
      exs.map(x => { const e = EXC[x] || {}; const on = st.ex.has(x); return `<button type="button" class="pe-row${on ? " on" : ""}" role="menuitemcheckbox" aria-checked="${on}" data-ex="${esc(x)}"><i class="cb">${on ? "✓" : ""}</i><span class="dot" style="background:${e.c};color:${e.fg}">${esc(x[0])}</span>${esc(x)}<small>${cnt(x)}</small></button>`; }).join("") +
      `<button type="button" class="pe-done" data-exclose="1">Готово</button>`;
    const exItems = items.filter(i => !st.ex.size || st.ex.has(i.exchange));
    const tcount = t => exItems.filter(i => i.type === t).length;
    $("#prType").innerHTML = `<button class="chip ${!st.type.size ? "on" : ""}" data-type="all">Усі типи</button>` +
      Object.keys(TYPES).filter(t => tcount(t) || st.type.has(t)).map(t => `<button class="chip ${st.type.has(t) ? "on" : ""}" aria-pressed="${st.type.has(t)}" data-type="${t}">${TYPES[t][2]} ${TYPES[t][0]} <small>${tcount(t)}</small></button>`).join("");
  };

  const uaBadge = it => {
    const u = UA[it.geo?.ua] || UA.unknown;
    return `<span class="ua ${u[0]}" title="${esc(it.geo?.note || "")}"><b>${u[1]}</b> ${esc(u[2])}</span>`;
  };
  const geoBtn = it => `<button class="geo-btn" type="button" data-geo="${esc(it.id)}" aria-haspopup="dialog">Гео</button>`;

  // віконце «Гео»: з'являється поверх сторінки, поки курсор на кнопці (на телефоні — по натисканню)
  const pop = document.createElement("div");
  pop.className = "geo-pop"; pop.setAttribute("role", "dialog"); pop.hidden = true;
  document.body.appendChild(pop);
  const showGeo = id => {
    const it = st.data.items.find(x => x.id === id); if (!it) return;
    const g = it.geo || {}, u = UA[g.ua] || UA.unknown;
    const list = (arr) => arr && arr.length ? `<ul>${arr.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : "";
    pop.innerHTML = `
      <div class="gp-head">${logo(it.exchange)}<div><b>${esc(it.exchange)}</b><span>${esc(it.title)}</span></div></div>
      <div class="gp-ua ${u[0]}"><b>${u[1]}</b><div><strong>${esc(u[2])}</strong><span>${esc(g.note || "")}</span></div></div>
      <div class="gp-cols">
        <div><h5>Для кого акція</h5>${g.only && g.only.length ? list(g.only) : `<p>Усі регіони, де працює ${esc(it.exchange)}</p>`}</div>
        <div><h5>Недоступно для</h5>${g.excluded && g.excluded.length ? list(g.excluded) : `<p>${g.only && g.only.length ? "Усіх інших регіонів" : "Окремого списку в умовах немає"}</p>`}</div>
      </div>
      ${g.quote ? `<blockquote lang="en">«${esc(g.quote)}»</blockquote>` : ""}
      <p class="gp-fine">Визначено автоматично з умов акції${g.generic ? ". Біржа також попереджає, що акція може бути доступна не в усіх країнах" : ""}. Перед участю звір умови на сторінці акції.</p>`;
    pop.hidden = false;
  };
  const pinGeo = on => pop.classList.toggle("pinned", on);
  const hideGeo = () => { pop.hidden = true; };
  const hover = () => matchMedia("(hover:hover)").matches;
  root.addEventListener("mouseover", e => {
    const b = e.target.closest(".geo-btn"); if (b && hover()) { pinGeo(false); showGeo(b.dataset.geo); }
    const a = e.target.closest("[data-apr]"); if (a) showTip(a);
  });
  root.addEventListener("mouseout", e => {
    const b = e.target.closest(".geo-btn"); if (b && !b.contains(e.relatedTarget) && hover() && !pop.classList.contains("pinned")) hideGeo();
    const a = e.target.closest("[data-apr]"); if (a && !a.contains(e.relatedTarget)) hideTip();
  });
  root.addEventListener("focusin", e => { const b = e.target.closest(".geo-btn"); if (b) showGeo(b.dataset.geo); });
  root.addEventListener("focusout", e => { if (e.target.closest(".geo-btn")) hideGeo(); });
  document.addEventListener("click", e => {
    const b = e.target.closest(".geo-btn");
    if (b) { showGeo(b.dataset.geo); pinGeo(true); return; }
    const a = e.target.closest("[data-apr]"); if (a) { showTip(a); return; }
    if (!e.target.closest(".geo-pop")) { hideGeo(); pinGeo(false); }
    hideTip();
  });
  document.addEventListener("keydown", e => { if (e.key === "Escape") hideGeo(); });
  addEventListener("hashchange", hideGeo);

  const tip = document.createElement("div");
  tip.className = "apr-tip"; tip.hidden = true; document.body.appendChild(tip);
  const showTip = el => {
    const it = st.data.items.find(x => x.id === el.dataset.apr); const a = it && it.apr; if (!a) return;
    tip.innerHTML = `<b>${esc(a.label)}</b>${a.why && a.why.length ? `<ul>${a.why.map(w => `<li>${esc(w[0].toUpperCase() + w.slice(1))}</li>`).join("")}</ul>` : "<p>Деталі ставки дивись в умовах акції.</p>"}${a.lines && a.lines[0] ? `<q lang="en">${esc(a.lines[0])}</q>` : ""}`;
    tip.hidden = false;
    const r = el.getBoundingClientRect(), w = Math.min(320, innerWidth - 24);
    tip.style.width = w + "px";
    tip.style.left = Math.max(12, Math.min(innerWidth - w - 12, r.left)) + "px";
    const h = tip.offsetHeight;
    tip.style.top = (r.top > h + 16 ? r.top - h - 8 : r.bottom + 8) + "px";
  };
  const hideTip = () => { tip.hidden = true; };
  addEventListener("scroll", hideTip, { passive: true });

  const payHtml = it => it.payout
    ? `<div class="pc-fact pay"><b>Виплата нагород</b><span>${it.payout_approx ? "орієнтовно " : ""}до ${esc(fmtDay.format(new Date(it.payout)))}</span></div>`
    : `<div class="pc-fact"><b>Виплата нагород</b><span class="na">не вказано</span></div>`;
  const usdShort = v => v >= 1000 ? "$" + Math.round(v).toLocaleString("uk-UA") : v >= 1 ? "$" + (Math.round(v * 10) / 10).toLocaleString("uk-UA") : "$" + v.toFixed(2);
  const perWinner = it => {
    const w = it.winners_count;
    if (!w || !w.n) return 0;
    const usd = it.prize_usd || (/USDT|USDC|USD|\$/.test(it.prize || "") ? (m => m ? parseFloat(m[1].replace(/\s/g, "").replace(",", ".")) * (m[2] ? 1e6 : 1) : 0)((it.prize || "").match(/([\d\s.,]+)\s*(млн)?/)) : 0);
    const p = w.single && !w.share && usd ? usd / w.n : 0;
    return p <= 2000 ? p : 0;
  };
  const profitHtml = it => {
    const u = it.per_user || {}, f = v => usdShort(v);
    let v = "", sub = "";
    if (u.lo && u.hi && Math.abs(u.hi - u.lo) > 0.01) v = `від ${f(u.lo)} до ${f(u.hi)}`;
    else if (u.lo || (u.hi && u.lo === u.hi)) v = `≈ ${f(u.lo || u.hi)}`;
    else if (u.hi) v = `до ${f(u.hi)}`;
    else if (perWinner(it) >= 0.01) v = `≈ ${f(perWinner(it))}`;
    if (!v && u.cap) sub = `ліміт ${f(u.cap)} на одного`;
    return `<div class="pc-fact wide profit ${v ? "" : "nil"}" title="Орієнтовна винагорода одного учасника за умовами акції"><b>Профіт на одного</b><span>${v ? esc(v) : "не визначено"}${sub ? ` <small>${esc(sub)}</small>` : ""}</span></div>`;
  };
  const winHtml = it => {
    const w = it.winners_count;
    if (!w) return `<div class="pc-fact"><b>Переможців</b><span class="na">не вказано</span></div>`;
    if (!w.n) return `<div class="pc-fact" title="Призовий пул ділять між усіма, хто виконав умови"><b>Переможців</b><span>усі учасники</span></div>`;
    const usd = it.prize_usd || (/USDT|USDC|USD|\$/.test(it.prize || "") ? (m => m ? parseFloat(m[1].replace(/\s/g, "").replace(",", ".")) * (m[2] ? 1e6 : 1) : 0)((it.prize || "").match(/([\d\s.,]+)\s*(млн)?/)) : 0);
    const per0 = w.single && !w.share && usd ? usd / w.n : 0, per = per0 <= 2000 ? per0 : 0; // більші суми зазвичай означають, що цифра не про всіх переможців
    const num = w.n.toLocaleString("uk-UA");
    return `<div class="pc-fact win" title="${w.single ? "Кількість переможців з умов акції" : "Найбільша кількість переможців, згадана в умовах (у різних пулах може бути по-різному)"}"><b>Переможців</b><span>${w.single ? "" : "до "}${num}${per >= 0.01 ? ` <small>≈ ${usdShort(per)} кожному</small>` : ""}</span></div>`;
  };
  const card = it => {
    const [tName, tCol, tIc] = TYPES[it.type] || TYPES.other;
    const isNew = Date.now() - new Date(it.published) < 36e5 * 36;
    const dl = it.deadline;
    const now = Date.now();
    const st0 = it.start ? new Date(it.start) : null;
    const startHtml = st0 && +st0 > now
      ? `<div class="pc-fact pc-soon"><b>Старт · через ${esc(left(it.start))}</b><span>${esc(fmt.format(st0))}</span></div>`
      : `<div class="pc-fact"><b>Старт</b><span>${st0 ? esc(fmt.format(st0)) : "вже триває"}</span></div>`;
    const dlHtml = dl
      ? `<div class="pc-fact ${it.status === "ending" ? "hot" : ""}"><b>Дедлайн · ${esc(left(dl))}</b><span>до ${esc(fmt.format(new Date(dl)))}</span></div>`
      : `<div class="pc-fact"><b>Дедлайн</b><span>не вказано</span></div>`;
    const apr = it.apr && it.apr.label;
    let info = "";
    if (apr && (it.type === "earn" || !it.prize))
      info = `<div class="pc-info apr" data-apr="${esc(it.id)}" tabindex="0"><b>Дохідність ⓘ</b><span>${esc(apr)}</span></div>`;
    else if (it.prize)
      info = `<div class="pc-info"><b>Призовий фонд</b><span title="${esc(it.prize)}">${esc(it.prize)}</span>${it.prize_usd_fmt ? `<small>(≈ ${esc(it.prize_usd_fmt)})</small>` : ""}</div>`;
    return `<article class="pc">
      <div class="pc-top"><span class="pc-ex">${logo(it.exchange)}${esc(it.exchange)}</span>${isNew ? '<span class="pc-new">Нове</span>' : ""}</div>
      <div class="pc-tags"><span class="pc-type" style="--t:${tCol}">${tIc} ${esc(tName)}</span>${it.community ? `<span class="pc-comm" title="${it.via === "x" ? "Розіграш з офіційного акаунта біржі в X (Twitter)" : "Гівевей у Telegram-спільноті біржі"}">${it.via === "x" ? "𝕏 Спільнота" : "🔥 Спільнота"}</span>` : ""}${it.ua_channel ? `<span class="pc-uach" title="З офіційного українського Telegram-каналу біржі">🇺🇦 Для України</span>` : ""}${lowEntry(it) ? `<span class="pc-low" title="${esc(lowTitle(it))}">💵 Від ${it.min_cost.usd < 1 ? "$1" : "$" + Math.ceil(it.min_cost.usd)}</span>` : ""}${it.free ? `<span class="pc-free" title="Не потрібно вносити власні гроші: квіз, завдання чи безкоштовний клейм">🆓 Без вкладень</span>` : ""}</div>${st.all && it.work && it.work !== "core" ? `<span class="pc-minor">${it.work === "hide" ? "не для ворку" : "другорядне"}</span>` : ""}
      <h3>${esc(it.title)}</h3>
      <p class="sum">${esc(it.summary)}</p>
      ${it.excerpt ? `<p class="ex-txt" lang="en">${esc(it.excerpt)}</p>` : ""}
      <div class="pc-facts">${startHtml}${dlHtml}</div>
      <div class="pc-facts">${payHtml(it)}${winHtml(it)}</div>
      <div class="pc-go ${info ? "" : "noinfo"}">${info}<a class="pill" href="${esc(it.url)}" target="_blank" rel="noopener nofollow">До акції →</a>${geoBtn(it)}</div>
      <div class="pc-foot">${uaBadge(it)}<small>${it.via === "telegram" ? "з Telegram біржі" : "Опубліковано " + esc(fmtDay.format(new Date(it.published)))}</small></div>
    </article>`;
  };

  const render = () => {
    chips();
    const list = filtered();
    $("#prGrid").innerHTML = list.length ? list.slice(0, st.shown).map(card).join("")
      : `<div class="pr-empty">Під ці фільтри зараз немає активних акцій. Спробуй інші або зазирни пізніше.</div>`;
    $("#prMore").hidden = list.length <= st.shown;
  };

  const sources = d => {
    const s = d.sources || {};
    $("#prSrc").innerHTML = "Джерела: " + ORDER.filter(n => s[n]).map(n =>
      `<a href="${esc(s[n].link)}" target="_blank" rel="noopener" class="${s[n].ok ? "" : "bad"}" title="${s[n].ok ? "Працює" : "Тимчасово недоступне, показуємо останні дані"}">${s[n].ok ? "✓" : "⚠"} ${esc(n)}</a>`).join("");
  };

  // кілька фільтрів одночасно: натиснув — додав, ще раз — зняв; «Усі …» скидає все
  const toggle = (set, v) => { if (v === "all") set.clear(); else if (set.has(v)) set.delete(v); else set.add(v); };
  document.addEventListener("click", e => { if (st.exOpen && !e.composedPath().some(el => el.classList && el.classList.contains("pr-exw"))) { st.exOpen = false; chips(); } });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && st.exOpen) { st.exOpen = false; chips(); } });
  root.addEventListener("click", e => {
    if (e.target.closest("#prExBtn")) { st.exOpen = !st.exOpen; chips(); return; }
    if (e.target.closest("[data-exclose]")) { st.exOpen = false; chips(); return; }
    const ex = e.target.closest("[data-ex]");
    if (ex) { toggle(st.ex, ex.dataset.ex); st.shown = PAGE; render(); return; }
    const ty = e.target.closest("[data-type]");
    if (ty) { toggle(st.type, ty.dataset.type); st.shown = PAGE; render(); return; }
    if (e.target.closest("#prMore")) { st.shown += PAGE; render(); return; }
    const ab = e.target.closest("#prAll");
    if (ab) { st.all = !st.all; ab.setAttribute("aria-pressed", st.all); st.shown = PAGE; render(); return; }
    const cb = e.target.closest("#prComm");
    if (cb) { st.comm = !st.comm; cb.setAttribute("aria-pressed", st.comm); st.shown = PAGE; render(); return; }
    const lb = e.target.closest("#prLow");
    if (lb) { st.low = !st.low; if (st.low) st.free = false; lb.setAttribute("aria-pressed", st.low); st.shown = PAGE; render(); return; }
    const fb = e.target.closest("#prFree");
    if (fb) { st.free = !st.free; if (st.free) st.low = false; fb.setAttribute("aria-pressed", st.free); st.shown = PAGE; render(); return; }
    const ub = e.target.closest("#prUa");
    if (ub) { st.ua = !st.ua; ub.classList.toggle("on", st.ua); ub.setAttribute("aria-pressed", st.ua); st.shown = PAGE; render(); }
  });
  root.addEventListener("input", e => {
    if (e.target.id === "prQ") { st.q = e.target.value; st.shown = PAGE; render(); }
  });
  root.addEventListener("change", e => {
    if (e.target.id === "prSort") { st.sort = e.target.value; render(); }
  });

  fetch("data/promos.json?v=" + Math.floor(Date.now() / 6e5), { cache: "no-cache" })
    .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(d => {
      st.data = d;
      const upd = document.getElementById("promoUpdated");
      if (upd && d.generated) upd.innerHTML = `<i></i>Оновлено ${esc(fmt.format(new Date(d.generated)))} · ${d.items.filter(i => !i.work || i.work === "core").length} акцій для ворку`;
      sources(d);
      render();
    })
    .catch(() => {
      $("#prGrid").innerHTML = `<div class="pr-empty">Не вдалося завантажити акції. Онови сторінку трохи пізніше.</div>`;
    });
})();
