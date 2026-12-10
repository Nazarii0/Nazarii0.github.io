/* Сторінка «ICO»: публічні продажі токенів (дані: data/ico.json) */
(() => {
  const root = document.getElementById("icoFeed");
  if (!root) return;
  const $ = s => root.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const dfmt = new Intl.DateTimeFormat("uk-UA", { day: "numeric", month: "short" });
  const dfmtY = new Intl.DateTimeFormat("uk-UA", { day: "numeric", month: "short", year: "numeric" });
  const tfmt = new Intl.DateTimeFormat("uk-UA", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const D = s => s ? new Date(s) : null;
  const fd = d => d ? (d.getFullYear() === new Date().getFullYear() ? dfmt : dfmtY).format(d) : "";
  const KIND = {
    "ICO": ["#ffd630", "Initial Coin Offering: продаж токенів напряму від проєкту"],
    "IDO": ["#38d6ff", "Initial DEX Offering: продаж через лаунчпад або децентралізовану платформу"],
    "IEO": ["#d4ff2a", "Initial Exchange Offering: продаж на біржі (лаунчпад біржі)"],
    "ICM": ["#c084fc", "Internet Capital Markets: продаж через ончейн-платформи на кшталт Sonar/Echo, Legion"],
    "Пресейл": ["#fb923c", "Ранній продаж токенів до старту основного раунду"],
    "Приватний раунд": ["#94a3b8", "Приватний або стратегічний раунд, часто з обмеженим доступом (whitelist, KYC)"],
    "IPO": ["#f472b6", "Токенізовані акції компанії під час IPO"],
  };
  const STATUS = { active: ["Йде продаж", "#34d399"], upcoming: ["Скоро", "#38d6ff"], ended: ["Завершено", "#9aa0ad"] };
  const st = { status: "active", kind: "all", plat: "all", q: "", data: null };
  // майданчик продажу (для фільтра): MEXC не підтримується взагалі
  const PLATS = [["Binance", /binance/i], ["Bitget", /bitget/i], ["Bybit", /bybit/i], ["Gate", /\bgate\b/i], ["Kraken", /kraken/i],
    ["Telegram Wallet", /telegram|\bwalt\b/i], ["KuCoin", /kucoin/i], ["OKX", /\bokx\b/i]];
  const platOf = it => { const w = [it.via, it.platform, it.sale].join(" "); const p = PLATS.find(([, rx]) => rx.test(w)); return p ? p[0] : "Інші"; };

  root.innerHTML = `
    <div class="pr-bar">
      <div class="pr-row" id="icStatus"></div>
      <div class="pr-row scroll" id="icPlat"></div>
      <div class="pr-row">
        <div class="pr-row scroll" id="icKind"></div>
        <div class="pr-tools"><input id="icQ" type="search" placeholder="Пошук проєкту" autocomplete="off" aria-label="Пошук проєкту"></div>
      </div>
    </div>
    <div class="ic-grid" id="icGrid">${'<div class="sk"></div>'.repeat(6)}</div>
    <p class="ic-note">Дані збираються автоматично з відкритих джерел і можуть бути неповними. Частина проєктів у відкритих джерелах розміщена як реклама. Це не фінансова порада: перед участю перевір проєкт сам (DYOR), умови, KYC і доступність для України.</p>`;

  const pop = document.createElement("div");
  pop.className = "ic-pop"; pop.hidden = true; pop.setAttribute("role", "dialog");
  document.body.appendChild(pop);

  const when = it => {
    const s = D(it.start), e = D(it.end), now = new Date();
    if (it.status === "ended") return e ? fd(e) : "дата невідома";
    if (it.status === "active") {
      if (e && e > now) { const d = Math.ceil((e - now) / 864e5); return `До ${fd(e)} · ще ${d} дн`; }
      if (s) return `з ${fd(s)}`;
      return it.when_txt && !/^Active$/i.test(it.when_txt) ? it.when_txt.replace(/^from/, "з") : "Іде зараз";
    }
    if (s && s > now) { const d = Math.ceil((s - now) / 864e5); return `Старт ${fd(s)} · за ${d} дн`; }
    return "Дату ще не оголосили";
  };
  const fact = (k, v, tip) => v ? `<div class="ic-f"${tip ? ` title="${esc(tip)}"` : ""}><span>${k}</span><b>${esc(v)}</b></div>` : "";
  const money = it => it.raised ? ["Зібрали", it.raised] : it.goal ? ["Збирають", it.goal] : null;
  const logo = it => it.logo
    ? `<img class="ic-logo" src="${esc(it.logo)}" alt="" loading="lazy" onerror="this.replaceWith(Object.assign(document.createElement('span'),{className:'ic-logo ph',textContent:'${esc(((it.stock ? it.name : it.ticker) || it.name || "?")[0])}'}))">`
    : `<span class="ic-logo ph">${esc(((it.stock ? it.name : it.ticker) || it.name || "?")[0])}</span>`;

  const lim = it => it.min && it.max ? `${it.min} – ${it.max}` : it.min ? `від ${it.min}` : it.max ? `до ${it.max}` : "";
  const priceVal = it => [it.price, it.valuation ? `оцінка ${it.valuation}` : it.fdv ? `FDV ${it.fdv}` : ""].filter(Boolean).join(" · ");
  const px = v => v == null ? "" : v >= 100 ? "$" + Math.round(v).toLocaleString("uk-UA") : v >= 1 ? "$" + v.toFixed(2) : "$" + (+v.toPrecision(3));
  const daysTo = d => Math.ceil((d - new Date()) / 864e5);
  const tile = (k, v, sub, cls, tip) => `<div class="ic-f ${cls || ""}"${tip ? ` title="${esc(tip)}"` : ""}><span>${k}</span><b>${v}</b>${sub ? `<em>${sub}</em>` : ""}</div>`;
  const startTile = it => {
    const s = D(it.start);
    if (s) return tile("Старт", esc(fd(s)), s > new Date() ? `через ${daysTo(s)} дн` : "", s > new Date() ? "ic-soon" : "");
    const q = (it.when_txt || "").match(/Q\d,? \d{4}/);
    return tile("Старт", q ? esc(q[0].replace(",", "")) : "не вказано", q ? "орієнтовно" : "", q ? "" : "na");
  };
  const endTile = it => {
    const e = D(it.end);
    if (!e) return tile("Дедлайн", "не вказано", "", "na");
    if (e < new Date()) return tile("Дедлайн", esc(fd(e)), "завершено", "na");
    const d = daysTo(e);
    return tile("Дедлайн", esc(fd(e)), `ще ${d} дн`, d <= 3 ? "hot" : "");
  };
  const listTile = it => {
    const l = it.listing || {};
    if (l.state === "done") return tile("Лістинг", "вже торгується", it.ath ? `пік ${esc(px(it.ath))}${it.ath_where ? " · " + esc(it.ath_where) : ""}` : "токен запущено", "ok");
    if (l.state === "confirmed") return tile("Лістинг", esc(l.date ? fd(D(l.date)) : l.q), "підтверджений" + (l.where ? ` · ${esc(l.where)}` : ""), "ok", "Дата лістингу/TGE прямо оголошена в умовах");
    if (l.state === "approx") return tile("Лістинг", esc(l.date ? fd(D(l.date)) : l.q), "орієнтовний" + (l.where ? ` · ${esc(l.where)}` : ""), "warn", "Дата орієнтовна: проєкт ще може її змінити");
    return tile("Лістинг", "не вказано", l.where ? esc(l.where) : "", "na");
  };
  const pmTile = it => {
    const p = (it.premarket || []).filter(x => x.price);
    if (p.length) {
      const avg = p.reduce((a, x) => a + x.price, 0) / p.length;
      return tile("Премаркет", esc(px(avg)), esc(p.map(x => x.venue.replace(" Pre-Market", "")).join(", ")), "ok", "Токен уже торгується на премаркеті: це орієнтир, за скільки ринок готовий купувати до лістингу");
    }
    if ((it.premarket || []).length) return tile("Премаркет", "відкрито", esc(it.premarket.map(x => x.venue).join(", ")), "ok");
    return tile("Премаркет", "немає", "", "na", "Премаркету на OKX, Gate, KuCoin і Whales Market поки немає");
  };
  const profitTile = it => {
    const x = it.profit_x;
    if (!x) return tile("Профіт", "не визначено", it.price || it.price_usd ? "немає ціни після лістингу" : "невідома ціна продажу", "na");
    const pct = Math.round((x - 1) * 100);
    return tile("Профіт", `x${x.toFixed(2)}`, `${pct >= 0 ? "+" : ""}${pct}% · ${esc(it.profit_src || "")}`, x >= 1 ? "ok" : "hot",
      "Максимальний профіт: у скільки разів пікова ціна (ATH) після продажу вища за ціну продажу. Комісії платформи враховані, лише якщо вони відомі");
  };
  const allocTile = it => {
    if (!it.alloc) return tile("Алокація", "не вказано", "", "na");
    const part = /частков|≈|акцій на всіх|·/.test(it.alloc) || parseFloat(it.alloc) < 100;
    return tile("Алокація", esc(it.alloc), part ? "видали частину, решту повернули" : "видали повністю", "ok", it.alloc_note || "Яку частину заявки учасники реально отримали");
  };
  const card = it => {
    const k = KIND[it.kind] || KIND.ICO, s = STATUS[it.status], m = money(it);
    return `<article class="ic-card" data-id="${esc(it.id)}">
      <div class="ic-top">${logo(it)}<div class="ic-name"><b>${esc(it.name)}</b><small>${esc([it.ticker, it.category].filter(Boolean).join(" · "))}</small></div>
        <span class="ic-kind" style="--k:${k[0]}" title="${esc(k[1])}">${esc(it.kind)}</span></div>
      <div class="ic-when" style="--s:${s[1]}"><i></i>${esc(s[0])}</div>
      <div class="ic-facts">
        ${fact("Платформа", it.platform || "Напряму в проєкту")}
        ${fact(m ? m[0] : "Збирають", m ? m[1] : "не вказано")}
        ${fact("Мін. / макс. внесок", lim(it) || "не вказано", "Скільки мінімально і максимально можна вкласти одному учаснику")}
        ${it.status === "ended" ? profitTile(it) : fact("Ціна токена", priceVal(it) || "—")}
        ${startTile(it)}${endTile(it)}${listTile(it)}${it.stock || it.alloc ? allocTile(it) : pmTile(it)}
      </div>
      <div class="ic-go"><button class="pill ghost ic-quick" type="button" data-q="${esc(it.id)}">Швидкі деталі</button><a class="pill" href="${esc(it.url)}" target="_blank" rel="noopener">Всі деталі →</a></div>
    </article>`;
  };

  const row = (k, v) => v ? `<tr><th>${k}</th><td>${v}</td></tr>` : "";
  const quick = it => {
    const k = KIND[it.kind] || KIND.ICO;
    const tge = it.tge ? fd(D(it.tge)) + (D(it.tge) < new Date() ? " (вже був)" : "") : (it.tge_status === "Upcoming" ? "дата ще не оголошена" : it.tge_status === "Launched" ? "вже відбувся" : "");
    const site = (it.links || {}).website;
    return `<div class="ic-qh"><b>${esc(it.name)}${it.ticker ? ` · ${esc(it.ticker)}` : ""}</b><span class="ic-kind" style="--k:${k[0]}">${esc(it.kind)}</span><button class="ic-x" type="button" aria-label="Закрити">✕</button></div>
      ${it.desc ? `<p class="ic-desc">${esc(it.desc)}</p>` : ""}
      <table class="ic-tab">
        ${row("Тип продажу", esc(it.sale))}
        ${row("Старт", it.start ? esc(tfmt.format(D(it.start))) : "")}
        ${row("Кінець", it.end ? esc(tfmt.format(D(it.end))) : "")}
        ${row("Ціна токена", esc(it.price))}
        ${row(it.raised ? "Зібрали" : "Мета збору", esc(it.raised || it.goal))}
        ${row("Мін. / макс. внесок", esc(lim(it)))}
        ${row("Оплата", esc(it.currency))}
        ${row("Умови участі", esc((it.access || []).join(", ")))}
        ${row("Токенів у раунді", esc(it.tokens ? it.tokens + (it.tokens_pct ? ` (${it.tokens_pct}% емісії)` : "") : ""))}
        ${row("Оцінка до раунду", esc(it.valuation))}
        ${row("Вестинг", esc(it.vesting))}
        ${row("TGE (запуск токена)", esc(tge))}
        ${row("Лістинг", esc((l => l.state === "done" ? "вже торгується" : l.state ? `${l.date ? fd(D(l.date)) : l.q} (${l.state === "confirmed" ? "підтверджений" : "орієнтовний"})` : "")(it.listing || {}) + ((it.listing || {}).where ? ` · ${it.listing.where}` : "")))}
        ${row("Премаркет", esc((it.premarket || []).map(x => `${x.venue}${x.price ? " " + px(x.price) : ""}`).join(", ")))}
        ${row("Пік ціни (ATH)", esc(it.ath ? `${px(it.ath)}${it.ath_where ? " · " + it.ath_where : ""}` : ""))}
        ${row("Мережа", esc(it.chain))}
        ${row("FDV / капіталізація", esc([it.fdv, it.mcap].filter(Boolean).join(" / ")))}
        ${row("Алокація", esc(it.alloc ? it.alloc + (it.alloc_note ? ` (${it.alloc_note})` : "") : ""))}
        ${row("Комісія платформи", esc(it.fee))}
        ${row("Максимальний профіт", esc(it.profit_x ? `x${it.profit_x.toFixed(2)} (${it.profit_src})` : ""))}
        ${row("Інвестиції в проєкт", esc(it.funding))}
        ${row("Інвестори", esc((it.investors || []).join(", ")))}
      </table>
      <div class="ic-links">
        <a class="pill" href="${esc(it.url)}" target="_blank" rel="noopener">Всі деталі →</a>
        ${it.sale_url && it.sale_url !== it.url ? `<a href="${esc(it.sale_url)}" target="_blank" rel="noopener">Офіційна сторінка продажу</a>` : ""}
        ${site ? `<a href="${esc(site)}" target="_blank" rel="noopener">Сайт проєкту</a>` : ""}
        ${(it.sources || []).filter(u => u !== it.url).slice(0, 2).map((u, i, a) => `<a href="${esc(u)}" target="_blank" rel="noopener">Джерело${a.length > 1 ? " " + (i + 1) : ""}</a>`).join("")}
      </div>
      <p class="ic-hint">Не фінансова порада. Перевір, чи доступний продаж для України.</p>`;
  };

  // віконце «Швидкі деталі»: поверх сторінки, поки курсор на кнопці; натискання закріплює (щоб клікати посилання)
  let pinned = false, hideT = 0;
  const place = btn => {
    const r = btn.getBoundingClientRect(), w = Math.min(460, innerWidth - 24);
    pop.style.width = w + "px";
    const h = pop.offsetHeight;
    let left = Math.min(Math.max(12, r.left + r.width / 2 - w / 2), innerWidth - w - 12);
    let top = r.top - h - 10;
    if (top < 12) top = Math.min(r.bottom + 10, innerHeight - h - 12);
    pop.style.left = left + "px"; pop.style.top = Math.max(12, top) + "px";
  };
  const show = (btn, pin) => {
    const it = st.data.items.find(x => x.id === btn.dataset.q);
    if (!it) return;
    clearTimeout(hideT);
    if (pop.dataset.id !== it.id) { pop.innerHTML = quick(it); pop.dataset.id = it.id; }
    pop.hidden = false; pinned = !!pin; pop.classList.toggle("pinned", pinned);
    place(btn);
  };
  const hide = () => { pop.hidden = true; pinned = false; pop.classList.remove("pinned"); pop.dataset.id = ""; };
  root.addEventListener("mouseover", e => { const b = e.target.closest(".ic-quick"); if (b && !pinned && matchMedia("(hover:hover)").matches) show(b, false); });
  root.addEventListener("mouseout", e => { const b = e.target.closest(".ic-quick"); if (b && !pinned && !b.contains(e.relatedTarget)) hideT = setTimeout(hide, 80); });
  pop.addEventListener("click", e => { if (e.target.closest(".ic-x")) hide(); });
  document.addEventListener("click", e => { if (pinned && !pop.contains(e.target) && !e.target.closest(".ic-quick")) hide(); });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && !pop.hidden) hide(); });
  addEventListener("scroll", () => { if (!pop.hidden && !pinned) hide(); }, { passive: true });

  const list = () => {
    const q = st.q.trim().toLowerCase();
    return st.data.items.filter(it => it.status === st.status && (st.kind === "all" || it.kind === st.kind) && (st.plat === "all" || platOf(it) === st.plat) &&
      (!q || [it.name, it.ticker, it.platform, it.category, it.sale].join(" ").toLowerCase().includes(q)));
  };
  const render = () => {
    const items = st.data.items;
    const cnt = s => items.filter(i => i.status === s).length;
    $("#icStatus").innerHTML = Object.entries(STATUS).map(([k, v]) =>
      `<button class="chip ic-st ${st.status === k ? "on" : ""}" data-st="${k}"><i style="background:${v[1]}"></i>${k === "ended" ? "Нещодавно завершені" : k === "upcoming" ? "Скоро" : "Йде продаж"} <small>${cnt(k)}</small></button>`).join("");
    const byStatus = items.filter(i => i.status === st.status);
    const plats = [...PLATS.map(p => p[0]), "Інші"].filter(p => byStatus.some(i => platOf(i) === p));
    $("#icPlat").innerHTML = plats.length > 1 ? `<button class="chip ${st.plat === "all" ? "on" : ""}" data-plat="all">Усі майданчики <small>${byStatus.length}</small></button>` +
      plats.map(p => `<button class="chip ${st.plat === p ? "on" : ""}" data-plat="${esc(p)}">${esc(p)} <small>${byStatus.filter(i => platOf(i) === p).length}</small></button>`).join("") : "";
    const pool = byStatus.filter(i => st.plat === "all" || platOf(i) === st.plat);
    const kinds = Object.keys(KIND).filter(k => pool.some(i => i.kind === k));
    $("#icKind").innerHTML = `<button class="chip ${st.kind === "all" ? "on" : ""}" data-kind="all">Усі типи <small>${pool.length}</small></button>` +
      kinds.map(k => `<button class="chip ${st.kind === k ? "on" : ""}" data-kind="${esc(k)}" title="${esc(KIND[k][1])}"><span class="dot" style="background:${KIND[k][0]}"></span>${esc(k)} <small>${pool.filter(i => i.kind === k).length}</small></button>`).join("");
    const a = list();
    $("#icGrid").innerHTML = a.length ? a.map(card).join("") : `<div class="pr-empty ic-empty">${st.kind !== "all" || st.plat !== "all" || st.q ? "За цим фільтром нічого немає." : st.status === "ended" ? "За останні 45 днів вартих уваги продажів не було." : `<b>Зараз немає ICO, вартих уваги.</b><br>Показую лише продажі на великих майданчиках (Binance, Bybit, OKX, Bitget, KuCoin, Gate, Kraken, Telegram Wallet, CoinList, Echo/Sonar, Legion, Buidlpad) або з сильними інвесторами, і тільки з точними датами старту та дедлайну. Щойно зʼявиться такий продаж, він автоматично буде тут.`}</div>`;
  };
  root.addEventListener("click", e => {
    const s = e.target.closest("[data-st]");
    if (s) { st.status = s.dataset.st; st.kind = "all"; st.plat = "all"; render(); return; }
    const pl = e.target.closest("[data-plat]");
    if (pl) { st.plat = pl.dataset.plat; st.kind = "all"; render(); return; }
    const k = e.target.closest("[data-kind]");
    if (k) { st.kind = k.dataset.kind; render(); return; }
    const q = e.target.closest(".ic-quick");
    if (q) { if (pinned && pop.dataset.id === q.dataset.q) hide(); else show(q, true); }
  });
  root.addEventListener("input", e => { if (e.target.id === "icQ") { st.q = e.target.value; render(); } });

  fetch("data/ico.json?v=" + Math.floor(Date.now() / 6e5), { cache: "no-cache" })
    .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(d => {
      st.data = d;
      const upd = document.getElementById("icoUpdated");
      if (upd && d.generated) upd.innerHTML = `<i></i>Оновлено ${esc(tfmt.format(new Date(d.generated)))} · ${(n => n ? n + " вартих уваги зараз" : "поки немає вартих уваги")(d.items.filter(i => i.status !== "ended").length)}`;
      render();
    })
    .catch(() => { $("#icGrid").innerHTML = `<div class="pr-empty">Не вдалося завантажити дані. Онови сторінку трохи пізніше.</div>`; });
})();
