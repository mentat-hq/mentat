// The scroll area of a chat: no scrollbar, sticks to the bottom unless the person scrolls up, and the turn rail (one
// dot per turn, rail.js shapes them) with the jump-to-latest arrow at its end. It measures and scrolls, so it works on
// the elements themselves. Call flush() before it when the views have just changed.
export interface Scroller {
  log: HTMLElement;
  rail: HTMLElement;
  dots: HTMLElement;
  /** Draws the rail for the turns there are now. */
  sync(): void;
  syncSoon(): void;
  /** Fits the room that still() keeps, then to the bottom if the person hasn't scrolled away, or in any case with force. */
  scroll(force?: boolean): void;
  toLatestSoon(): void;
  /** Makes a change that takes height out of the chat without moving what stays: the room is kept until new text fills it. */
  still(change: () => void): void;
  /** Gives that room back, for another chat. */
  release(): void;
  syncJump(): void;
  /** Whether it sticks to the bottom. */
  auto: boolean;
  /** Forgets the turn picked on the rail. */
  unpin(): void;
  /** To the turn before the one being read (-1), or the next (1). */
  step(by: -1 | 1): void;
}

function part(rail: HTMLElement, selector: string): HTMLElement {
  const el = rail.querySelector<HTMLElement>(selector);
  if (!el) throw new Error("the turn rail has no " + selector);
  return el;
}

/** opts.turns: selector of the elements the rail marks as turns (default: the person's messages).
 *  opts.keep: an element that sticking to the end must not push out at the top. It stops there instead. */
