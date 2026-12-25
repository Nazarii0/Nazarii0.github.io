// «Криптокарти»: картки з data/cards.json у стилі розділу «Виводні $» (класи з bonus.css)
(() => {
  const feed = document.getElementById("cardsFeed");
  if (!feed) return;
  const esc = s => String(s ?? "").replace(/[&<>"']/g, m => "&#" + m.charCodeAt(0) + ";");
  let list = [];
  const link = c => /^https?:\/\//.test(c.ref || "") ? c.ref : "https://t.me/+5u8c4GeHQU9mZjEy";
  const a = (url, cls, text, ref) => /^#/.test(url) ? `<a class="${cls}" href="${esc(url)}">${text}</a>` : `<a class="${cls}"${ref ? ` data-ref="${esc(ref)}"` : ""} href="${esc(url)}" target="_blank" rel="noopener">${text}</a>`;
  const icon = c => `<img class="bn-ic" src="${esc(c.icon)}" alt="${esc(c.name)}" width="48" height="48" loading="lazy" referrerpolicy="no-referrer" onerror="this.outerHTML='<span class=&quot;bn-ic txt&quot;>${esc(c.name[0])}</span>'">`;
  const card = c => `<article class="bn">${c.age ? `<span class="bn-age${c.age < 18 ? " young" : ""}" title="Можна з ${c.age} років">${c.age}+</span>` : ""}
      <div class="bn-top">${icon(c)}<div class="bn-name"><b>${esc(c.name)}</b><small>${esc(c.app)}</small></div></div>
      <div class="bn-sum"><span>${esc(c.bonusText)}</span><small>${esc(c.sub || "тобі на картку")}</small></div>
      ${c.catText ? `<span class="bn-cat" style="--t:var(--blue)">${esc(c.catText)}</span>` : ""}
      <div class="bn-go"><button class="pill ghost bn-q" type="button" data-id="${esc(c.id)}">Як отримати</button>${a(link(c), "pill", "Забрати", c.ref && c.id)}</div>
    </article>`;
  const close = () => document.querySelectorAll(".bn-pop,.bn-pop-bg").forEach(e => e.remove());
  const open = id => {
    const c = list.find(x => x.id === id); if (!c) return;
    close();
    const bg = document.createElement("div"); bg.className = "bn-pop-bg"; bg.onclick = close;
    const p = document.createElement("div"); p.className = "bn-pop"; p.setAttribute("role", "dialog");
    p.innerHTML = `<div class="bn-top">${icon(c)}<div class="bn-name"><b>${esc(c.name)}</b><small>${esc(c.catText || c.app)}</small></div><button class="bn-x" type="button" aria-label="Закрити">×</button></div>
      <div class="bn-row"><div><b>Ти отримаєш</b><span>${esc(c.bonusText)}</span></div><div><b>Умова</b><span>${esc(c.catText || "—")}</span></div></div>
      <div><h5>Що зробити</h5><ol>${(c.steps || []).map(s => `<li>${esc(s)}</li>`).join("")}</ol></div>
      ${c.note ? `<p class="bn-note">${esc(c.note)}</p>` : ""}
      <div class="bn-links">${(c.links && c.links.length ? c.links : [{ t: "Забрати", url: link(c) }]).map(l => a(l.url, "pill", esc(l.t) + " →", c.ref && (l.id || c.id))).join("")}</div>
      <a class="bn-chat" href="https://t.me/+Um1iJJX9Kmw3Mjdi" target="_blank" rel="noopener">💬 Щось незрозуміло? Запитай у чаті →</a>`;
    p.querySelector(".bn-x").onclick = close;
    p.querySelectorAll('a[href^="#"]').forEach(x => x.addEventListener("click", close));
    document.body.append(bg, p);
  };
  feed.addEventListener("click", e => { const q = e.target.closest(".bn-q"); if (q) open(q.dataset.id); });
  addEventListener("keydown", e => { if (e.key === "Escape") close(); });
  addEventListener("hashchange", close);
  feed.innerHTML = `<div class="bn-grid">${'<div class="sk" style="height:200px"></div>'.repeat(4)}</div>`;
  fetch("data/cards.json?v=" + Math.floor(Date.now() / 6e5), { cache: "no-cache" })
    .then(r => r.json())
    .then(d => {
      list = d.cards || [];
      feed.innerHTML = `<div class="bn-grid">${list.length ? list.map(card).join("") : `<div class="pr-empty">Картки скоро зʼявляться</div>`}</div>
        <a class="bn-chat big" href="https://t.me/+Um1iJJX9Kmw3Mjdi" target="_blank" rel="noopener"><b>💬 Щось незрозуміло?</b><span>Запитай у чаті мого каналу, підкажемо →</span></a>
        <p class="bn-fine">Умови картки час від часу міняються, перед реєстрацією перевір їх у застосунку.</p>`;
    })
    .catch(() => { feed.innerHTML = `<div class="pr-empty">Не вдалося завантажити список. Онови сторінку.</div>`; });
})();
