// «Виводні $ за реєстрацію»: картки банків із data/bonus.json, фільтр і віконце «Швидкі деталі»
(() => {
  const feed = document.getElementById("bonusFeed");
  if (!feed) return;
  const esc = s => String(s ?? "").replace(/[&<>"']/g, m => "&#" + m.charCodeAt(0) + ";");
  const CATS = {
    reg: { n: "За реєстрацію", s: "За реєстрацію", c: "var(--grn)" },
    tx: { n: "Витратити 100 грн карткою", s: "Витратити 100 грн карткою", c: "var(--blue)" },
    spend: { n: "Витратити ~500 грн", s: "Витратити ~500 грн", c: "var(--yel)" },
  };
  let banks = [], tips = [], cur = "all";
  const link = b => /^https?:\/\//.test(b.ref || "") ? b.ref : "https://t.me/+5u8c4GeHQU9mZjEy";
  const refAttr = (x, id) => /^https?:\/\//.test(x.ref || "") ? ` data-ref="${esc(id)}"` : ""; // для refs.js: лише справжні рефки
  const icon = (b, cls = "bn-ic") => `<img class="${cls}" src="${esc(b.icon)}" alt="${esc(b.name)}" width="48" height="48" loading="lazy" referrerpolicy="no-referrer" onerror="this.outerHTML='<span class=&quot;${cls} txt&quot;>${esc(b.name[0])}</span>'">`;
  const card = b => {
    const cat = CATS[b.cat];
    return `<article class="bn">${b.age ? `<span class="bn-age${b.age < 18 ? " young" : ""}" title="Можна з ${b.age} років">${b.age}+</span>` : ""}
      <div class="bn-top">${icon(b)}<div class="bn-name"><b>${esc(b.name)}</b><small>${esc(b.app)}</small></div></div>
      <div class="bn-sum${b.bonus ? "" : " na"}"><span>${esc(b.bonusText)}</span><small>${esc(b.sub || (b.bonus ? "тобі на картку" : "умови уточнюються"))}</small></div>
      ${cat ? `<span class="bn-cat" style="--t:${cat.c}">${esc(b.catText || cat.s)}</span>` : `<span class="bn-cat" style="--t:var(--mute)">Скоро</span>`}
      <div class="bn-go"><button class="pill ghost bn-q" type="button" data-id="${esc(b.id)}">Деталі реєстрації</button><a class="pill"${refAttr(b, b.id)} href="${esc(link(b))}" target="_blank" rel="noopener">Забрати</a></div>
    </article>`;
  };
  const render = () => {
    const list = cur === "all" ? banks : banks.filter(b => b.cat === cur);
    const cnt = k => k === "all" ? banks.length : banks.filter(b => b.cat === k).length;
    const chips = [["all", "Всі"], ["reg", CATS.reg.n]]
      .map(([k, n]) => `<button class="chip${k === cur ? " on" : ""}" type="button" data-cat="${k}">${esc(n)} <small>${cnt(k)}</small></button>`).join("");
    const total = banks.reduce((s, b) => s + (b.bonus || 0), 0);
    const banner = `<div class="bn-total"><b>${total.toLocaleString("uk-UA")} грн</b><small>за реєстрацію в усіх ${banks.length} банках нижче</small></div>`;
    const tb = document.getElementById("bonusTotal"); if (tb) tb.innerHTML = banner;
    feed.innerHTML = `${tb ? "" : banner}<div class="bn-bar">${chips}</div>
      <div class="bn-grid">${list.length ? list.map(card).join("") : `<div class="pr-empty">У цій категорії поки нічого нема</div>`}</div>
      ${tips.length ? `<div class="bn-tips"><h3>Поради</h3><ol>${tips.map(t => `<li>${esc(t)}</li>`).join("")}</ol></div>` : ""}
      <a class="bn-chat big" href="https://t.me/+Um1iJJX9Kmw3Mjdi" target="_blank" rel="noopener"><b>💬 Щось незрозуміло?</b><span>Запитай у чаті мого каналу, підкажемо →</span></a>
      <p class="bn-fine">Умови банки час від часу міняють, перед реєстрацією перевір їх у застосунку. Бонуси оподатковуються (ПДФО і військовий збір).</p>`;
  };
  const close = () => document.querySelectorAll(".bn-pop,.bn-pop-bg").forEach(e => e.remove());
  const open = id => {
    const b = banks.find(x => x.id === id); if (!b) return;
    close();
    const cat = CATS[b.cat];
    const bg = document.createElement("div"); bg.className = "bn-pop-bg"; bg.onclick = close;
    const p = document.createElement("div"); p.className = "bn-pop"; p.setAttribute("role", "dialog");
    p.innerHTML = `<div class="bn-top">${icon(b)}<div class="bn-name"><b>${esc(b.name)}</b><small>${cat ? esc(b.catText || cat.n) : "Умови уточнюються"}</small></div><button class="bn-x" type="button" aria-label="Закрити">×</button></div>
      <div class="bn-row"><div><b>Ти отримаєш</b><span>${esc(b.bonusText)}</span></div><div><b>Категорія</b><span>${cat ? esc(b.catText || cat.n) : "Скоро"}</span></div></div>
      <div><h5>Що зробити</h5><ol>${(b.steps || []).map(s => `<li>${esc(s)}</li>`).join("")}</ol></div>
      ${b.note ? `<p class="bn-note">${esc(b.note)}${b.src ? ` <a href="${esc(b.src)}" target="_blank" rel="noopener">Джерело</a>` : ""}</p>` : ""}
      ${b.links && b.links.length ? `<div class="bn-links">${b.links.map(l => `<a class="pill" data-ref="${esc(l.id || b.id)}" href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.t)} →</a>`).join("")}</div>` : `<a class="pill"${refAttr(b, b.id)} href="${esc(link(b))}" target="_blank" rel="noopener" style="justify-content:center">Забрати бонус →</a>`}
      <a class="bn-chat" href="https://t.me/+Um1iJJX9Kmw3Mjdi" target="_blank" rel="noopener">💬 Щось незрозуміло? Запитай у чаті →</a>`;
    p.querySelector(".bn-x").onclick = close;
    document.body.append(bg, p);
  };
  feed.addEventListener("click", e => {
    const c = e.target.closest("[data-cat]"); if (c) { cur = c.dataset.cat; render(); return; }
    const q = e.target.closest(".bn-q"); if (q) open(q.dataset.id);
  });
  addEventListener("keydown", e => { if (e.key === "Escape") close(); });
  addEventListener("hashchange", close);
  feed.innerHTML = `<div class="bn-grid">${'<div class="sk" style="height:200px"></div>'.repeat(8)}</div>`;
  fetch("data/bonus.json?v=" + Math.floor(Date.now() / 6e5), { cache: "no-cache" })
    .then(r => r.json())
    .then(d => { tips = d.tips || []; banks = (d.banks || []).sort((a, b) => (b.bonus || 0) - (a.bonus || 0)); render(); })
    .catch(() => { feed.innerHTML = `<div class="pr-empty">Не вдалося завантажити список. Онови сторінку.</div>`; });
})();
