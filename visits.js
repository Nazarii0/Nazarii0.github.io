/* Лічильники відвідувань внизу ліворуч на головній: зверху «сьогодні», знизу «всього». Безкоштовний сервіс Abacus, без акаунта.
   Всього: один візит за сесію браузера. Сьогодні: окремий лічильник на кожну дату (за київським часом), один візит на браузер за день. */
(() => {
  const home = document.getElementById("p-home");
  if (!home) return;
  const eye = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M1.5 12S5.5 4.5 12 4.5 22.5 12 22.5 12 18.5 19.5 12 19.5 1.5 12 1.5 12z"/><circle cx="12" cy="12" r="3.2"/></svg>`;
  const sun = `<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>`;
  const box = document.createElement("div");
  box.className = "visits-box";
  box.innerHTML = `<div class="visits" title="Скільки разів відвідали сайт сьогодні">${sun}<b data-k="day">…</b><small>сьогодні</small></div>`
    + `<div class="visits" title="Скільки разів відвідували сайт за весь час">${eye}<b data-k="all">…</b><small>всього</small></div>`;
  home.appendChild(box);
  const API = "https://abacus.jasoncameron.dev", NS = "cryptoksix-github-io";
  const day = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Kyiv" }).format(new Date()); // 2026-12-03
  const DAYKEY = "day-" + day;
  // коротко: 999 → 999, 1000 → 1К, 1150 → 1,1К, 10 400 → 10К, 1 200 000 → 1,2М
  const short = n => {
    n = Number(n) || 0;
    const f = (v, s) => { const x = v < 10 ? Math.floor(v * 10) / 10 : Math.floor(v); return String(x).replace(".", ",") + s; };
    return n < 1000 ? String(n) : n < 1e6 ? f(n / 1e3, "К") : f(n / 1e6, "М");
  };
  let fresh = false, freshDay = false;
  try { fresh = !sessionStorage.getItem("ck_visit"); if (fresh) sessionStorage.setItem("ck_visit", "1"); } catch (e) {}
  try { freshDay = localStorage.getItem("ck_day") !== day; if (freshDay) localStorage.setItem("ck_day", day); } catch (e) {}
  const get = (path, key) => fetch(`${API}/${path}/${NS}/${key}`, { cache: "no-store" }).then(r => r.ok ? r.json() : Promise.reject(r.status));
  const load = (key, hit, k) => {
    const b = box.querySelector(`b[data-k="${k}"]`);
    const show = d => { if (d && d.value != null) { b.textContent = short(d.value); b.parentNode.title += ": " + Number(d.value).toLocaleString("uk-UA"); return true; } return false; };
    // нового лічильника дня ще може не бути: тоді get дає помилку і ми робимо hit
    get(hit ? "hit" : "get", key)
      .catch(() => get("hit", key))
      .then(d => { if (!show(d)) b.textContent = "—"; })
      .catch(() => { b.textContent = "—"; });
  };
  load(DAYKEY, freshDay, "day");
  load("visits", fresh, "all");
})();
