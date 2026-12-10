/* Сторінка «Стейкінг»: порівняння ставок Earn на біржах для топових монет */
(() => {
  const feed = document.getElementById("stkFeed");
  if (!feed) return;
  const upd = document.getElementById("stkUpdated");
  const esc = s => String(s ?? "").replace(/[&<>"']/g, m => "&#" + m.charCodeAt(0) + ";");
  const pct = v => (v >= 100 ? v.toFixed(0) : v.toFixed(2).replace(/\.?0+$/, "")) + "%";
  const hm = new Intl.DateTimeFormat("uk-UA", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const EXC = { Binance: "#f0b90b", OKX: "#e8ebf2", Bitget: "#00f0ff", KuCoin: "#23af91" };
  const KINDS = [["all", "Усі"], ["flex", "Гнучкі"], ["locked", "Фіксовані"], ["staking", "Стейкінг"]];
  const st = { coin: null, kind: "all", newbie: false, data: null };

  const daysTxt = d => d === 1 ? "1 день" : d % 10 >= 2 && d % 10 <= 4 && (d % 100 < 10 || d % 100 >= 20) ? `${d} дні` : `${d} днів`;
  const typeTxt = o => o.kind === "staking" ? (o.days ? `Стейкінг · ${daysTxt(o.days)}` : "Стейкінг")
    : o.kind === "flex" ? "Гнучкий" : `Фіксований · ${daysTxt(o.days)}`;
  const typeSub = o => o.kind === "flex" ? "забрати можна будь-коли" : o.kind === "staking" ? "нагорода від мережі" : "гроші заблоковані на термін";
  const amt = v => v >= 1e6 ? (v / 1e6).toLocaleString("uk-UA") + " млн" : v.toLocaleString("uk-UA", { maximumFractionDigits: 6 });

  const visible = () => (st.data?.offers || []).filter(o => o.coin === st.coin && (st.newbie || !o.newbie) &&
    (st.kind === "all" || o.kind === st.kind));

  function coinBest(c) {
    const xs = (st.data?.offers || []).filter(o => o.coin === c && !o.newbie);
    return xs.length ? Math.max(...xs.map(o => o.apr)) : null;
  }

  function row(o, best) {
    const cond = [o.note, !o.note && o.cap && o.cap < 1e9 ? `Ліміт ${amt(o.cap)} ${o.coin}` : "",
      o.min ? `Мін. ${amt(o.min)} ${o.coin}` : ""].filter(Boolean);
    return `<a class="sk-row${best ? " best" : ""}${o.newbie ? " nb" : ""}" href="${esc(o.url)}" target="_blank" rel="noopener nofollow">
      <span class="sk-ex"><i style="--c:${EXC[o.exchange] || "#fff"}"></i><b>${esc(o.exchange)}</b></span>
      <span class="sk-type"><b>${esc(typeTxt(o))}</b><small>${esc(typeSub(o))}</small></span>
      <span class="sk-apr"><b>${pct(o.apr)}</b>${o.base != null ? `<small>базова ${pct(o.base)}</small>` : `<small>річних</small>`}</span>
      <span class="sk-cond">${best ? `<em class="sk-top">Найвища ставка</em>` : ""}${o.newbie ? `<em class="sk-nb">Для нових</em>` : ""}${cond.map(c => `<span>${esc(c)}</span>`).join("") || `<span class="mute">Без особливих умов</span>`}</span>
      <span class="sk-go">Відкрити <svg viewBox="0 0 24 24"><path d="M7 17 17 7M9 7h8v8"/></svg></span>
    </a>`;
  }

  function render() {
    const d = st.data;
    if (!d) return;
    const coins = d.coins.filter(c => d.offers.some(o => o.coin === c));
    if (!st.coin || !coins.includes(st.coin)) st.coin = coins[0];
    const list = visible().sort((a, b) => b.apr - a.apr);
    const top = list.find(o => !o.newbie) || list[0];
    const flex = list.filter(o => o.kind === "flex" && !o.newbie)[0];
    const nbCount = d.offers.filter(o => o.coin === st.coin && o.newbie).length;
    feed.innerHTML = `
      <div class="sk-coins" role="tablist">${coins.map(c => {
        const b = coinBest(c);
        return `<button role="tab" class="sk-coin${c === st.coin ? " on" : ""}" data-coin="${c}" aria-selected="${c === st.coin}"><b>${c}</b><small>${b != null ? "до " + pct(b) : "—"}</small></button>`;
      }).join("")}</div>
      <div class="sk-bar">
        <div class="sk-kinds">${KINDS.map(([k, n]) => `<button class="chip${st.kind === k ? " on" : ""}" data-kind="${k}">${n}</button>`).join("")}</div>
        ${nbCount ? `<button class="chip sk-nbt${st.newbie ? " on" : ""}" data-nb="1" aria-pressed="${st.newbie}" title="Короткі акції з дуже високою ставкою, лише для нових користувачів і на невелику суму">🎁 Акції для нових (${nbCount})</button>` : ""}
      </div>
      ${top ? `<div class="sk-hero">
        <div><small>Найвища ставка на ${esc(st.coin)}</small><b>${pct(top.apr)}</b><span>${esc(top.exchange)} · ${esc(typeTxt(top))}</span></div>
        ${flex && flex !== top ? `<div><small>Найкраща гнучка, без блокування</small><b>${pct(flex.apr)}</b><span>${esc(flex.exchange)}${flex.note ? " · " + esc(flex.note) : ""}</span></div>` : ""}
      </div>` : ""}
      <div class="sk-table">
        <div class="sk-head"><span>Біржа</span><span>Тип</span><span>Ставка, APR</span><span>Умови</span><span></span></div>
        ${list.map(o => row(o, o === top)).join("") || `<p class="sk-empty">Для цього фільтра пропозицій немає.</p>`}
      </div>
      <p class="sk-fine">Ставки річні (APR) і змінюються щодня, а гнучкі навіть щогодини. Підвищена ставка зазвичай діє лише на першу частину суми, решта отримує базову. Перед вкладенням перевір умови на сторінці біржі. Це не фінансова порада.</p>`;
  }

  feed.addEventListener("click", e => {
    const c = e.target.closest("[data-coin]"), k = e.target.closest("[data-kind]"), n = e.target.closest("[data-nb]");
    if (c) st.coin = c.dataset.coin;
    else if (k) st.kind = k.dataset.kind;
    else if (n) st.newbie = !st.newbie;
    else return;
    render();
  });

  const load = () => fetch("data/staking.json?v=" + Math.floor(Date.now() / 6e5))
    .then(r => r.ok ? r.json() : Promise.reject())
    .then(d => {
      st.data = d; render();
      if (upd && d.generated) {
        const ok = Object.entries(d.sources || {}).filter(([, s]) => s.ok).map(([n]) => n);
        upd.textContent = `Оновлено ${hm.format(new Date(d.generated))} · ${ok.join(", ")}`;
      }
    })
    .catch(() => { feed.innerHTML = `<p class="sk-empty">Не вдалося завантажити ставки. Спробуй оновити сторінку трохи пізніше.</p>`; });
  load();
  setInterval(load, 10 * 60 * 1000);
})();
