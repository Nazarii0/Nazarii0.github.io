/* Меню на телефоні гортається вбік: стрілки по краях і шкала під ним показують, де ти зараз */
(() => {
  const wrap = document.querySelector(".navwrap"), nav = document.getElementById("nav");
  if (!wrap || !nav) return;
  const thumb = wrap.querySelector(".nav-track i");
  const upd = () => {
    const max = nav.scrollWidth - nav.clientWidth, x = nav.scrollLeft;
    wrap.classList.toggle("fits", max <= 2);
    wrap.classList.toggle("at-start", x <= 2);
    wrap.classList.toggle("at-end", x >= max - 2);
    if (!thumb || max <= 2) return;
    const track = thumb.parentElement.clientWidth, w = Math.max(28, track * nav.clientWidth / nav.scrollWidth);
    thumb.style.width = w + "px";
    thumb.style.transform = `translateX(${(track - w) * x / max}px)`;
  };
  const step = d => nav.scrollBy({ left: d * nav.clientWidth * 0.7 });
  wrap.querySelector(".nav-arr.l")?.addEventListener("click", () => step(-1));
  wrap.querySelector(".nav-arr.r")?.addEventListener("click", () => step(1));
  nav.addEventListener("scroll", upd, { passive: true });
  addEventListener("resize", upd);
  // вибраний розділ підкручуємо в поле зору
  const toActive = () => { const a = nav.querySelector("a.on"); if (a && nav.scrollWidth > nav.clientWidth) nav.scrollTo({ left: a.offsetLeft - (nav.clientWidth - a.offsetWidth) / 2 }); upd(); };
  addEventListener("hashchange", () => setTimeout(toActive, 30));
  addEventListener("load", upd);
  setTimeout(toActive, 50); upd();
})();
/* Змійка: малюємо лінію: над кнопкою, вниз у проміжку, під наступною, вгору... */
(() => {
  const nav = document.getElementById("nav");
  if (!nav) return;
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg"); svg.classList.add("nav-weave"); svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(NS, "path"); svg.append(path); nav.prepend(svg);
  const draw = () => {
    const links = [...nav.querySelectorAll("a")];
    const last = links[links.length - 1], W = last.offsetLeft + last.offsetWidth, H = nav.clientHeight;
    svg.setAttribute("width", W); svg.setAttribute("height", H); svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    // точки «квадратної хвилі»: горизонтально вздовж кнопки, у проміжку прямий кут униз/вгору
    const ys = links.map((a, i) => i % 2 ? a.offsetTop + a.offsetHeight + 4 : a.offsetTop - 4);
    const pts = [[links[0].offsetLeft + 4, ys[0]]];
    for (let i = 0; i < links.length - 1; i++) {
      const xc = (links[i].offsetLeft + links[i].offsetWidth + links[i + 1].offsetLeft) / 2;
      pts.push([xc, ys[i]], [xc, ys[i + 1]]);
    }
    const L = links[links.length - 1]; pts.push([L.offsetLeft + L.offsetWidth - 4, ys[ys.length - 1]]);
    // кути заокруглюємо плавно: дуга займає приблизно чверть висоти з кожного боку
    const R = Math.abs(ys[1] - ys[0]) * 0.4 || 6; let d = `M${pts[0][0]} ${pts[0][1]}`;
    for (let i = 1; i < pts.length - 1; i++) {
      const [px, py] = pts[i - 1], [cx, cy] = pts[i], [nx, ny] = pts[i + 1];
      const r1 = Math.min(R, Math.hypot(cx - px, cy - py) / 2), r2 = Math.min(R, Math.hypot(nx - cx, ny - cy) / 2);
      const ax = cx - Math.sign(cx - px) * r1, ay = cy - Math.sign(cy - py) * r1;
      const bx = cx + Math.sign(nx - cx) * r2, by = cy + Math.sign(ny - cy) * r2;
      d += `L${ax} ${ay}Q${cx} ${cy} ${bx} ${by}`;
    }
    d += `L${pts[pts.length - 1][0]} ${pts[pts.length - 1][1]}`;
    path.setAttribute("d", d);
  };
  addEventListener("resize", draw); addEventListener("load", draw);
  if (window.ResizeObserver) { const ro = new ResizeObserver(draw); nav.querySelectorAll("a").forEach(a => ro.observe(a)); }
  document.fonts?.ready.then(draw); setTimeout(draw, 60);
})();
