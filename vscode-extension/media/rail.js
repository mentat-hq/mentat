// Turn rail shaping (worm and dots) and the themed tooltip, shared by the chat panel, the worker page and the Settings tab.
// Segments widen, brighten and wiggle toward the newest turn.
function shapeWorm(dots) {
  const nd = dots.length;
  for (let i = 0; i < nd; i++) {
    const t = nd > 1 ? i / (nd - 1) : 1;
    dots[i].style.setProperty("--w", (3 + t * 5).toFixed(1) + "px");
    dots[i].style.setProperty("--o", (0.35 + t * 0.45).toFixed(2));
    dots[i].style.setProperty("--dx", (Math.sin(i * 0.65) * 1.8).toFixed(2) + "px");
  }
}

// Dots style: older turns (the top 40%) fade and stretch into thin dashes, newer turns are round dots
// (the Antigravity look). Short chats (under 8 dots) stay all round. Widths stay even (4 or 6px) so every
// dot sits on whole pixels in the 12px rail column: an odd width lands on a half pixel and looks off-centre.
function shapeDots(dots) {
  const nd = dots.length;
  for (let i = 0; i < nd; i++) {
    const t = nd > 1 ? i / (nd - 1) : 1;
    const k = nd >= 8 && t < 0.4 ? (0.4 - t) / 0.4 : 0;  // 1 = oldest, 0 = round
    dots[i].style.setProperty("--dw", (k > 0.2 ? 4 : 6) + "px");
    dots[i].style.setProperty("--dh", Math.round(6 + 5 * k) + "px");
    dots[i].style.setProperty("--o", (0.2 + 0.3 * t).toFixed(2));
  }
}

// Themed tooltip: every hover hint in mentat's pages is data-tip="...", never the title attribute (the native tooltip is the
// OS's grey box, unthemed and invisible in screenshots; scripts/webcheck.mjs fails on a title attribute). One
// floating div follows the hovered or keyboard-focused element, below it (above when there is no room), clamped
// inside the panel. Text keeps its line breaks.
(function () {
  if (typeof document === "undefined" || window.__mTip) return;
  let tip = null, cur = null, timer = 0, warmUntil = 0;
  const make = () => {
    tip = document.createElement("div");
    tip.className = "m-tip"; tip.id = "mTip"; tip.setAttribute("role", "tooltip");
    document.body.appendChild(tip);
  };
  function place(el) {
    const r = el.getBoundingClientRect(), W = innerWidth, H = innerHeight, gap = 6;
    tip.style.left = "0px"; tip.style.top = "0px";
    const w = tip.offsetWidth, h = tip.offsetHeight;
    let x = Math.round(r.left + r.width / 2 - w / 2), y = Math.round(r.bottom + gap);
    if (y + h > H - 4 && r.top - gap - h >= 4) y = Math.round(r.top - gap - h);
    x = Math.max(4, Math.min(x, W - w - 4)); y = Math.max(4, Math.min(y, H - h - 4));
    tip.style.left = x + "px"; tip.style.top = y + "px";
  }
  function show(el) {
    const t = el.dataset.tip;
    if (!t || !el.isConnected) return hide();
    if (!tip) make();
    tip.textContent = t; tip.classList.add("on"); cur = el;
    el.setAttribute("aria-describedby", "mTip");
    place(el);
  }
  function hide() {
    clearTimeout(timer);
    if (cur) { cur.removeAttribute("aria-describedby"); warmUntil = Date.now() + 400; }
    cur = null;
    if (tip) tip.classList.remove("on");
  }
  function arm(el) {
    if (el === cur) return;
    clearTimeout(timer);
    if (cur) { cur.removeAttribute("aria-describedby"); cur = null; }
    timer = setTimeout(() => show(el), Date.now() < warmUntil || (tip && tip.classList.contains("on")) ? 0 : 450);
  }
  const target = (n) => (n && n.closest ? n.closest("[data-tip]") : null);
  document.addEventListener("mouseover", (e) => { const el = target(e.target); if (el) arm(el); else if (cur || timer) hide(); }, true);
  document.addEventListener("mouseout", (e) => { if (!e.relatedTarget) hide(); }, true);
  document.addEventListener("focusin", (e) => { const el = target(e.target); if (el && e.target.matches(":focus-visible")) arm(el); }, true);
  document.addEventListener("focusout", hide, true);
  for (const ev of ["mousedown", "keydown", "wheel", "scroll", "blur", "resize"]) (ev === "blur" || ev === "resize" ? window : document).addEventListener(ev, hide, true);
  window.__mTip = { show, hide };
})();
