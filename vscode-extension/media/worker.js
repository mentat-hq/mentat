"use strict";
// Worker transcript (window.mentatWorker.mount). The chat panel keeps every worker event on its job and shows
// this view inside itself: a drill-down page with a back button in a narrow sidebar, a second column beside the
// chat when the view is wide (panel.css @media). worker.html mounts the same view in an editor tab ("Open in
// editor"). load(job) draws { meta, events }; event(id, meta, ev) adds one live event. Replies go to opts.post.
(function () {
  const { renderMarkdown } = window.mentatMd;
  const mentatChat = window.mentatChat;
  const icon = (d, w) => '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="' + w + '" stroke-linecap="round" stroke-linejoin="round">' + d + "</svg>";
  const CHEV = icon('<path d="m6 4 4 4-4 4"/>', 1.6);
  // One header line (back, title, open in a tab); everything else is the chat's own parts (issue 301).
  const SHELL = '<header class="wk-head">'
    + '<button class="wk-back" data-tip="Back to the chat (Esc)" aria-label="Back to the chat">' + icon('<path d="M10 3.5 5.5 8l4.5 4.5"/>', 1.8) + "</button>"
    + '<span class="wk-title"></span>'
    + '<button class="wk-pop" data-tip="Open in an editor tab" aria-label="Open in an editor tab">' + icon('<path d="M9 2.5h4.5V7M13.5 2.5 8 8M6.5 3.5H3a.5.5 0 0 0-.5.5v9a.5.5 0 0 0 .5.5h9a.5.5 0 0 0 .5-.5V9.5"/>', 1.5) + "</button></header>"
    + '<div class="wk-body"><div class="wk-log"></div></div>';
  const RING = '<circle cx="8" cy="8" r="6.2"/>';
  const STEP_ICON = { done: icon(RING + '<path d="m5.4 8.2 1.8 1.8 3.4-3.7"/>', 1.5), cur: icon('<path d="M8 1.8a6.2 6.2 0 1 1-6.2 6.2"/>', 1.6),
    todo: icon('<circle cx="8" cy="8" r="6.2" stroke-dasharray="1.6 2.3"/>', 1.5), skip: icon(RING + '<path d="M5.5 8h5"/>', 1.5),
    stopped: icon('<rect x="4.5" y="4.5" width="7" height="7" rx="1.2" fill="currentColor"/>', 1.5) };

  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }

  function mount(root, opts) {
  opts = opts || {};
  root.classList.add("wk");
  root.innerHTML = SHELL;
  const q = (c) => root.querySelector(c);
  const logEl = q(".wk-log"), titleEl = q(".wk-title");
  // The same chat parts as the main chat (chatview.js): scroll area with the turn rail and no scrollbar, the live
  // status line and the composer. Turns here are later runs and the person's replies.
  const chat = mentatChat.scroller(logEl, { turns: ".wk-run, .msg.user" });
  const stepsEl = el("section", "wk-check");
  stepsEl.setAttribute("aria-label", "Steps");
  const liveLine = mentatChat.live();
  liveLine.el.querySelector(".work-icon").outerHTML = '<span class="wk-dots"><i></i><i></i><i></i></span>';
  const liveBox = el("div", "wk-live");  // last in the log whatever is added after it (order: 1)
  liveBox.append(liveLine.el);
  const goNeeds = () => { if (meta && meta.status === "needs" && opts.onNeeds) opts.onNeeds(); };
  liveLine.el.onclick = goNeeds;
  liveLine.el.onkeydown = (e) => { if (e.key === "Enter") goNeeds(); };
  const comp = mentatChat.composer({ placeholder: "Reply to worker",
    onSend: (text) => { if (opts.post) opts.post({ type: "worker_reply", job: jobId, text }); input.value = ""; fit(); } });
  comp.card.classList.add("wk-card");
  comp.input.classList.add("wk-input");
  comp.send.classList.add("wk-send");
  const modelEl = el("div", "wk-model");  // a label: a worker's model is fixed for its run
  comp.el.append(modelEl);
  root.append(comp.el);
  const input = comp.input;
  function fit() { input.style.height = ""; if (input.value) input.style.height = Math.min(140, input.scrollHeight) + "px"; }
  input.addEventListener("input", fit);
  // Drawn again when the steps change: the spinner is pinned to the page's clock, so it never restarts (issue 529).
  function steadySpin() { for (const a of stepsEl.getAnimations({ subtree: true })) if (a.animationName === "wp-spin") a.startTime = 0; }
  q(".wk-back").onclick = () => opts.onBack && opts.onBack();
  q(".wk-pop").onclick = () => opts.onPopOut && opts.onPopOut(jobId);
  if (!opts.onPopOut) q(".wk-pop").remove();
  if (!opts.onBack) q(".wk-back").remove();
  root.addEventListener("keydown", (e) => { if (e.key === "Escape" && opts.onBack) { e.stopPropagation(); opts.onBack(); } });
  // Is the person using this view right now? Text typed or selected, scrolled up, a line's details open, or a touch in the last 4 s.
  let touched = 0;
  for (const t of ["pointerdown", "wheel", "keydown"]) root.addEventListener(t, () => { touched = Date.now(); }, { passive: true });
  function reading() {
    const sel = window.getSelection();
    return Date.now() - touched < 4000 || !!logEl.querySelector(".wk-group.open") || !!input.value.trim() || logEl.scrollHeight - logEl.scrollTop - logEl.clientHeight > 40
      || (!!sel && !sel.isCollapsed && root.contains(sel.anchorNode));
  }
  let meta = null, jobId = 0;
  let last = null;          // the last timeline item: { kind: "say" | "group", el, ... }
  let lastGroup = null;     // the last line of tool calls
  let cur = null;           // the open step row
  let held = [];            // thinking and notes that came before the tool call they belong to
  let lastEnd = 0;          // when the last step ended (or the run started), for step times that include thinking
  const STEP_VERB = { run_command: "Run", read_file: "Read", list_files: "List", search: "Search", outline: "Outline",
    write_file: "Write", append_file: "Append", replace_in_file: "Edit", replace_lines: "Edit", ask_specialist: "Ask",
    review: "Review", submit_plan: "Plan", remote_read: "Read", remote_write: "Write", remote_exec: "Run" };
  // What a group's line says for each kind of call: [while it runs, after, one of them].
  const DID = { Run: ["running", "ran", "command"], Read: ["reading", "read", "file"], Outline: ["reading", "read", "file"], List: ["listing", "listed", "folder"],
    Search: ["searching", "searched", "time"], Edit: ["editing", "edited", "file"], Write: ["editing", "edited", "file"], Append: ["editing", "edited", "file"] };
  const STEPS_SHOWN = 6;    // a longer list keeps this height and follows the current step
  const MARK = { ok: "✓", failed: "✗", "timed out": "✗", declined: "–", stopped: "■" };
  // At most 7 characters ("59m 59s", "12h 05m"), so the fixed time slots never wrap.
  function fmtElapsed(sec) {
    if (sec < 60) return sec + "s";
    if (sec < 3600) return Math.floor(sec / 60) + "m " + String(sec % 60).padStart(2, "0") + "s";
    return Math.floor(sec / 3600) + "h " + String(Math.floor(sec / 60) % 60).padStart(2, "0") + "m";
  }
  function fmtDur(ms) { const s = ms / 1000; return s < 10 ? s.toFixed(1) + "s" : fmtElapsed(Math.round(s)); }
  function runLabel(kind) {
    if (kind === "restart") return "Restarted";
    if (kind === "retry") return "Fix retry";
    if (kind === "review") return "Final review";
    return String(kind).replace(/^step /, "Step ");
  }
  function scroll() { chat.scroll(); chat.syncSoon(); }

  let stepsKey = "";
  function renderSteps() {
    // Only steps the worker set itself. The guessed phases say nothing the tool lines don't.
    const steps = meta.auto || !Array.isArray(meta.steps) ? [] : meta.steps;
    const key = JSON.stringify(steps);
    if (key === stepsKey) return;
    stepsKey = key;
    stepsEl.innerHTML = "";
    for (const s of steps) {
      const row = el("div", "ck " + s.state);
      row.innerHTML = STEP_ICON[s.state] || STEP_ICON.todo;
      row.append(el("span", "", s.text));
      row.dataset.tip = s.text;
      stepsEl.append(row);
    }
    if (!steps.length) { stepsEl.remove(); return; }
    if (!stepsEl.isConnected) logEl.before(stepsEl);
    const at = steps.findIndex((s) => s.state === "cur" || s.state === "stopped" || s.state === "todo");
    const row = stepsEl.children[at < 0 ? steps.length - 1 : at];
    if (steps.length > STEPS_SHOWN) stepsEl.scrollTop = row.offsetTop - stepsEl.firstChild.offsetTop - row.offsetHeight * (STEPS_SHOWN - 2);
    steadySpin();
  }
  function renderMeta() {
    if (!meta) return;
    titleEl.textContent = meta.title || "Worker";
    titleEl.dataset.tip = meta.title || "";
    if (opts.standalone) document.title = meta.title || "Worker";
    const open = meta.status === "working" || meta.status === "needs";
    root.classList.toggle("closed", !open);
    root.classList.toggle("needs", meta.status === "needs");
    renderSteps();
    const name = String(meta.model || "");
    const pct = meta.ctx ? Math.min(1, meta.ctx.used / meta.ctx.total) : 0;
    modelEl.innerHTML = name ? mentatChat.modelIcon(name) + "<span></span><i>" + mentatChat.ring(pct) + "</i>" : "";
    if (name) {
      modelEl.children[1].textContent = name.split("/").pop();
      modelEl.children[1].dataset.tip = name;
      modelEl.lastChild.dataset.tip = "Context: " + Math.round(pct * 100) + "%";
    }
    input.disabled = !open;
    const act = meta.status === "needs" && opts.onNeeds;  // the live line is a button only while it leads to a question
    if (act) { liveLine.el.setAttribute("role", "button"); liveLine.el.tabIndex = 0; }
    else { liveLine.el.removeAttribute("role"); liveLine.el.removeAttribute("tabindex"); }
    if (!open) liveLine.on(false);
    // An editor tab gets no progress events, only the job itself.
    else if (opts.standalone) setLive(meta.status === "needs" ? { act: "Needs you", detail: "in the chat" } : { act: meta.now || "Working", detail: "" });
    comp.sync();
    tick();
  }
  function tick() {
    if (!meta) return;
    // The same clock as the worker's line in the chat.
    if (meta.start && !meta.end) liveLine.time.textContent = fmtElapsed(Math.max(0, Math.round((Date.now() - meta.start) / 1000)));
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
  // Every tool call between two messages is one quiet line whose counts change in place. Click it for the calls, their
  // output and the thinking before each.
  function group() {
    if (last && last.kind === "group") return last;
    const box = el("div", "wk-group"), b = el("button", ""), rows = el("div", "wk-steps");
    b.setAttribute("aria-expanded", "false");
    b.onclick = () => b.setAttribute("aria-expanded", String(box.classList.toggle("open")));
    box.append(b, rows);
    logEl.append(box);
    last = lastGroup = { kind: "group", el: box, b, rows, calls: [] };
    return last;
  }
  function flushHeld(g) { for (const n of held) g.rows.append(n); held = []; }
  function drawGroup(g) {
    const kinds = new Map();
    for (const c of g.calls) {
      const [now, did, noun] = DID[c.verb] || ["using", "used", "tool"];
      const k = kinds.get(did) || { now, did, noun, n: 0, bad: 0, live: false, files: new Set() };
      k.n++; k.files.add(c.target); k.bad += c.bad ? 1 : 0; k.live = k.live || (!!cur && c === cur.call);
      kinds.set(did, k);
    }
    g.b.innerHTML = "";
    const line = el("span", "");
    let first = true;
    for (const k of kinds.values()) {
      const n = k.noun === "file" ? k.files.size : k.n;
      const word = k.live ? k.now : k.did;
      line.append((first ? word.charAt(0).toUpperCase() + word.slice(1) : ", " + word) + " " + n + " " + k.noun + (n === 1 ? "" : "s"));
      if (k.bad) line.append(" ", el("span", "bad", k.n === 1 ? "(failed)" : "(" + k.bad + " failed)"));
      first = false;
    }
    if (first) line.textContent = "Details";
    g.b.append(line);
    g.b.insertAdjacentHTML("beforeend", CHEV);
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
    const done = cur;
    done.call.bad = cur.ic.classList.contains("bad");
    cur = null;
    drawGroup(done.group);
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
      last = null;
      if (!ev.kind || ev.kind === "new") return;  // the header already says what it is about
      const r = el("div", "wk-run", runLabel(ev.kind));
      if (ev.title) r.dataset.tip = ev.title;
      logEl.appendChild(r);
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
      let pre = held[held.length - 1];
      if (!pre || !pre.classList.contains("wk-think")) { pre = el("pre", "wk-think"); held.push(pre); }
      pre.textContent = (pre.textContent + String(ev.text || "")).slice(-20000);
    } else if (t === "tool_start") {
      const name = String(ev.name || "");
      if (name === "checklist") return;
      closeStep("ok", "", at);
      const g = group();
      flushHeld(g);
      const row = el("div", "st cur");
      const ic = el("span", "ic live", "●");
      const verb = el("span", "v", STEP_VERB[name] || (name.startsWith("mcp__") ? "MCP" : name.replace(/_/g, " ")));
      const first = String(ev.detail || "").split("\n")[0];
      const tg = el("span", "tg", first);
      tg.dataset.tip = String(ev.detail || "");
      const d = el("span", "d", "");
      row.append(ic, verb, tg, d);
      g.rows.appendChild(row);
      let tail = null;
      if (name === "run_command" || name === "remote_exec") { tail = el("div", "tail"); g.rows.appendChild(tail); }
      // Issue 138: the model's thinking before a step counts toward it (reads take ~0s, so tool time alone was "0.0s").
      const call = { verb: verb.textContent, target: first, bad: false };
      g.calls.push(call);
      cur = { row, ic, d, tail, group: g, call, verb: call.verb, start: at, think: at && lastEnd ? Math.max(0, at - lastEnd) : 0, out: [] };
      if (tail) drawTail(cur);
      drawGroup(g);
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
      const row = el("div", "st note");
      const tg = el("span", "tg", String(ev.text || ""));
      tg.dataset.tip = tg.textContent;
      row.append(el("span", "ic dim", "·"), tg);
      if (last && last.kind === "group") last.rows.appendChild(row);
      else held.push(row);
    } else if (t === "reply") {
      const m = mentatChat.msg("user");
      m.append(el("span", "via", "you → worker"), document.createTextNode(String(ev.text || "")));
      m.dataset.turn = String(ev.text || "");
      logEl.appendChild(m);
      last = null;
    } else if (t === "end") {
      closeStep(ev.how === "Stopped" ? "stopped" : "ok", "", at);
      const text = String(ev.text || "").trim();
      const says = logEl.querySelectorAll(".msg.assistant"), draft = says[says.length - 1];
      if (held.length) {  // thinking after the last call stays with it; a worker that called nothing gets its own line
        if (!lastGroup) { group(); drawGroup(lastGroup); if (draft) draft.before(lastGroup.el); }
        flushHeld(lastGroup);
      }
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
    logEl.replaceChildren(liveBox);
    last = null; lastGroup = null; cur = null; held = []; lastEnd = 0; stepsKey = ""; chat.auto = true;
    liveLine.on(false);
    meta = job.meta || null;
    jobId = meta ? meta.id : 0;
    for (const ev of job.events || []) apply(ev, false);
    if (logEl.children.length < 2) logEl.appendChild(el("div", "wk-empty", "The worker is starting..."));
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
    liveLine.set(l.act, l.detail);
    tick();
    liveLine.on(true);
  }
  function state() {
    return { job: jobId, title: titleEl.textContent, status: meta ? meta.status : "", check: Array.from(stepsEl.querySelectorAll(".ck")).map((r) => r.className.replace("ck ", "") + ":" + r.textContent),
      model: modelEl.textContent, groups: Array.from(logEl.querySelectorAll(".wk-group > button")).map((r) => r.textContent),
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
