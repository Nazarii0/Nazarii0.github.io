/* Зелений кружечок під шапкою справа: скільки до наступного оновлення сайту (підказка при наведенні) */
(() => {
  const header = document.querySelector("header");
  if (!header) return;
  const dock = document.createElement("div");
  dock.className = "pulse-dock";
  dock.innerHTML = `<span class="pulse" tabindex="0" role="img"><svg viewBox="0 0 36 36" aria-hidden="true"><circle class="bg" cx="18" cy="18" r="15"/><circle class="fg" cx="18" cy="18" r="15"/><circle class="dot" cx="18" cy="18" r="7"/></svg></span><div class="pulse-tip"><b>…</b><small></small></div>`;
  header.append(dock);
  const el = dock.querySelector(".pulse"), fg = dock.querySelector(".fg"), b = dock.querySelector(".pulse-tip b"), sm = dock.querySelector(".pulse-tip small");
  const C = 2 * Math.PI * 15; fg.style.strokeDasharray = C;
  const hm = new Intl.DateTimeFormat("uk-UA", { hour: "2-digit", minute: "2-digit" });
  let checked = null, every = 120, lastPoll = 0;

  const load = () => {
    lastPoll = Date.now();
    return fetch("data/status.json?t=" + Math.floor(Date.now() / 6e4), { cache: "no-cache" })
      .then(r => r.ok ? r.json() : Promise.reject())
      .catch(() => fetch("data/promos.json?v=" + Math.floor(Date.now() / 6e5)).then(r => r.json()).then(d => ({ checked: d.generated })))
      .then(d => { const c = new Date(d.checked); if (!checked || c > checked) checked = c; every = d.every_min || 120; tick(); })
      .catch(() => {});
  };

  const tick = () => {
    if (!checked) return;
    const now = Date.now(), period = every * 6e4;
    const next = checked.getTime() + period, left = next - now;
    let frac;
    if (left > 0) {
      b.textContent = `До оновлення сайту ${Math.ceil(left / 6e4)} хв`;
      frac = 1 - left / period;
      dock.classList.remove("due");
    } else {
      b.textContent = "Сайт оновлюється…";
      frac = 1;
      dock.classList.add("due");
      if (now - lastPoll > 120000) load(); // GitHub інколи запускає з затримкою: перевіряємо кожні 2 хв
    }
    const age = Math.round((now - checked) / 6e4);
    sm.textContent = `Останнє оновлення о ${hm.format(checked)} (${age < 1 ? "щойно" : age + " хв тому"}). Оновлюється само кожні 2 години.`;
    fg.style.strokeDashoffset = C * (1 - Math.min(1, Math.max(0, frac)));
    el.setAttribute("aria-label", b.textContent);
  };
  load(); setInterval(tick, 15000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
})();
