/* Сторінка «Календар»: що відбувається на біржах по днях. Дані: data/calendar.json (оновлює той самий парсер промок). */
(() => {
  const root = document.getElementById("calFeed");
  if (!root) return;

  const EXC = {
    Binance: ["#f0b90b", "#17141f"], OKX: ["#f5f6f8", "#000"], Bybit: ["#17141f", "#f7a600"],
    Bitget: ["#00c4c4", "#fff"], KuCoin: ["#23af91", "#fff"], Gate: ["#2354e6", "#fff"],
    BingX: ["#2a54ff", "#fff"], WhiteBIT: ["#e9e9ef", "#111"],
  };
  const KINDS = {
    start: { name: "Старт", col: "#38d6ff", hint: "Акція або турнір починається" },
    end: { name: "Фінал / дедлайн", col: "#ff4d45", hint: "Останній момент, щоб узяти участь" },
    payout: { name: "Виплата нагород", col: "#d4ff2a", hint: "Біржа нараховує нагороди учасникам" },
    winners: { name: "Переможці", col: "#ffd630", hint: "Опубліковано список переможців або результати" },
  };
  const esc = s => String(s ?? "").replace(/[&<>"']/g, m => "&#" + m.charCodeAt(0) + ";");
  const dayKey = d => new Intl.DateTimeFormat("en-CA", { year: "numeric", month: "2-digit", day: "2-digit" }).format(d);
  const fTime = new Intl.DateTimeFormat("uk-UA", { hour: "2-digit", minute: "2-digit" });
  const fWd = new Intl.DateTimeFormat("uk-UA", { weekday: "short" });
  const fLong = new Intl.DateTimeFormat("uk-UA", { weekday: "long", day: "numeric", month: "long" });
  const fShort = new Intl.DateTimeFormat("uk-UA", { day: "numeric", month: "short" });
  const st = { day: dayKey(new Date()), kind: "all", ex: "all", data: [], days: [] };
  const $ = s => root.querySelector(s);

  root.innerHTML = `
    <div class="cal-days-wrap">
      <button class="cal-arrow" data-shift="-1" aria-label="Попередні дні">‹</button>
      <div class="cal-days" id="calDays"></div>
      <button class="cal-arrow" data-shift="1" aria-label="Наступні дні">›</button>
    </div>
    <div class="cal-bar" id="calBar"></div>
    <div class="cal-main">
      <div class="cal-day" id="calDay"><div class="sk" style="height:300px"></div></div>
      <aside class="cal-side">
        <h4>Очікувані виплати</h4>
        <div id="calPay"></div>
        <h4>Найближчі події</h4>
        <div id="calNext"></div>
        <div class="cal-legend">${Object.values(KINDS).map(k => `<div><i style="background:${k.col}"></i><span><b style="color:var(--ink)">${k.name}.</b> ${k.hint}</span></div>`).join("")}
          <div><i style="background:transparent;border:1px solid var(--mute)"></i><span><b style="color:var(--ink)">Орієнтовно</b> означає, що дату пораховано з умов акції, наприклад «протягом 7 робочих днів після завершення».</span></div>
        </div>
      </aside>
    </div>`;

  const logo = ex => { const e = EXC[ex] || ["#333", "#fff"]; return `<span class="logo" style="background:${e[0]};color:${e[1]}">${esc(ex[0])}</span>`; };
  const match = e => (st.kind === "all" || e.kind === st.kind) && (st.ex === "all" || e.exchange === st.ex);

  const buildDays = () => {
    const today = new Date(); today.setHours(12, 0, 0, 0);
    const last = st.data.length ? new Date(st.data[st.data.length - 1].at) : today;
    const span = Math.min(60, Math.max(21, Math.ceil((last - today) / 864e5) + 1));
    st.days = [];
    for (let i = -7; i <= span; i++) {
      const d = new Date(today); d.setDate(d.getDate() + i);
      st.days.push({ key: dayKey(d), d, past: i < 0, today: i === 0 });
    }
  };

  const renderDays = () => {
    const by = {};
    for (const e of st.data) if (match(e)) (by[dayKey(new Date(e.at))] ||= []).push(e);
    $("#calDays").innerHTML = st.days.map(x => {
      const list = by[x.key] || [];
      const kinds = [...new Set(list.map(e => e.kind))];
      return `<button class="cd ${x.past ? "past" : ""} ${x.today ? "today" : ""} ${x.key === st.day ? "on" : ""} ${list.length ? "" : "empty"}" data-day="${x.key}" aria-label="${esc(fLong.format(x.d))}, подій: ${list.length}">
        <small>${x.today ? "сьогодні" : esc(fWd.format(x.d))}</small><b>${x.d.getDate()}</b>
        <span class="dots">${kinds.map(k => `<i style="background:${KINDS[k].col}"></i>`).join("")}</span>
        <span class="n">${list.length || "—"}</span></button>`;
    }).join("");
  };

  const renderBar = () => {
    const exs = [...new Set(st.data.map(e => e.exchange))];
    $("#calBar").innerHTML = `<button class="chip ${st.kind === "all" ? "on" : ""}" data-kind="all">Усі події</button>` +
      Object.entries(KINDS).map(([k, v]) => `<button class="chip ${st.kind === k ? "on" : ""}" data-kind="${k}" style="--k:${v.col}"><span class="kd"></span>${v.name}</button>`).join("") +
      `<select id="calEx" aria-label="Біржа"><option value="all">Усі біржі</option>${exs.map(x => `<option ${st.ex === x ? "selected" : ""}>${esc(x)}</option>`).join("")}</select>`;
  };

  const evRow = e => {
    const k = KINDS[e.kind], at = new Date(e.at), done = at < new Date();
    const t = fTime.format(at);
    const time = e.kind === "end" ? `до ${t}` : t;
    const sub = e.approx ? "орієнтовно" : (e.kind === "end" ? "твій час" : "");
    return `<article class="ev ${done ? "done" : ""}" style="--k:${k.col}">
      <div class="ev-time">${esc(time)}${sub ? `<small>${sub}</small>` : ""}</div>
      <div class="ev-body">
        <div class="ev-top"><span class="ev-kind">${k.name}</span><span class="ev-ex">${logo(e.exchange)}${esc(e.exchange)}</span>${e.prize ? `<span class="ev-prize">${esc(e.prize)}${e.prize_usd_fmt ? ` (≈ ${esc(e.prize_usd_fmt)})` : ""}</span>` : ""}</div>
        <h4>${esc(e.title)}</h4>
      </div>
      <a class="go" href="${esc(e.url)}" target="_blank" rel="noopener nofollow">Відкрити →</a>
    </article>`;
  };

  const renderDay = () => {
    const x = st.days.find(d => d.key === st.day) || st.days.find(d => d.today);
    const list = st.data.filter(e => match(e) && dayKey(new Date(e.at)) === x.key);
    const title = x.today ? `Сьогодні, ${fLong.format(x.d).split(", ").slice(1).join(", ")}` : fLong.format(x.d);
    let body;
    if (list.length) body = `<div class="ev-list">${list.map(evRow).join("")}</div>`;
    else {
      const next = st.data.find(e => match(e) && dayKey(new Date(e.at)) > x.key);
      body = `<div class="cal-empty">Цього дня подій немає.${next ? `<br><button class="pill ghost" data-day="${dayKey(new Date(next.at))}">Найближча: ${esc(fShort.format(new Date(next.at)))} →</button>` : ""}</div>`;
    }
    const n = list.length;
    const word = n % 10 === 1 && n % 100 !== 11 ? "подія" : [2, 3, 4].includes(n % 10) && ![12, 13, 14].includes(n % 100) ? "події" : "подій";
    $("#calDay").innerHTML = `<h3>${esc(title[0].toUpperCase() + title.slice(1))}</h3><p class="cnt">${n ? `${n} ${word}` : "Спокійний день"}</p>${body}`;
  };

  const renderNext = () => {
    const now = new Date();
    const next = st.data.filter(e => match(e) && new Date(e.at) >= now).slice(0, 7);
    $("#calNext").innerHTML = next.length ? next.map(e => {
      const at = new Date(e.at);
      return `<button class="up" data-day="${dayKey(at)}" style="--k:${KINDS[e.kind].col}"><small><em>${KINDS[e.kind].name}</em> · ${esc(e.exchange)} · ${esc(fShort.format(at))}, ${esc(fTime.format(at))}</small><span>${esc(e.title)}</span></button>`;
    }).join("") : `<p style="color:var(--mute);margin:0">Поки нічого не заплановано.</p>`;
  };

  const renderPay = () => {
    const now = new Date();
    const pays = st.data.filter(e => e.kind === "payout" && new Date(e.at) >= now && (st.ex === "all" || e.exchange === st.ex)).slice(0, 8);
    $("#calPay").innerHTML = pays.length ? pays.map(e => {
      const at = new Date(e.at);
      const prize = e.prize ? ` · ${esc(e.prize)}${e.prize_usd_fmt ? ` (≈ ${esc(e.prize_usd_fmt)})` : ""}` : "";
      return `<button class="up" data-day="${dayKey(at)}" style="--k:${KINDS.payout.col}"><small><em>${e.approx ? "орієнт. " : ""}до ${esc(fShort.format(at))}</em> · ${esc(e.exchange)}${prize}</small><span>${esc(e.title)}</span></button>`;
    }).join("") : `<p style="color:var(--mute);margin:0">Найближчим часом виплат не очікується.</p>`;
  };

  const scrollToDay = (smooth) => {
    const box = $("#calDays"), el = box.querySelector(".cd.on");
    if (el) box.scrollTo({ left: el.offsetLeft - box.offsetLeft - box.clientWidth / 2 + el.clientWidth / 2, behavior: smooth ? "smooth" : "auto" });
  };
  const render = () => { renderDays(); renderBar(); renderDay(); renderPay(); renderNext(); };

  root.addEventListener("click", e => {
    const d = e.target.closest("[data-day]");
    if (d) { st.day = d.dataset.day; renderDays(); renderDay(); scrollToDay(true); return; }
    const k = e.target.closest("[data-kind]");
    if (k) { st.kind = k.dataset.kind; render(); return; }
    const s = e.target.closest("[data-shift]");
    if (s) { const box = $("#calDays"); box.scrollBy({ left: +s.dataset.shift * box.clientWidth * 0.8, behavior: "smooth" }); }
  });
  root.addEventListener("change", e => { if (e.target.id === "calEx") { st.ex = e.target.value; render(); } });
  addEventListener("hashchange", () => { if (location.hash === "#calendar") requestAnimationFrame(() => scrollToDay(false)); });

  fetch("data/calendar.json?v=" + Math.floor(Date.now() / 6e5), { cache: "no-cache" })
    .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(d => {
      st.data = (d.events || []).filter(e => KINDS[e.kind]).sort((a, b) => a.at.localeCompare(b.at));
      buildDays(); render();
      requestAnimationFrame(() => scrollToDay(false));
      const today = dayKey(new Date());
      const n = st.data.filter(e => dayKey(new Date(e.at)) === today).length;
      const badge = document.getElementById("calBadge");
      if (badge && n) { badge.textContent = n; badge.hidden = false; badge.title = `Сьогодні подій: ${n}`; }
    })
    .catch(() => { $("#calDay").innerHTML = `<div class="cal-empty">Не вдалося завантажити календар. Онови сторінку трохи пізніше.</div>`; });
})();