export function scroller(log: HTMLElement, opts: { rail: HTMLElement; turns?: string; keep?: () => HTMLElement | null }): Scroller {
  const rail = opts.rail;
  log.classList.add("chat-log");
  const dots = part(rail, ".turn-dots"), jump = part(rail, ".jump-latest");
  const turnSel = opts.turns || ".msg.user";
  let auto = true, active = 0;  // active: the turn being read
  let pinned: number | null = null;  // turn index picked on the rail; cleared when the person scrolls by hand
  const turns = () => Array.from(log.querySelectorAll<HTMLElement>(turnSel));
  function turnLabel(t: HTMLElement | undefined) {
    let x = String((t && (t.dataset.turn || t.dataset.tip || t.textContent)) || "").replace(/\s+/g, " ").trim();
    if (x.length > 60) x = x.slice(0, 60).replace(/\s+\S*$/, "") + "…";
    return x || "Jump to this turn";
  }

  // One dot per turn; past what fits in ~85% of the chat's height, each dot stands for a range of turns.
  function sync() {
    const ts = turns();
    const n = ts.length;
    const lr = log.getBoundingClientRect();
    // Under 40px (a long draft in a short panel) even two dots and the arrow spill out of the chat: hide the rail.
    const on = n >= 2 && lr.height >= 40;
    rail.classList.toggle("on", on);
    if (!on) { dots.innerHTML = ""; dots.dataset.key = ""; return; }
    // Fit the rail (dots + the jump-to-latest arrow slot) inside the visible chat, not the whole window: centred
    // on the window, a long chat ran under the composer and the arrow covered the last dot.
    rail.style.top = Math.round(lr.top + lr.height / 2) + "px";
    // In the strip left of the text. The CSS says how wide that is, so no breakpoint is repeated here.
    const pad = parseFloat(getComputedStyle(log).paddingLeft) || 0;
    rail.style.left = Math.round(lr.left + Math.max(5, pad - 20)) + "px";
    const cls = document.body.classList, pitch = cls.contains("rail-dots") ? 10 : cls.contains("rail-stars") ? 12 : cls.contains("rail-resonance") ? 8 : 9;  // dot + gap per style
    const maxDots = Math.max(2, Math.floor((lr.height * 0.85 - 28) / pitch));
    const per = Math.ceil(n / maxDots);
    const key = n + ":" + per;
    if (dots.dataset.key !== key) {
      dots.dataset.key = key;
      dots.innerHTML = "";
      for (let a = 0; a < n; a += per) {
        const b = Math.min(n, a + per) - 1;
        const d = document.createElement("button");
        d.className = "turn-dot" + (per > 1 ? " range" : "");
        // The tooltip is what the person asked in that turn (one line, ~60 chars), not a bare turn number.
        d.dataset.tip = turnLabel(ts[a]) + (b > a ? "  (+" + (b - a) + " more)" : "");
        d.setAttribute("aria-label", d.dataset.tip);
        d.onclick = () => {
          const t = turns()[a];
          // The clicked turn stays selected until the person scrolls by hand. Without this, a short turn
          // scrolled to the top let the next turn cross the 35% line and the rail selected the turn below.
          pinned = a;
          if (t) t.scrollIntoView({ behavior: "smooth", block: "start" });
          sync();
        };
        dots.appendChild(d);
      }
      shapeMarks(dots.children);
    }
    // The reading line sits 35% down the view, and slides to the very top as the chat reaches its start and to the
    // very bottom as it reaches its end. So the first and last turns are reachable and the selection moves one turn
    // at a time; a hard "at the bottom = last turn" rule made it jump several dots or sit still (issue 312).
    const left = Math.max(0, log.scrollHeight - log.scrollTop - log.clientHeight);
    const span = Math.max(1, log.clientHeight);
    let f = 0.35;
    if (log.scrollTop < span) f = 0.35 * (log.scrollTop / span);
    if (left < span) f = Math.max(f, 0.35 + 0.65 * (1 - left / span));
    const mid = log.scrollTop + log.clientHeight * f;
    let activeIdx = 0;
    if (pinned !== null && pinned < n) {
      activeIdx = pinned;
    } else if (left <= 4) {
      activeIdx = n - 1;
    } else {
      // offsetTop is relative to the offset parent; measure against the log's own top instead.
      const top0 = lr.top - log.scrollTop;
      for (const [i, t] of ts.entries()) { if (t.getBoundingClientRect().top - top0 <= mid) activeIdx = i; else break; }
    }
    active = activeIdx;
    const activeDot = Math.floor(activeIdx / per);
    Array.from(dots.children).forEach((d, i) => d.classList.toggle("active", i === activeDot));
    // The top of the rail fades out (rail.css mask). Scrolled near the top, the active turn sat in that fade and
    // the rail showed no position at all, so the fade is dropped while the active dot is in its zone.
    dots.classList.toggle("no-fade", activeDot < Math.ceil(dots.children.length * 0.2));
  }
  function step(by: -1 | 1) {
    const ts = turns(), here = ts[active];
    // Its own message first, when only its answer is in view.
    const over = pinned === null && here !== undefined && here.getBoundingClientRect().bottom < log.getBoundingClientRect().top;
    const to = by < 0 && over ? active : Math.max(0, Math.min(ts.length - 1, active + by));
    if (!ts[to]) return;
    pinned = active = to;
    ts[to].scrollIntoView({ behavior: "smooth", block: "start" });
    sync();
  }
  let raf = 0;
  function syncSoon() {
    if (raf) return;
    raf = requestAnimationFrame(() => { raf = 0; sync(); });
  }
  function syncJump() { jump.classList.toggle("on", log.scrollHeight - log.scrollTop - log.clientHeight > 120); }
  jump.onclick = () => { auto = true; log.scrollTo({ top: log.scrollHeight, behavior: "smooth" }); };
  // Stick to the bottom unless the person scrolled away. A scroll caused by the view itself resizing (reload,
  // hidden -> visible, composer growing) must not unstick it.
  let lastH = log.clientHeight;
  for (const ev of ["wheel", "touchmove", "keydown", "mousedown"]) {
    log.addEventListener(ev, () => { if (pinned !== null) { pinned = null; syncSoon(); } }, { passive: true });
  }
  log.addEventListener("scroll", () => {
    const resized = log.clientHeight !== lastH;
    lastH = log.clientHeight;
    if (!resized) { auto = (log.scrollHeight - log.scrollTop - log.clientHeight) < 40; if (Math.abs(log.scrollTop - keptAt) > 1) keptAt = -1; }
    syncSoon();
    syncJump();
  }, { passive: true });
  let held = 0;  // the scroll position that still() keeps
  const room = (px: number) => { log.classList.toggle("held", px > 0); log.style.setProperty("--held", px + "px"); };
  function fitRoom() {
    if (!held) { if (log.classList.contains("held")) room(0); return; }
    const view = log.clientHeight, top = log.scrollTop;
    room(view);  // so that the chat is higher than the view, and scrollHeight says how high
    const chat = log.scrollHeight - view;
    held = Math.min(held, Math.max(0, chat - 80));  // the end of the chat stays in view, however much went
    const left = held && Math.max(0, Math.ceil(held + view - chat));
    room(left);
    log.scrollTop = left ? Math.min(top, held) : top;
    if (!left) held = 0;
  }
  function release() { held = 0; room(0); }
  function still(change: () => void) {
    log.style.setProperty("--held-gap", "-" + (getComputedStyle(log).rowGap || "0px"));  // the room is no item of its own
    held = log.scrollTop;
    if (held) room(log.scrollHeight);
    change();
    log.scrollTop = held;
    fitRoom();
    syncJump();
  }
  let keptAt = -1;  // where opts.keep stopped it, until the person scrolls
  function scroll(force?: boolean) {
    fitRoom();
    if (force || auto) {
      log.scrollTop = log.scrollHeight;
      const keep = log.clientHeight ? opts.keep?.() : null;  // hidden, nothing has a place yet: the observer below comes back
      const out = keep ? log.getBoundingClientRect().top + 10 - keep.getBoundingClientRect().top : 0;
      if (out > 0) { log.scrollTop -= out; auto = false; keptAt = log.scrollTop; }
    }
    syncJump();
  }
  function toLatestSoon() {
    auto = true;
    scroll(true);
    requestAnimationFrame(() => scroll());
    setTimeout(() => scroll(), 120);
    setTimeout(() => scroll(), 500);
  }
  new ResizeObserver(() => { lastH = log.clientHeight; if (auto || (keptAt >= 0 && opts.keep?.())) scroll(true); syncSoon(); }).observe(log);
  window.addEventListener("resize", syncSoon);
  return {
    log, rail, dots, sync, syncSoon, scroll, toLatestSoon, still, release, syncJump,
    get auto() { return auto; }, set auto(v) { auto = !!v; },
    unpin() { pinned = null; },
    step,
  };
}
