/* Кліки по кнопках із реф-посиланнями (Виводні $, Криптокарти). Сервіс Abacus, як у visits.js.
   Рахуємо посилання з атрибутом data-ref="<id банку чи картки>". Одна людина (браузер) = один клік на банк за день (за Києвом),
   бо ми самі радимо натискати «Забрати» двічі.
   Ключі: ref-all (всього), refday-YYYY-MM-DD (за день), ref-<id> (по кожному банку). На сайті числа не показуємо. */
(() => {
  const API = "https://abacus.jasoncameron.dev", NS = "cryptoksix-github-io";
  const today = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Kyiv" }).format(new Date());
  const seen = {};
  const first = (id, day) => {
    if (seen[id] === day) return false;
    seen[id] = day;
    try { if (localStorage.getItem("ck_ref_" + id) === day) return false; localStorage.setItem("ck_ref_" + id, day); } catch (e) {}
    return true;
  };
  const hit = key => fetch(`${API}/hit/${NS}/${key}`, { cache: "no-store", keepalive: true }).catch(() => {});
  const onClick = e => {
    if (e.type === "auxclick" && e.button !== 1) return; // середня кнопка миші теж відкриває посилання
    const a = e.target.closest && e.target.closest("a[data-ref]");
    if (!a) return;
    const id = a.dataset.ref, day = today();
    if (!first(id, day)) return;
    hit("ref-all"); hit("refday-" + day); hit("ref-" + id);
  };
  document.addEventListener("click", onClick, true);
  document.addEventListener("auxclick", onClick, true);
})();
