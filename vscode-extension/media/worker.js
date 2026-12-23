"use strict";
// Worker transcript (window.mentatWorker.mount). The chat panel keeps every worker event on its job and shows
// this view inside itself: a drill-down page with a back button in a narrow sidebar, a second column beside the
// chat when the view is wide (panel.css @media). worker.html mounts the same view in an editor tab ("Open in
// editor"). load(job) draws { meta, events }; event(id, meta, ev) adds one live event. Replies go to opts.post.
(function () {
  const { escHtml, renderMarkdown } = window.mentatMd;
  const mentatChat = window.mentatChat;
  const SIGIL = '<svg class="wk-sigil" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="butt"><g transform="rotate(-45 12 12)"><path d="M22 7 H10 Q7 7 7 10 V17"/><path d="M2 17 H14 Q17 17 17 14 V7"/></g></svg>';
  const SHELL = '<header class="wk-head">'
    + '<button class="wk-back" data-tip="Back to the chat (Esc)" aria-label="Back to the chat"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M10 3.5 5.5 8l4.5 4.5"/></svg></button>'
    + SIGIL + '<span class="wk-who">fedaykin</span><span class="wk-title"></span><span class="wk-status"></span><span class="wk-time"></span>'
    + '<button class="wk-pop" data-tip="Open in an editor tab" aria-label="Open in an editor tab"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M9 2.5h4.5V7M13.5 2.5 8 8M6.5 3.5H3a.5.5 0 0 0-.5.5v9a.5.5 0 0 0 .5.5h9a.5.5 0 0 0 .5-.5V9.5"/></svg></button>'
    + '<button class="wk-close" data-tip="Close" aria-label="Close"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg></button>'
    + '</header>'
    // Progress: one fixed line under the header that never scrolls away; click it for the full list (an overlay).
    + '<button class="wk-prog" aria-expanded="false" data-tip="Show all steps"><span class="wp-ring"></span><span class="wp-label"></span>'
    + '<span class="wp-cur"></span><span class="wp-bar"></span><span class="wp-count"></span>'
    + '<svg class="wp-chev" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 4.5l3 3 3-3"/></svg></button>'
    + '<div class="wk-body"><section class="wk-check" aria-label="Steps"></section><div class="wk-log"></div></div>';

  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }

  function mount(root, opts) {
  opts = opts || {};
  root.classList.add("wk");
  root.innerHTML = SHELL;
  const q = (c) => root.querySelector(c);
  const logEl = q(".wk-log"), checkEl = q(".wk-check"), progEl = q(".wk-prog");
  const titleEl = q(".wk-title"), statusEl = q(".wk-status"), timeEl = q(".wk-time");
  // The same chat parts as the main chat (chatview.js): scroll area with the turn rail and no scrollbar, the live
  // status line and the composer. Turns here are runs and the person's replies.
  const chat = window.mentatChat.scroller(logEl, { turns: ".wk-run, .msg.user" });
  const liveLine = window.mentatChat.live();
  const hint = el("span", "wk-hint");
  const comp = window.mentatChat.composer({ placeholder: "Reply to the worker...", barStart: [hint],
    onSend: (text) => { if (opts.post) opts.post({ type: "worker_reply", job: jobId, text }); } });
  comp.card.classList.add("wk-card");
  comp.input.classList.add("wk-input");
  comp.send.classList.add("wk-send");
  root.append(liveLine.el, comp.el);
  const input = comp.input;
  let progOpen = false;
  function setProgOpen(v) { progOpen = !!v; root.classList.toggle("prog-open", progOpen); progEl.setAttribute("aria-expanded", String(progOpen)); steadySpin(); }
  // The step list is redrawn on every event: its spinner is pinned to the page's clock, so it never restarts (issue 529).
  function steadySpin() { for (const a of checkEl.getAnimations({ subtree: true })) if (a.animationName === "wp-spin") a.startTime = 0; }
  progEl.onclick = () => setProgOpen(!progOpen);
  q(".wk-back").onclick = () => opts.onBack && opts.onBack();
  q(".wk-close").onclick = () => opts.onBack && opts.onBack();
  q(".wk-pop").onclick = () => opts.onPopOut && opts.onPopOut(jobId);
  if (!opts.onPopOut) q(".wk-pop").remove();
  if (!opts.onBack) { q(".wk-back").remove(); q(".wk-close").remove(); }
  root.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (progOpen) { e.stopPropagation(); setProgOpen(false); return; }
    if (opts.onBack) { e.stopPropagation(); opts.onBack(); }
  });
  // Is the person using this view right now? Text typed or selected, scrolled up, the steps open, or a touch in the last 4 s.
  let touched = 0;
  for (const t of ["pointerdown", "wheel", "keydown"]) root.addEventListener(t, () => { touched = Date.now(); }, { passive: true });
  function reading() {
    const sel = window.getSelection();
    return Date.now() - touched < 4000 || progOpen || !!input.value.trim() || logEl.scrollHeight - logEl.scrollTop - logEl.clientHeight > 40
      || (!!sel && !sel.isCollapsed && root.contains(sel.anchorNode));
  }
  let meta = null, jobId = 0;
  let last = null;          // the last timeline item: { kind: "say" | "steps" | "think", el, ... }
  let cur = null;           // the open step row
  let lastEnd = 0;          // when the last step ended (or the run started), for step times that include thinking
  const STEP_VERB = { run_command: "Run", read_file: "Read", list_files: "List", search: "Search", outline: "Outline",
    write_file: "Write", append_file: "Append", replace_in_file: "Edit", replace_lines: "Edit", ask_specialist: "Ask",
    review: "Review", submit_plan: "Plan", remote_read: "Read", remote_write: "Write", remote_exec: "Run" };
  const STATUS = { working: "working", needs: "needs you", done: "done", stopped: "stopped", failed: "error", unfinished: "not finished" };
  const MARK = { ok: "✓", failed: "✗", "timed out": "✗", declined: "–", stopped: "■" };
  // At most 7 characters ("59m 59s", "12h 05m"), so the fixed time slots never wrap.
  function fmtElapsed(sec) {
    if (sec < 60) return sec + "s";
    if (sec < 3600) return Math.floor(sec / 60) + "m " + String(sec % 60).padStart(2, "0") + "s";
    return Math.floor(sec / 3600) + "h " + String(Math.floor(sec / 60) % 60).padStart(2, "0") + "m";
  }
  function fmtDur(ms) { const s = ms / 1000; return s < 10 ? s.toFixed(1) + "s" : fmtElapsed(Math.round(s)); }
  function runLabel(kind) {
    if (!kind || kind === "new") return "New request";
    if (kind === "restart") return "Restarted";
    if (kind === "retry") return "Fix retry";
    if (kind === "review") return "Final review";
    return String(kind).replace(/^step /, "Step ");
  }
  function scroll() { chat.scroll(); chat.syncSoon(); }

  function renderMeta() {
    if (!meta) return;
    titleEl.textContent = meta.title || "Worker";
    titleEl.dataset.tip = meta.title || "";
    if (opts.standalone) document.title = meta.title || "Worker";
    statusEl.textContent = STATUS[meta.status] || meta.status || "";
    statusEl.className = "wk-status " + (meta.status || "");
    for (const c of Array.from(root.classList)) if (/^st-/.test(c)) root.classList.remove(c);
    root.classList.add("st-" + (meta.status || "none"));
    root.classList.toggle("closed", !(meta.status === "working" || meta.status === "needs"));
    const steps = Array.isArray(meta.steps) ? meta.steps : [];
    checkEl.innerHTML = "";
    root.classList.toggle("has-prog", steps.length > 0);
    if (steps.length) {
      // Skipped phases count as settled, so a read-only task reads 3/4 while it reports, not 1/4.
      const done = steps.filter((s) => s.state === "done" || s.state === "skip").length;
      const now = steps.find((s) => s.state === "cur" || s.state === "stopped") || (done === steps.length ? null : steps.find((s) => s.state === "todo"));
      const fin = !(meta.status === "working" || meta.status === "needs");
      progEl.className = "wk-prog" + (fin ? " fin" : "") + (meta.status === "needs" ? " needs" : "");
      progEl.querySelector(".wp-label").textContent = meta.auto ? "Progress" : "Steps";
      progEl.querySelector(".wp-cur").textContent = now ? now.text : (meta.status === "done" ? "All done" : (STATUS[meta.status] || ""));
      progEl.querySelector(".wp-count").textContent = done + "/" + steps.length;
      const bar = progEl.querySelector(".wp-bar");
      bar.innerHTML = "";
      for (const s of steps) bar.appendChild(el("i", s.state));
      const head = el("div", "ck-head");
      head.append(el("span", "", meta.auto ? "Progress" : "Steps"), el("span", "", done + "/" + steps.length));
      checkEl.appendChild(head);
      for (const s of steps) {
        const row = el("div", "ck " + s.state);
        row.append(el("span", "ic"), el("span", "", s.text));
        row.dataset.tip = s.text;
        checkEl.appendChild(row);
      }
      steadySpin();
    }
    const open = meta.status === "working" || meta.status === "needs";
    input.disabled = !open;
    input.placeholder = open ? "Reply to the worker..." : "This worker has finished. Continue in the chat.";
    hint.textContent = open ? (meta.status === "needs" ? "It is waiting on a card in the chat" : "Goes to this worker at its next step") : "";
    if (!open) liveLine.on(false);
    comp.sync();
    tick();
  }
  function tick() {
    if (!meta) return;
    const end = meta.end || Date.now();
    timeEl.textContent = meta.start ? fmtElapsed(Math.max(1, Math.round((end - meta.start) / 1000))) : "";
    if (cur && !meta.end) cur.d.textContent = fmtElapsed(Math.max(0, Math.round((Date.now() - cur.start) / 1000)));
  }
  const timer = setInterval(() => { if (root.isConnected && root.offsetParent !== null) tick(); }, 1000);

  // The command's last three lines, one row each (cut with an ellipsis), or a quiet note while it prints nothing.
  function drawTail(c) {
    const lines = c.out.slice(-3);
    c.tail.innerHTML = "";
    c.tail.classList.toggle("quiet", !lines.length);
    if (!lines.length) { c.tail.appendChild(el("div", "tl", "No output yet")); return; }
    for (const x of lines) { const r = el("div", "tl", x); r.dataset.tip = x; c.tail.appendChild(r); }
  }
  function stepsBox() {
    if (last && last.kind === "steps") return last;
    const box = el("div", "wk-steps");
    logEl.appendChild(box);
    last = { kind: "steps", el: box };
    return last;
  }
  function closeStep(status, detail, at) {
    if (!cur) return;
    cur.ic.textContent = MARK[status] || "✓";
    cur.ic.className = "ic " + (status === "ok" ? "ok" : status === "declined" || status === "stopped" ? "dim" : "bad");
    cur.row.classList.remove("cur");
    const ran = at && cur.start ? Math.max(0, at - cur.start) : 0;
    if (at) lastEnd = at;
    cur.d.textContent = at && cur.start ? fmtDur(cur.think + ran) : "";
    cur.d.dataset.tip = "thinking " + fmtDur(cur.think) + " + " + cur.verb + " " + fmtDur(ran);
    if (detail && status !== "ok") cur.row.dataset.tip = detail;
    if (cur.tail) cur.tail.remove();
    cur = null;
  }
  // Whether the report says what the draft said, not counting its lines of facts: it adds next to nothing of its own,
  // and keeps at least half (mentat drops claims it could not confirm). A short line like "I will fix the parser" is
  // no answer: it stays.
  function sameAnswer(draft, report) {
    const words = (t) => String(t).toLowerCase().match(/[\p{L}\p{N}_]+/gu) || [];
    const a = words(draft), b = words(report.split("\n").filter((ln) => !/^\W*(Changed|Checks|Git|PR|Undone by mentat):/.test(ln)).join("\n"));
    const share = (x, y) => { const has = new Set(y); return x.filter((w) => has.has(w)).length / (x.length || 1); };
    return a.length >= 12 && share(b, a) >= 0.8 && share(a, b) >= 0.5;
  }
  // live: true while events arrive in real time (durations from the clock); false while replaying history.
  function apply(ev, live) {
    if (!ev || !ev.type) return;
    const t = ev.type;
    const at = Number(ev.at) || (live ? Date.now() : 0);
    if (t === "run_start") {
      closeStep("ok", "", at);
      lastEnd = at;
      const r = el("div", "wk-run");
      const s = el("span", "");
      s.innerHTML = "<b>run " + (Number(ev.run) || 1) + "</b> · " + escHtml(runLabel(ev.kind));
      r.appendChild(s);
      if (ev.title) r.dataset.tip = ev.title;
      logEl.appendChild(r);
      last = null;
    } else if (t === "say") {
      if (!last || last.kind !== "say") {
        const m = mentatChat.msg("assistant");
        logEl.appendChild(m);
        last = { kind: "say", el: m, raw: "" };
      }
      last.raw += String(ev.text || "");
      last.el._raw = last.raw;
      last.el.innerHTML = renderMarkdown(last.raw, true);
    } else if (t === "think") {
      if (!last || last.kind !== "think") {
        const box = el("div", "wk-think");
        const b = el("button", "");
        const pre = el("pre", "");
        b.onclick = () => { box.classList.toggle("open"); };
        box.append(b, pre);
        logEl.appendChild(box);
        last = { kind: "think", el: box, b, pre, raw: "" };
      }
      last.raw = (last.raw + String(ev.text || "")).slice(-20000);
      last.pre.textContent = last.raw;
      last.b.textContent = "Thinking";  // no token count on a local model (issue 308)
    } else if (t === "tool_start") {
      const name = String(ev.name || "");
      if (name === "checklist") return;
      closeStep("ok", "", at);
      const box = stepsBox();
      const row = el("div", "st cur");
      const ic = el("span", "ic live", "●");
      const verb = el("span", "v", STEP_VERB[name] || (name.startsWith("mcp__") ? "MCP" : name.replace(/_/g, " ")));
      const first = String(ev.detail || "").split("\n")[0];
      const tg = el("span", "tg", first);
      tg.dataset.tip = String(ev.detail || "");
      const d = el("span", "d", "");
      row.append(ic, verb, tg, d);
      box.el.appendChild(row);
      let tail = null;
      if (name === "run_command" || name === "remote_exec") { tail = el("div", "tail"); box.el.appendChild(tail); }
      // Issue 138: the model's thinking before a step counts toward it (reads take ~0s, so tool time alone was "0.0s").
      cur = { row, ic, d, tail, verb: verb.textContent, start: at, think: at && lastEnd ? Math.max(0, at - lastEnd) : 0, out: [] };
      if (tail) drawTail(cur);
    } else if (t === "tool_end") {
      if (String(ev.name || "") === "checklist") return;
      closeStep(String(ev.status || "ok"), String(ev.detail || ""), at);
    } else if (t === "tool_output") {
      if (!cur || !cur.tail) return;
      // The tail shows the command's last three real lines, one row each (issue 307).
      // Each event is one or more whole lines; within a line a \r starts it over (a progress bar's last state).
      for (const ln of String(ev.text || "").split("\n")) {
        const x = ln.split("\r").filter((p) => p.trim()).pop() || "";
        if (x.trim()) cur.out.push(x);
      }
      if (cur.out.length > 3) cur.out = cur.out.slice(-3);
      drawTail(cur);
    } else if (t === "info") {
      const box = stepsBox();
      const row = el("div", "st note");
      row.append(el("span", "ic dim", "·"), el("span", "tg", String(ev.text || "")));
      row.dataset.tip = String(ev.text || "");
      box.el.appendChild(row);
    } else if (t === "reply") {
      closeStep("ok", "", 0);
      const m = mentatChat.msg("user");
      m.append(el("span", "via", "you → worker"), document.createTextNode(String(ev.text || "")));
      m.dataset.turn = String(ev.text || "");
      logEl.appendChild(m);
      last = null;
    } else if (t === "end") {
      closeStep(ev.how === "Stopped" ? "stopped" : "ok", "", at);
      const text = String(ev.text || "").trim();
      const says = logEl.querySelectorAll(".msg.assistant"), draft = says[says.length - 1];
      const said = draft && String(draft._raw || "").trim();
      if (said) draft.innerHTML = renderMarkdown(said, false);
      if (text && !(said && said.endsWith(text))) {
        // The report is the worker's last answer plus the facts mentat adds, so it takes that answer's place (issue 755).
        if (said && sameAnswer(said, text)) draft.remove();
        const m = mentatChat.msg("assistant");
        m._raw = text;
        m.innerHTML = renderMarkdown(text, false);
        logEl.appendChild(m);
      }
      // Same footer as a finished run in the chat: mark, word, how long it took (issue 306).
      const how = String(ev.how || "Done");
      const e = el("div", "wk-end " + (how === "Done" ? "done" : how === "Stopped" ? "stopped" : "bad"));
      const took = at && meta && meta.start ? fmtElapsed(Math.max(1, Math.round((at - meta.start) / 1000))) : "";
      e.textContent = how + (took ? " · " + took : "");
      logEl.appendChild(e);
      last = null;
    }
  }
  function load(job) {
    logEl.innerHTML = "";
    last = null; cur = null; lastEnd = 0; chat.auto = true;
    liveLine.on(false);
    meta = job.meta || null;
    jobId = meta ? meta.id : 0;
    for (const ev of job.events || []) apply(ev, false);
    if (!logEl.children.length) logEl.appendChild(el("div", "wk-empty", "The worker is starting..."));
    renderMeta();
    chat.toLatestSoon();
    chat.syncSoon();
  }
  function event(id, m, ev) {
    if (id !== jobId) return;
    if (ev) {
      const empty = logEl.querySelector(".wk-empty");
      if (empty) empty.remove();
      apply(ev, true);
    }
    if (m) { meta = m; renderMeta(); }
    scroll();
  }
  // The live line, fed by the chat panel from the worker's progress events (the same text as the chat's own line),
  // so the view shows what the model is doing between steps instead of sitting still. null hides it.
  function setLive(l) {
    const open = meta && (meta.status === "working" || meta.status === "needs");
    if (!l || !open) { liveLine.on(false); return; }
    liveLine.set(l.act, l.detail, l.time);
    liveLine.on(true);
  }
  function state() {
    return { job: jobId, title: titleEl.textContent, status: statusEl.textContent, check: Array.from(checkEl.querySelectorAll(".ck")).map((r) => r.className.replace("ck ", "") + ":" + r.textContent),
      prog: root.classList.contains("has-prog") ? progEl.textContent.replace(/\s+/g, " ").trim() : "", progOpen,
      live: liveLine.el.classList.contains("on") ? liveLine.el.textContent.replace(/\s+/g, " ").trim() : "",
      steps: Array.from(logEl.querySelectorAll(".st")).map((r) => r.textContent.replace(/\s+/g, " ").trim()),
      says: Array.from(logEl.querySelectorAll(".msg")).map((r) => r.textContent.replace(/\s+/g, " ").trim().slice(0, 200)),
      runs: Array.from(logEl.querySelectorAll(".wk-run")).map((r) => r.textContent), canReply: !input.disabled };
  }
  function reply(text) { input.value = text; comp.sync(); comp.submit(); }
  return { load, event, state, reply, reading, live: setLive, sync: () => chat.sync(), focus: () => input.focus(), get job() { return jobId; },
    stop: () => clearInterval(timer) };
  }

  window.mentatWorker = { mount };

  // Standalone page (worker.html, an editor tab): messages from the extension host.
  if (document.body && document.body.classList.contains("worker-page") && typeof acquireVsCodeApi === "function") {
    const vscode = acquireVsCodeApi();
    const view = mount(document.getElementById("wkRoot"), { standalone: true, post: (m) => vscode.postMessage(m) });
    window.addEventListener("message", ({ data: m }) => {
      if (!m) return;
      if (m.type === "load" && m.job) view.load(m.job);
      else if (m.type === "event") view.event(m.job, m.meta, m.ev);
    });
    window.__worker = view;
    vscode.postMessage({ type: "worker_ready" });
  }
})();
