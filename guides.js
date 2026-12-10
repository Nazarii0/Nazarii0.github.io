// «Гайди»: картки мого софту з data/guides.json. Поле video: посилання на YouTube-інструкцію.
(() => {
  const feed = document.getElementById("guideFeed");
  if (!feed) return;
  const esc = s => String(s ?? "").replace(/[&<>"']/g, m => "&#" + m.charCodeAt(0) + ";");
  const yt = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="#ff2b22" d="M23 7.2a3 3 0 0 0-2.1-2.1C19 4.6 12 4.6 12 4.6s-7 0-8.9.5A3 3 0 0 0 1 7.2 31 31 0 0 0 .5 12a31 31 0 0 0 .5 4.8 3 3 0 0 0 2.1 2.1c1.9.5 8.9.5 8.9.5s7 0 8.9-.5a3 3 0 0 0 2.1-2.1 31 31 0 0 0 .5-4.8 31 31 0 0 0-.5-4.8z"/><path fill="#fff" d="m9.7 15.1 5.8-3.1-5.8-3.1z"/></svg>';
  const card = s => `<article class="gd">
      <div class="gd-top"><span class="gd-ic">${esc(s.icon || "🛠")}</span><div class="gd-name"><b>${esc(s.name)}</b><small>${esc(s.app)}</small></div></div>
      <p>${esc(s.desc)}</p>
      ${s.tag ? `<span class="gd-tag">${esc(s.tag)}</span>` : ""}
      <div class="gd-go">
        ${/^https?:\/\//.test(s.video || "") ? `<a class="pill ghost yt" href="${esc(s.video)}" target="_blank" rel="noopener">${yt}Інструкція по встановленню</a>` : `<button class="pill ghost yt gd-nov" type="button">${yt}Інструкція по встановленню</button>`}
        <a class="pill" href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.urlText || "Відкрити")}</a>
      </div>
    </article>`;
  feed.addEventListener("click", e => {
    if (!e.target.closest(".gd-nov")) return;
    const t = document.getElementById("toast"); if (!t) return;
    t.textContent = "Відеоінструкція зовсім скоро"; t.classList.add("show");
    setTimeout(() => t.classList.remove("show"), 1800);
  });
  fetch("data/guides.json?v=" + Math.floor(Date.now() / 6e5), { cache: "no-cache" })
    .then(r => r.json())
    .then(d => {
      const soft = d.soft || [];
      feed.innerHTML = `<h3 class="gd-h">Мій софт</h3><div class="gd-grid">${soft.map(card).join("")}</div>
        <p class="gd-soon">Скоро тут зʼявляться покрокові гайди. Поки заглянь у <a href="#bonus">Виводні $</a>, <a href="#promo">Промки</a> чи <a href="#ico">ICO</a>.</p>`;
    })
    .catch(() => { feed.innerHTML = `<div class="pr-empty">Не вдалося завантажити, онови сторінку</div>`; });
})();
