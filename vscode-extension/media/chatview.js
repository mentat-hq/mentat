"use strict";
// Shared chat parts (window.mentatChat). The main chat (panel.js) and the worker transcript (worker.js) are both
// built from these, so they cannot drift apart: a fix here shows in both.
//   scroller(log, opts): the scroll area. No scrollbar, sticks to the bottom unless the person scrolls up, the turn
//     rail (one dot per turn, rail.js shapes them) with the jump-to-latest arrow at its end.
//   ring(), modelIcon(): the context ring and the mark for a model's family.
//   live(): the one-line live status (sigil, what it is doing, detail, elapsed time).
//   composer(opts): the composer card (textarea, bar, send button) in its .composer-wrap.
//   msg(cls, text): a chat message element (.msg.user / .msg.assistant).
(function () {
  const JUMP_SVG = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3.5 6 8 10.5 12.5 6"/></svg>';
  const SIGIL_SVG = '<svg class="work-icon active" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="butt"><g transform="rotate(-45 12 12)"><path d="M22 7 H10 Q7 7 7 10 V17"/><path d="M2 17 H14 Q17 17 17 14 V7"/></g></svg>';
  const CARET_SVG = '<svg class="live-caret" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 10l4-4 4 4"/></svg>';
  const SEND_SVG = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8h9.5M8.5 4l4 4-4 4"/></svg>';
  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }

  // log: the scrolling element. opts.rail: an existing .turn-rail (else one is made right after log).
  // opts.turns: selector of the elements the rail marks as turns (default: the person's messages).
  function scroller(log, opts) {
    opts = opts || {};
    log.classList.add("chat-log");
    let rail = opts.rail;
    if (!rail) {
      rail = el("div", "turn-rail");
      rail.innerHTML = '<div class="turn-dots"></div><button class="jump-latest" data-tip="Jump to latest" aria-label="Jump to latest">' + JUMP_SVG + "</button>";
      log.insertAdjacentElement("afterend", rail);
    }
    const dots = rail.querySelector(".turn-dots");
    const jump = rail.querySelector(".jump-latest");
    const turnSel = opts.turns || ".msg.user";
    let auto = true;
    let pinned = null;  // turn index picked on the rail; cleared when the person scrolls by hand
    const turns = () => Array.from(log.querySelectorAll(turnSel));
    function turnLabel(t) {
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
      if (log.id === "log" && window.innerWidth >= 640 && lr.width >= 640) {
        const padLeft = parseFloat(getComputedStyle(log).paddingLeft) || 0;
        const colLeft = lr.left + padLeft;
        rail.style.left = Math.max(6, Math.round(colLeft - 18)) + "px";
      } else {
        rail.style.left = Math.round(lr.left + 5) + "px";
      }
      const pitch = document.body.classList.contains("rail-dots") ? 10 : 9;  // dot + gap per style
      const maxDots = Math.max(2, Math.floor((lr.height * 0.85 - 28) / pitch));
      const per = Math.ceil(n / maxDots);
      const key = n + ":" + per;
      if (dots.dataset.key !== key) {
        dots.dataset.key = key;
        dots.innerHTML = "";
        for (let a = 0; a < n; a += per) {
          const b = Math.min(n, a + per) - 1;
          const d = el("button", "turn-dot" + (per > 1 ? " range" : ""));
          // The tooltip is what the person asked in that turn (one line, ~60 chars), not a bare turn number.
          d.dataset.tip = turnLabel(ts[a]) + (b > a ? "  (+" + (b - a) + " more)" : "");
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
        for (let i = 0; i < n; i++) { if (ts[i].getBoundingClientRect().top - top0 <= mid) activeIdx = i; else break; }
      }
      const activeDot = Math.floor(activeIdx / per);
      if (document.body.classList.contains("rail-worm") && typeof shapeWorm === "function") shapeWorm(dots.children);
      else if (document.body.classList.contains("rail-dots") && typeof shapeDots === "function") shapeDots(dots.children);
      Array.from(dots.children).forEach((d, i) => d.classList.toggle("active", i === activeDot));
      // The top of the rail fades out (rail.css mask). Scrolled near the top, the active turn sat in that fade and
      // the rail showed no position at all, so the fade is dropped while the active dot is in its zone.
      dots.classList.toggle("no-fade", activeDot < Math.ceil(dots.children.length * 0.2));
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
      if (!resized) auto = (log.scrollHeight - log.scrollTop - log.clientHeight) < 40;
      syncSoon();
      syncJump();
    }, { passive: true });
    function scroll(force) { if (force || auto) log.scrollTop = log.scrollHeight; syncJump(); }
    function toLatestSoon() {
      auto = true;
      scroll(true);
      requestAnimationFrame(() => scroll());
      setTimeout(() => scroll(), 120);
      setTimeout(() => scroll(), 500);
    }
    if (typeof ResizeObserver !== "undefined") {
      new ResizeObserver(() => { lastH = log.clientHeight; if (auto) scroll(true); syncSoon(); }).observe(log);
    }
    window.addEventListener("resize", syncSoon);
    return {
      log, rail, dots, sync, syncSoon, scroll, toLatestSoon, syncJump,
      get auto() { return auto; }, set auto(v) { auto = !!v; },
      unpin() { pinned = null; },
    };
  }

  // The live status line. set(action, detail, time); on(bool) shows or hides it (a fixed-height line, nothing reflows).
  function live() {
    const box = el("div", "live-status");
    box.innerHTML = SIGIL_SVG + '<div class="live-lines"><span class="live-act">Thinking</span><span class="live-quote"></span></div>'
      + '<span class="live-time"></span>' + CARET_SVG;
    const act = box.querySelector(".live-act"), quote = box.querySelector(".live-quote"), time = box.querySelector(".live-time");
    return {
      el: box, act, quote, time,
      set(a, detail, t) {
        if (a !== undefined) act.textContent = a;
        if (detail !== undefined) { quote.textContent = detail; quote.dataset.tip = detail; quote.classList.add("detail"); }
        if (t !== undefined) time.textContent = t;
      },
      on(v) { box.classList.toggle("on", !!v); },
    };
  }

  // A composer card in its .composer-wrap: textarea, a bar (opts.barStart: elements before the send button), send.
  // opts.onSend(text) gets the trimmed text; Enter sends, Shift+Enter is a new line.
  function composer(opts) {
    opts = opts || {};
    const wrap = el("div", "composer-wrap");
    const card = el("div", "composer-card");
    const input = el("textarea", "");
    input.rows = 1;
    input.placeholder = opts.placeholder || "";
    const bar = el("div", "composer-bar");
    for (const x of opts.barStart || []) bar.appendChild(x);
    const send = el("button", "icon-btn send-btn");
    send.dataset.tip = "Send (Enter)";
    send.setAttribute("aria-label", "Send");
    send.innerHTML = SEND_SVG;
    bar.appendChild(send);
    card.append(input, bar);
    wrap.appendChild(card);
    function sync() { send.classList.toggle("ready", !input.disabled && !!input.value.trim()); }
    function submit() {
      const text = input.value.trim();
      if (!text || input.disabled) return;
      if (opts.onSend) opts.onSend(text);
      input.value = "";
      sync();
    }
    input.addEventListener("input", sync);
    input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } });
    send.onclick = submit;
    return { el: wrap, card, input, send, bar, sync, submit };
  }

  function msg(cls, text) {
    const m = el("div", "msg " + cls);
    if (text) m.textContent = text;
    return m;
  }

  // The context ring: how full the model's context is, 0 to 1.
  function ring(pct) {
    const len = 2 * Math.PI * 5.2;
    return '<svg class="ctx-ring" viewBox="0 0 14 14"><circle class="bg" cx="7" cy="7" r="5.2"/>'
      + (pct > 0 ? '<circle class="fg" cx="7" cy="7" r="5.2" stroke-dasharray="' + len.toFixed(2) + '" stroke-dashoffset="' + (len * (1 - pct)).toFixed(2) + '"/>' : "") + "</svg>";
  }
  function modelIcon(n) {
    const low = String(n || "").toLowerCase();
    if (low.includes("gemma") || low.includes("gemini")) {
      return '<svg class="m-ico" viewBox="0 0 24 24" fill="none"><path d="M12 2C12.6 7.5 16.5 11.4 22 12C16.5 12.6 12.6 16.5 12 22C11.4 16.5 7.5 12.6 2 12C7.5 11.4 11.4 7.5 12 2Z" fill="currentColor"/></svg>';
    }
    if (low.includes("qwen")) {
      return '<svg class="m-ico" viewBox="0 0 24 24" fill="none"><path d="M12 2.5L19.8 7V17L12 21.5L4.2 17V7L12 2.5Z" stroke="currentColor" stroke-width="2" fill="none"/><path d="M12 7L16.2 12L12 17L7.8 12L12 7Z" fill="currentColor"/></svg>';
    }
    if (low.includes("gpt")) {
      return '<svg class="m-ico" viewBox="0 0 24 24" fill="none" stroke="var(--m-teal)" stroke-width="1.9"><circle cx="12" cy="12" r="8.5"/><path d="M12 3.5v17M4.6 7.8l14.8 8.4M19.4 7.8L4.6 16.2" opacity="0.85"/><circle cx="12" cy="12" r="2.6" fill="var(--vscode-editor-background)"/></svg>';
    }
    return '<svg class="m-ico" viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="6" fill="currentColor" opacity="0.6"/></svg>';
  }
  window.mentatChat = { scroller, live, composer, msg, ring, modelIcon };
})();
