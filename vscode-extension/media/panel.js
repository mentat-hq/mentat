  const vscode = acquireVsCodeApi();
  // What the first frame needs before the agent answers, so nothing moves when it does: the last model, and if there are chats.
  const saved = () => (vscode.getState && vscode.getState()) || {};
  const save = (part) => { if (vscode.setState) vscode.setState({ ...saved(), ...part }); };
  // Markdown and escaping live in markdown.js, shared with the worker transcript beside the chat (worker.js).
  const { escHtml, renderMarkdown, ownWords, COPY_SVG, CHECK_SVG } = window.mentatMd;
  const log = document.getElementById("log");
  // The scroll area, turn rail and jump arrow are the shared chat parts (chatview.js), also used by the worker view.
  const chat = window.mentatChat.scroller(log, { rail: document.getElementById("turnRail") });
  const turnDots = chat.dots;
  const syncTurnRail = chat.sync, syncTurnRailSoon = chat.syncSoon;
  const input = document.getElementById("input");
  const composerCard = document.getElementById("composerCard");
  const askModeBtn = document.getElementById("askModeBtn");
  const editModeBtn = document.getElementById("editModeBtn");
  const autoModeBtn = document.getElementById("autoModeBtn");
  const wormModeBtn = document.getElementById("wormModeBtn");
  const WORM_TITLE = wormModeBtn.dataset.tip;
  const AUTO_TITLE = autoModeBtn.dataset.tip;
  let autoPreset = null;  // {name, label, about} from the agent's "mode" event
  function renderAutoBtn() {
    const own = autoPreset && autoPreset.name !== "default";
    autoModeBtn.textContent = "Auto";
    if (own) {
      const tag = document.createElement("span");
      tag.className = "preset" + (autoPreset.name === "aggressive" ? " hot" : "");
      tag.textContent = autoPreset.label.length > 12 ? autoPreset.label.slice(0, 11) + "…" : autoPreset.label;
      autoModeBtn.append(" ", tag);
    }
    autoModeBtn.dataset.tip = autoPreset && autoPreset.name !== "default" ? "Auto: " + autoPreset.label + " preset"
      : curMode === "auto" ? "Click to pick a preset" : AUTO_TITLE;
  }
  let curMode = "edit";
  document.body.classList.add("m-edit");  // the mode accent before the agent reports its mode
  const queueBar = document.getElementById("queueBar");
  let queuedTasks = [];
  const Q_EDIT_SVG = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M10.5 2.5l3 3L6 13H3v-3z"/></svg>';
  const Q_DEL_SVG = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg>';
  const Q_CLOCK_SVG = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><circle cx="8" cy="8" r="6"/><path d="M8 5v3l2 1.5"/></svg>';
  // Queue: "Steer" items go to the model at its next step (after the current tool or reply); "After" items
  // wait until the run ends. Stop pauses the queue instead of clearing it.
  let queuePaused = false;
  let qSeq = 0;
  function postSteer(t) { t.sent = true; vscode.postMessage({ type: "steer", id: t.id, text: t.text, images: t.images }); }
  function unsteer(t) { if (t.sent) { t.sent = false; vscode.postMessage({ type: "unsteer", id: t.id }); } }
  function sendNextQueued() {
    const next = queuedTasks.shift();
    if (!next) return;
    renderQueue();
    resetAssistant();
    chat.auto = true;
    const mid = newMid();
    addUserMsg(next.text, next.images, mid);
    setBusy(true);
    ensureWork();
    vscode.postMessage({ type: "task", text: next.text, images: next.images, mid });
  }
  function renderQueue() {
    queueBar.classList.toggle("has", queuedTasks.length > 0);
    queueBar.classList.toggle("paused", queuePaused && queuedTasks.length > 0);
    queueBar.innerHTML = "";
    if (!queuedTasks.length) { queuePaused = false; return; }
    const head = document.createElement("div");
    head.className = "queue-head";
    head.innerHTML = Q_CLOCK_SVG;
    const label = document.createElement("span");
    const n = queuedTasks.length;
    label.textContent = queuePaused ? "Paused · " + n + " queued" : (n === 1 ? "Queued" : n + " queued");
    head.appendChild(label);
    if (queuePaused && !busy) {
      const sp = document.createElement("span"); sp.className = "q-spacer"; head.appendChild(sp);
      const one = document.createElement("button"); one.className = "q-ctl"; one.textContent = "Send next";
      one.dataset.tip = "Send the next queued message";
      one.onclick = () => sendNextQueued();
      const all = document.createElement("button"); all.className = "q-ctl"; all.textContent = "Resume";
      all.dataset.tip = "Resume the queue";
      all.onclick = () => { queuePaused = false; sendNextQueued(); };
      head.append(one, all);
    }
    queueBar.appendChild(head);
    queuedTasks.forEach((t, i) => {
      const row = document.createElement("div");
      row.className = "queue-item";
      const mode = document.createElement("button");
      mode.className = "q-mode" + (t.mode === "steer" ? " steer" : "");
      mode.textContent = t.mode === "steer" ? "Steer" : "After";
      mode.dataset.tip = t.mode === "steer"
        ? "Steers now; click to send after"
        : "Sends after; click to steer now";
      mode.onclick = () => {
        if (t.mode === "steer") { unsteer(t); t.mode = "after"; }
        else { t.mode = "steer"; if (busy && !queuePaused) postSteer(t); }
        renderQueue();
      };
      row.appendChild(mode);
      const txt = document.createElement("div");
      txt.className = "q-text";
      txt.textContent = t.text || "Image";
      txt.dataset.tip = t.text || "";
      row.appendChild(txt);
      if (t.images && t.images.length) {
        const im = document.createElement("span");
        im.className = "q-img";
        im.textContent = t.images.length === 1 ? "+1 image" : "+" + t.images.length + " images";
        row.appendChild(im);
      }
      const acts = document.createElement("span");
      acts.className = "q-acts";
      const edit = document.createElement("button");
      edit.dataset.tip = "Edit in the input";
      edit.innerHTML = Q_EDIT_SVG;
      edit.onclick = () => {
        unsteer(t);
        queuedTasks.splice(i, 1);
        input.value = t.text || "";
        pendingImages = pendingImages.concat(t.images || []);
        renderImgBar();
        renderQueue();
        syncSendState();
        input.focus();
      };
      const del = document.createElement("button");
      del.dataset.tip = "Remove from queue";
      del.innerHTML = Q_DEL_SVG;
      del.onclick = () => { unsteer(t); queuedTasks.splice(i, 1); renderQueue(); };
      acts.appendChild(edit);
      acts.appendChild(del);
      row.appendChild(acts);
      queueBar.appendChild(row);
    });
  }
  const sendBtn = document.getElementById("sendBtn");
  const stopBtn = document.getElementById("stopBtn");
  // The live status line is a shared chat part (chatview.js); the worker view shows the same line for its worker.
  // Here it is the last thing in the chat (issue 681), inside #turnLive: the running worker's line, then what it is
  // doing now. CSS keeps #turnLive last however late a message is added.
  const live = window.mentatChat.live();
  live.el.id = "liveStatus";
  const turnLive = document.createElement("div");
  turnLive.id = "turnLive"; turnLive.className = "turn-live";
  turnLive.appendChild(live.el);
  const liveStatus = live.el, liveAction = live.act, liveLabel = live.quote, liveTime = live.time;
  liveAction.id = "liveAction"; liveLabel.id = "liveLabel"; liveTime.id = "liveTime";
  // At most 7 characters ("59m 59s", "12h 05m"), so the fixed time slots never wrap.
  function fmtElapsed(sec) {
    if (sec < 60) return sec + "s";
    if (sec < 3600) return Math.floor(sec / 60) + "m " + String(sec % 60).padStart(2, "0") + "s";
    return Math.floor(sec / 3600) + "h " + String(Math.floor(sec / 60) % 60).padStart(2, "0") + "m";
  }
  function setQuote(q) { liveLabel.textContent = q; liveLabel.dataset.tip = q; }
  let curAction = "Thinking";
  // ---- live step: phase + detail from the agent's progress events, peek panel, stall watchdog ----
  const stallBar = document.getElementById("stallBar");
  const stallText = document.getElementById("stallText");
  let lastEventAt = Date.now();
  let runStart = 0, lastProgress = null, lastProgressAt = 0, curPhase = "", stopping = false;
  let toolCmd = "", toolName = "", hb = null, cmdOpen = false;
  const PHASES = { reading: "Reading context", loading: "Loading model", thinking: "Thinking", writing: "Writing",
    drafting: "Drafting tool call", compacting: "Compacting" };
  // Command output for the worker's tail: colour codes and control characters go; a lone \r stays, so the tail
  // shows a progress bar's last state instead of every state glued together (issue 307).
  function cleanOut(t) { return String(t || "").replace(/\x1b\[[0-9;?]*[A-Za-z]/g, "").replace(/\r\n/g, "\n").replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g, ""); }
  function setDetail(t) { liveLabel.classList.add("detail"); liveLabel.textContent = t; liveLabel.dataset.tip = t; }
  // A local model costs nothing per token, so no token counts here (issue 308): speed and GPU say whether it is moving.
  function detailFor(p) {
    const speed = Number(p.tok_s) > 0 ? p.tok_s + " tok/s" : "";
    const gpu = p.gpu !== null && p.gpu !== undefined ? "GPU " + p.gpu + "%" : "";
    if (p.phase === "thinking" || p.phase === "writing") return speed;
    if (p.phase === "drafting") return gpu;
    if (p.phase === "compacting") return "summarizing the chat to free context";
    return "";
  }
  const STALL_GPU_S = 45, STALL_NOGPU_S = 150, NO_UPDATES_S = 25, STALL_REVIEW_S = 180, STALL_TOOL_S = 300;
  function checkStall() {
    let why = "";
    const now = Date.now();
    const modelPhase = curPhase && curPhase !== "tool" && curPhase !== "person";
    if (hasOrchestrator) {
      // The conductor watches the worker and retries or restarts it by itself; only a silent backend is ours to report.
      if (busy && !stopping && now - lastEventAt > 90000) why = "No updates from mentat for " + fmtElapsed(Math.round((now - lastEventAt) / 1000)) + ". It may have lost its connection.";
    } else if (busy && !stopping && curPhase === "tool" && now - lastEventAt > (toolName === "review" ? STALL_REVIEW_S : STALL_TOOL_S) * 1000) {
      why = (toolName === "review" ? "Review" : "Tool") + " has produced no updates for "
        + fmtElapsed(Math.round((now - lastEventAt) / 1000)) + ". It may be hung.";
    } else if (busy && !stopping && curPhase !== "tool" && curPhase !== "person" && now - lastEventAt > 60000) {
      why = "No updates from mentat for " + fmtElapsed(Math.round((now - lastEventAt) / 1000)) + ". It may have lost its connection.";
    } else if (busy && !stopping && modelPhase && lastProgress) {
      const p = lastProgress;
      const silent = p.silent + (now - lastProgressAt) / 1000;
      if (now - lastProgressAt > NO_UPDATES_S * 1000) why = "No updates from mentat for " + fmtElapsed(Math.round((now - lastProgressAt) / 1000)) + ".";
      else if (p.gpu !== null && p.gpu !== undefined && p.gpu < 10 && silent >= STALL_GPU_S) why = "No output for " + fmtElapsed(Math.round(silent)) + " and the GPU is idle. The model may be stuck.";
      else if ((p.gpu === null || p.gpu === undefined) && silent >= STALL_NOGPU_S) why = "No output for " + fmtElapsed(Math.round(silent)) + ". It may be drafting a big tool call, or stuck.";
    }
    stallBar.classList.toggle("on", !!why);
    if (why) stallText.textContent = why;
  }
  document.getElementById("stallRetry").onclick = () => { vscode.postMessage({ type: "retry" }); lastProgressAt = Date.now(); stallBar.classList.remove("on"); };
  document.getElementById("stallStop").onclick = () => stopBtn.click();
  const TOOL_LABELS = { run_command: "Running command", read_file: "Reading file", list_files: "Listing files", search: "Searching",
    write_file: "Writing file", append_file: "Appending to file", replace_in_file: "Editing file", ask_specialist: "Asking specialist" };
  function waitingOnPerson() { curPhase = "person"; curAction = "Needs you"; stepWaiting(true); renderLive(); }
  function personAnswered() { if (curPhase === "person") { curPhase = "tool"; curAction = TOOL_LABELS[toolName] || "Working"; stepWaiting(false); } }
  // An open card keeps its job on "needs", also when a late progress event has moved the phase on.
  const needsPerson = () => curPhase === "person" || Boolean(curJob && curJob.status === "needs");
  const STALE_STEP_MS = 180000;  // no new step for this long: the line says so, in place
  function staleNote() {
    if (!curJob || needsPerson()) return "";
    const quiet = Date.now() - Math.max(curJob.start, curJob.toolAt || 0);
    return quiet >= STALE_STEP_MS ? "no new step for " + Math.floor(quiet / 60000) + "m" : "";
  }
  function renderLive() {
    if (!busy) return;
    if (!turnLive.isConnected) { log.appendChild(turnLive); scroll(); }  // a restored chat replaced the log's content
    turnLive.classList.toggle("needs", needsPerson() && !stopping);
    liveTime.textContent = fmtElapsed(Math.max(1, Math.round((Date.now() - (runStart || Date.now())) / 1000)));
    if (stopping) { liveAction.textContent = "Stopping"; setDetail("cancelling the current step"); }
    // One steady line (issue 310): a model phase keeps its numbers until the phase changes, a tool shows what it
    // runs. It used to drop back to a quote whenever progress paused for 4 s, then flip back on the next update.
    else if (lastProgress && curPhase !== "tool" && !needsPerson()) {
      // Streaming a reply to the person reads "Answering"; a worker streaming its own text is "Writing" (issue 305).
      liveAction.textContent = lastProgress.phase === "writing" && !curJob ? "Answering" : PHASES[lastProgress.phase] || "Working";
      setDetail(detailFor(lastProgress));
    } else {
      liveAction.textContent = needsPerson() ? "Needs you" : curAction;
      const what = curPhase === "tool" && !needsPerson() ? firstLine(toolCmd).replace(/^\w+\(|\)$/g, "").slice(0, 120) : "";
      if (what) setDetail(what);
      else if (liveLabel.classList.contains("detail")) { liveLabel.classList.remove("detail"); setQuote(pickQuote()); }
    }
    const stale = stopping ? "" : staleNote();
    if (stale) setDetail([liveLabel.classList.contains("detail") ? liveLabel.textContent : "", stale].filter(Boolean).join(" · "));
    // The worker view shows the same live line for its worker, so it never sits still between steps.
    if (curJob) { jobTick(curJob); if (popJob === curJob && pop.classList.contains("open")) renderPop(curJob); }
    if (splitJob && curJob && curJob.id === splitJob) workerView.live({ act: liveAction.textContent, detail: needsPerson() && !stopping ? (ovPending().pop() || log).dataset.ovTitle || "" : liveLabel.textContent });
    else if (splitJob) workerView.live(null);
    checkStall();
  }
  setInterval(renderLive, 1000);
  function actionsSummary(acts) {
    if (!Array.isArray(acts) || !acts.length) return null;
    // mentat's own review is no command the worker ran. One that did not happen says so in its own words.
    const cmds = acts.filter((a) => a.kind !== "edit" && !a.review), edits = acts.filter((a) => a.kind === "edit");
    const bad = (xs, st) => xs.filter((a) => a.status === st).length;
    const parts = [];
    if (cmds.length) {
      let t = cmds.length + (cmds.length === 1 ? " command" : " commands");
      const f = bad(cmds, "failed") + bad(cmds, "timed out"), d = bad(cmds, "declined");
      if (f) t += ", " + f + " failed";
      if (d) t += ", " + d + " not run";
      parts.push({ t, bad: f + d > 0 });
    }
    if (edits.length) {
      const ok = edits.filter((a) => a.status === "ok").length;
      parts.push({ t: ok + (ok === 1 ? " edit" : " edits") + (ok < edits.length ? ", " + (edits.length - ok) + " rejected" : ""), bad: ok < edits.length });
    }
    if (acts.some((a) => a.review && a.status !== "ok")) parts.push({ t: "not reviewed", bad: true });
    const mark = { ok: "✓", failed: "✗", "timed out": "✗", declined: "–", stopped: "■" };
    const title = acts.map((a) => (a.review && a.status !== "ok" ? "– " + a.what + " (not reviewed)"
      : (mark[a.status] || "·") + " " + a.what + (a.status !== "ok" ? " (" + a.status + ")" : ""))).join("\n");
    return { parts, title };
  }
  function addFoot(prefix, acts) {
    const foot = document.createElement("div");
    foot.className = "done-foot" + (prefix === "Stopped" ? " stopped" : prefix === "Not finished" ? " unfinished" : "");
    foot.appendChild(document.createTextNode(prefix + " · " + new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })));
    const sum = actionsSummary(acts);
    if (sum) {
      foot.dataset.tip = "Actions taken:\n" + sum.title;
      foot.dataset.tipKind = "list";  // a list of what ran, one line each: data, so exempt from the six-word tooltip cap
      sum.parts.forEach((p) => {
        foot.appendChild(document.createTextNode(" · "));
        const s = document.createElement("span");
        if (p.bad) s.className = "acts-bad";
        s.textContent = p.t;
        foot.appendChild(s);
      });
    }
    log.appendChild(foot);
    scroll();
  }
  const ctxUsage = document.getElementById("ctxUsage");
  const usagePop = document.getElementById("usagePop");
  let wantUsagePop = false;
  ctxUsage.onclick = (e) => {
    e.stopPropagation();
    if (usagePop.classList.contains("open")) { usagePop.classList.remove("open"); return; }
    wantUsagePop = true;
    vscode.postMessage({ type: "stats" });
  };
  document.addEventListener("click", (e) => {
    if (usagePop.classList.contains("open") && !usagePop.contains(e.target)) usagePop.classList.remove("open");
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") usagePop.classList.remove("open"); });
  new MutationObserver(() => ctxUsage.classList.toggle("open", usagePop.classList.contains("open"))).observe(usagePop, { attributes: true, attributeFilter: ["class"] });
  // ---- GPU queue (odin): who holds the GPU lock and who waits. Shown as the GPU section of the Overview. ----
  let gpuSnap = null, gpuOn = false, gpuTimer = null;
  const gpuDur = (s) => { s = Math.max(0, Math.floor(s)); return s < 60 ? s + "s" : s < 3600 ? Math.floor(s / 60) + "m" : Math.floor(s / 3600) + "h" + String(Math.floor(s % 3600 / 60)).padStart(2, "0"); };
  const GPU_ICON = { run: '<circle cx="8" cy="8" r="3.6" fill="currentColor" stroke="none"/>', idle: '<circle cx="8" cy="8" r="3.3"/>',
    lock: '<circle cx="8" cy="8" r="3.3"/><circle cx="8" cy="8" r="1" fill="currentColor" stroke="none"/>',
    ram: '<rect x="2.5" y="5" width="11" height="5.5" rx="1"/><path d="M5.5 10.5v2M8 10.5v2M10.5 10.5v2"/>' };
  function onGpuQueue(ev) {
    gpuOn = !!ev.available;
    if (!gpuOn) return;
    gpuSnap = ev.snap || gpuSnap;
    if (!gpuTimer) gpuTimer = setInterval(() => { if (!document.hidden) vscode.postMessage({ type: "gpu_queue" }); }, 20000);
  }
  vscode.postMessage({ type: "gpu_queue" });
  // ---- SSH hosts (~/.ssh/config): live connections and each host's rule (looks run / read-only / asks) ----
  const badgeCount = (n) => (n > 9 ? "9+" : n > 0 ? String(n) : "");  // status icon badges stay one glyph wide
  let hostsList = [], hostsErr = "", sshActive = [], sshSeq = -1;  // sshSeq: newest activity list seen (events race)
  const HOST_SVG = (p) => '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">' + p + "</svg>";
  const HOST_MODES = [
    ["normal", "Looks run, changes ask", '<circle cx="8" cy="8" r="6.3"/><path d="M5.3 8.2 7.2 10l3.5-3.8"/>'],
    ["read-only", "Read-only: changes refused", '<path d="M1.5 8s2.4-4.5 6.5-4.5S14.5 8 14.5 8s-2.4 4.5-6.5 4.5S1.5 8 1.5 8z"/><circle cx="8" cy="8" r="1.8"/>'],
    ["ask", "Asks for everything", '<path d="M6 6.2a2 2 0 1 1 2.6 1.9c-.4.2-.6.6-.6 1V10M8 12.4h.01"/><circle cx="8" cy="8" r="6.3"/>'],
  ];
  // What mentat runs on a host right now (a command, or a tmux job until it ends): the row shows it in spice
  // with a Stop in the disconnect slot, and the Overview icon pulses while anything runs.
  const hostRuns = (alias) => sshActive.filter((a) => a.host === alias);
  function hostsHtml() {
    const rows = hostsList.map((h) => {
      const runs = hostRuns(h.alias), r = runs[0];
      const addr = escHtml(h.hostname + (h.port && h.port !== 22 ? ":" + h.port : ""));
      const w = r ? '<span class="w run" data-tip="' + escHtml((r.kind === "job" ? "tmux job: " : "Running: ") + r.what) + '">'
        + (r.kind === "job" ? HOST_SVG('<rect x="2" y="2.5" width="12" height="11" rx="1.5"/><path d="M8 2.5v11M8 8h6"/>') : "")
        + escHtml("$ " + r.what) + (runs.length > 1 ? " +" + (runs.length - 1) : "") + "</span>"
        : '<span class="w" data-tip="' + escHtml((h.user ? h.user + "@" : "") + h.hostname + (h.port && h.port !== 22 ? ":" + h.port : "")) + '">' + addr + "</span>";
      return '<li class="' + (h.connected ? "live " : "") + (r ? "busy" : "") + '" data-alias="' + escHtml(h.alias) + '"' + (r ? ' data-run="' + escHtml(r.id) + '"' : "") + ">"
      + '<span class="hd" data-tip="' + (r ? "Running now" : h.connected ? "Connected" : "Not connected") + '"></span>'
      + '<span class="n">' + escHtml(h.alias) + "</span>" + w
      + '<button class="ht" data-tip="Open terminal" aria-label="Open terminal on ' + escHtml(h.alias) + '">' + HOST_SVG('<rect x="1.5" y="2.5" width="13" height="11" rx="1.6"/><path d="M4.3 6.2 6.4 8l-2.1 1.8M8 10.2h3.6"/>') + "</button>"
      + '<span class="hm" role="radiogroup" aria-label="Rule for ' + escHtml(h.alias) + '">'
      + HOST_MODES.map(([m, tip, path]) => '<button role="radio" aria-checked="' + (h.mode === m) + '" class="' + (h.mode === m ? "on " : "") + (m === "ask" ? "ask" : "")
        + '" data-mode="' + m + '" data-tip="' + tip + '" aria-label="' + tip + '">' + HOST_SVG(path) + "</button>").join("")
      + "</span>" + (r ? '<button class="hx hs" data-tip="Stop it" aria-label="Stop">' + HOST_SVG('<rect x="4.5" y="4.5" width="7" height="7" rx="1.2" fill="currentColor" stroke="none"/>') + "</button>"
        : '<button class="hx" data-tip="Disconnect" aria-label="Disconnect">' + HOST_SVG('<path d="M4.5 4.5l7 7M11.5 4.5l-7 7"/>') + "</button>") + "</li>";
    });
    return '<div class="hosts"><ul>' + rows.join("") + "</ul>" + (hostsErr ? '<div class="err">' + escHtml(hostsErr) + "</div>" : "") + "</div>";
  }
  function onHosts(ev) {
    hostsList = Array.isArray(ev.hosts) ? ev.hosts : [];
    hostsErr = String(ev.error || "");
    const fresh = typeof ev.activitySeq !== "number" || ev.activitySeq >= sshSeq;
    if (Array.isArray(ev.hosts) && fresh) {
      sshActive = hostsList.flatMap((h) => (h.active || []).map((a) => ({ ...a, host: h.alias })));
      if (typeof ev.activitySeq === "number") sshSeq = ev.activitySeq;
    }
    ovChanged();
  }
  function onSshActivity(ev) {
    if (typeof ev.seq === "number") { if (ev.seq < sshSeq) return; sshSeq = ev.seq; }
    sshActive = Array.isArray(ev.active) ? ev.active : [];
    ovChanged();
  }
  // The terminal logs in on its own, and nobody says when: ask every 3 s, for up to a minute, until the host is connected.
  let loginTimer = null;
  function awaitLogin(alias) {
    let left = 20;
    clearInterval(loginTimer);
    loginTimer = setInterval(() => {
      const h = hostsList.find((x) => x.alias === alias);
      if (!left-- || !h || h.connected || !ovIsOpen()) clearInterval(loginTimer);
      else vscode.postMessage({ type: "hosts" });
    }, 3000);
  }
  function hostClick(li, e) {
    const alias = li.dataset.alias, mb = e.target.closest("button[data-mode]");
    if (mb) {
      const h = hostsList.find((x) => x.alias === alias); if (h) h.mode = mb.dataset.mode;
      ovChanged();  // show the choice at once; the agent's answer confirms it
      vscode.postMessage({ type: "host_rule", alias, mode: mb.dataset.mode });
    } else if (e.target.closest(".hs")) vscode.postMessage({ type: "host_stop", id: li.dataset.run });
    else if (e.target.closest(".ht")) { vscode.postMessage({ type: "host_terminal", alias }); awaitLogin(alias); }
    else if (e.target.closest(".hx")) vscode.postMessage({ type: "host_disconnect", alias });
  }
  vscode.postMessage({ type: "hosts" });
  // ---- Allowed commands manager (mentat.allowCommands) ----
  const allowPop = document.getElementById("allowPop");
  const allowTags = document.getElementById("allowTags");
  const allowInput = document.getElementById("allowInput");
  const allowStatus = document.getElementById("allowStatus");
  let allowItems = [];
  const X_ICON = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg>';
  function renderAllow() {
    document.getElementById("allowCount").textContent = String(allowItems.length);
    allowTags.innerHTML = "";
    if (!allowItems.length) {
      const em = document.createElement("span");
      em.className = "al-empty";
      em.textContent = "No extra commands yet.";
      allowTags.appendChild(em);
      return;
    }
    allowItems.forEach((cmd, i) => {
      const tag = document.createElement("span");
      tag.className = "al-tag";
      tag.dataset.tip = cmd;
      const label = document.createElement("span");
      label.textContent = cmd;
      const rm = document.createElement("button");
      rm.innerHTML = X_ICON;
      rm.dataset.tip = "Remove " + cmd;
      rm.setAttribute("aria-label", "Remove " + cmd);
      rm.onclick = (e) => {
        e.stopPropagation();
        allowItems.splice(i, 1);
        saveAllow("Removed " + cmd);
      };
      tag.append(label, rm);
      allowTags.appendChild(tag);
    });
  }
  function saveAllow(note) {
    renderAllow();
    allowStatus.textContent = note + " · saving…";
    allowStatus.classList.remove("saved");
    vscode.postMessage({ type: "set_allow", items: allowItems.slice() });
  }
  function addAllow() {
    const fresh = [];
    for (const raw of allowInput.value.split(/[\n,]/)) {
      const c = raw.trim().replace(/\s+/g, " ");
      if (!c) continue;
      const at = allowItems.indexOf(c);
      if (at >= 0) {
        const el = allowTags.children[at];
        if (el) { el.classList.add("flash"); el.scrollIntoView({ block: "nearest" }); setTimeout(() => el.classList.remove("flash"), 700); }
      } else if (!fresh.includes(c)) fresh.push(c);
    }
    allowInput.value = "";
    allowInput.focus();
    if (!fresh.length) return;
    allowItems.push(...fresh);
    saveAllow("Added " + fresh.join(", "));
    allowTags.scrollTop = allowTags.scrollHeight;
  }
  function openAllow() {
    usagePop.classList.remove("open");
    allowStatus.textContent = "";
    allowStatus.classList.remove("saved");
    allowPop.classList.add("open");
    fitPop(allowPop);
    setTimeout(() => allowInput.focus(), 0);
  }
  document.getElementById("allowAddBtn").onclick = addAllow;
  allowInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); addAllow(); }
  });
  document.getElementById("allowClose").onclick = () => allowPop.classList.remove("open");
  document.getElementById("allowAll").onclick = () => vscode.postMessage({ type: "open_settings" });
  allowPop.addEventListener("click", (e) => e.stopPropagation());
  document.addEventListener("click", () => allowPop.classList.remove("open"));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && allowPop.classList.contains("open")) { allowPop.classList.remove("open"); input.focus(); } });
  renderAllow();
  const AUTO_COMPACT_PCT = 85; // mirrors agent.py auto-compact threshold
  let ctxTotal = 32768, ctxEstimate = 0;
  // Always show the ring (0% before the first turn) so the usage popover is reachable any time.
  function setRing(used, estimated) {
    const total = ctxTotal;
    const pct = Math.min(1, Math.max(0, used / total));
    const pctInt = Math.round(pct * 100);
    const usedStr = used >= 1000 ? (used / 1000).toFixed(1) + "k" : String(used);
    ctxUsage.dataset.tip = (estimated ? "Context (estimated): ~" : "Context: ") + usedStr + " / " + Math.round(total / 1024) + "k (" + pctInt + "%) — click for usage";
    ctxUsage.innerHTML = mentatChat.ring(pct) + "<span>" + (estimated ? "~" : "") + pctInt + "%</span>";
    ctxUsage.className = "ctx-usage" + (pct >= 0.85 ? " crit" : pct >= 0.7 ? " warn" : "");
  }
  setRing(0, false);
  function fmtTok(n) { n = Number(n) || 0; return n >= 1000 ? (n / 1000).toFixed(n >= 10000 ? 0 : 1) + "k" : String(n); }
  function renderUsagePop(s) {
    const estimated = !(Number(s.prompt_tokens) > 0) && ctxEstimate > 0;
    const used = estimated ? ctxEstimate : (Number(s.prompt_tokens) || 0), total = Number(s.context) || ctxTotal;
    const pct = total ? Math.min(100, Math.round(100 * used / total)) : 0;
    const cAt = Number(s.compact_at_pct) || AUTO_COMPACT_PCT;
    const lvl = (p, w, c) => (p >= c ? "fill crit" : p >= w ? "fill warn" : "fill");
    const row = (k, v, cls) => '<div class="up-row' + (cls ? " " + cls : "") + '"><span class="k">' + k + '</span><span class="v">' + escHtml(String(v)) + "</span></div>";
    const bar = (p, cls, extra) => '<div class="up-bar"><div class="' + cls + '" style="width:' + p + '%"></div>' + (extra || "") + "</div>";
    const icoCompact = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 2.5 8 5.5 11 2.5M5 13.5 8 10.5 11 13.5M2.5 8h11"/></svg>';
    const icoStats = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M1.5 8.5h3l2-5 3 9 2-4h3"/></svg>';
    let html = '<div class="up-head"><strong>Usage</strong><span class="up-acts"><button id="upDetails" data-tip="Stats for Nerds" aria-label="Stats for Nerds">' + icoStats + "</button></span></div>";
    if (total) {
      html += row('Context<button class="up-ico" id="upCompact" data-tip="Summarize older messages" aria-label="Compact now">' + icoCompact + "</button>",
        (estimated ? "~" : "") + fmtTok(used) + " / " + fmtTok(total) + " · " + pct + "%")
        + bar(pct, lvl(pct, 70, cAt), '<div class="tick" style="left:calc(' + cAt + '% - 1px)" data-tip="Auto-compacts at ' + cAt + "% (" + fmtTok(total * cAt / 100) + ' tokens)"></div>');
    }
    const v = s.vram;
    if (v && v.total_mb) {
      const vp = Math.min(100, Math.round(100 * v.used_mb / v.total_mb));
      const gpu = v.name ? String(v.name).replace(/^NVIDIA (GeForce )?/, "") : "";
      html += row("VRAM" + (gpu ? ' <span class="sub">· ' + escHtml(gpu) + "</span>" : ""), (v.used_mb / 1024).toFixed(1) + " / " + (v.total_mb / 1024).toFixed(1) + " GB · " + vp + "%")
        + bar(vp, lvl(vp, 75, 90));
    }
    const loaded = Array.isArray(s.loaded) ? s.loaded : null;
    if (loaded && s.model) {
      const left = (u) => {
        const m = String(u || "").replace(/ from now$/, "").replace(/^about an? /i, "1 ").replace(/ (second|minute|hour)s?$/, (_, x) => x[0]);
        return /forever/i.test(m) ? " · kept" : m && !/stopping/i.test(m) ? " · " + m : "";
      };
      const mine = loaded.find((m) => m.name === s.model);
      html += row(escHtml(s.model), mine ? mine.size + left(mine.until) : "loads on next message", "up-model");
      for (const m of loaded.filter((x) => x.name !== s.model)) html += row(escHtml(m.name), m.size + left(m.until), "up-model other");
    }
    const tc = s.top_chats || {};
    if (Array.isArray(tc.chats) && tc.chats.length && tc.total) {
      html += '<div class="up-sep"></div><div class="up-row up-sec"><span>Chats using the most</span><span>share of ~' + fmtTok(tc.total) + " tokens</span></div>";
      for (const c of tc.chats) {
        const share = Math.round(100 * c.tokens / tc.total);
        html += '<div class="up-chat' + (c.current ? " cur" : "") + '" data-tip="' + escHtml(c.title) + (c.current ? " (open now)" : "") + '"><span class="dot"></span><span class="t">'
          + escHtml(c.title) + '</span><span class="v">' + fmtTok(c.tokens) + " · " + share + "%</span></div>";
      }
    }
    usagePop.innerHTML = html;
    usagePop.classList.add("open");
    fitPop(usagePop);
    const cb = document.getElementById("upCompact");
    if (cb) cb.onclick = (e) => { e.stopPropagation(); usagePop.classList.remove("open"); vscode.postMessage({ type: "compact" }); };
    document.getElementById("upDetails").onclick = (e) => { e.stopPropagation(); vscode.postMessage({ type: "stats" }); };
  }
  const imgBar = document.getElementById("imgBar");
  const modelBadge = document.getElementById("modelBadge");
  const modelIconEl = document.getElementById("modelIconEl");
  const modelIcon = mentatChat.modelIcon;
  let modelName = "";
  function setModel(name) {
    modelName = String(name || "");
    modelIconEl.innerHTML = modelIcon(modelName);
    document.getElementById("serverBtn").setAttribute("aria-label", "Switch local model, now " + modelName);
    fitModel();
  }
  // A name that does not fit loses its registry and owner first, then the middle: the tag always shows. The menu has it in full.
  function fitModel() {
    const at = modelName.lastIndexOf(":"), cut = at > modelName.lastIndexOf("/") ? at : modelName.length;
    const stem = el("span", "mn-stem", modelName.slice(0, cut));
    modelBadge.replaceChildren(stem, el("span", "mn-tag", modelName.slice(cut)));
    // Fractions of a pixel count: scrollWidth rounds, and VS Code then cuts the name itself and leaves a gap.
    const text = document.createRange();
    const over = () => { text.selectNodeContents(stem); return text.getBoundingClientRect().width > stem.getBoundingClientRect().width + 0.05; };
    if (over()) stem.textContent = stem.textContent.split("/").pop();
    for (let t = stem.textContent; t.length > 1 && over();) { t = t.slice(0, -1); stem.textContent = t + "…"; }
  }
  setModel(saved().model || modelBadge.textContent);
  let pendingImages = [];
  // Up/Down recall, open chat only, in memory. histIdx === promptHistory.length: the input is not a recalled prompt.
  const promptHistory = [];
  let histIdx = 0, draft = "";
  const recalled = () => histIdx < promptHistory.length && input.value === promptHistory[histIdx];
  function remember(text) {
    if (text && text !== promptHistory[promptHistory.length - 1]) promptHistory.push(text);
    histIdx = promptHistory.length;
    draft = "";
    if (text && text[0] !== "/" && !incognito) save({ chats: true });
  }
  // What `mentat demo` left for this folder: typed into the empty box of a new chat until a message is sent, never sent by itself.
  let firstMsg = input.value;
  function offerFirst() { if (!input.value) input.value = firstMsg; }
  function focusFirst() {  // Enter is all that is left to do
    if (!firstMsg || input.value !== firstMsg || document.activeElement !== document.body) return;
    input.setSelectionRange(firstMsg.length, firstMsg.length);
    input.focus({ preventScroll: true });
  }
  // fresh: the panel empties the chat itself, before the agent's own "cleared" comes back.
  let clearsDrawn = 0;
  function emptyChat(fresh) {
    if (fresh && !busy) clearsDrawn++;  // while busy the agent answers after the old run ends: that one must clear what it still drew
    if (recalled()) { input.value = draft; syncSendState(); }  // no prompt of the chat being left stays
    forgetPrompts();
    ctxEstimate = 0;
    setRing(0, false);
    if (curJob) finishJob(curJob, "stopped");
    setReplyQuote("");
    resetAssistant();
    setBusy(false);
    hidePop();
    closeSplit(true);  // the worker belongs to the chat being left; its line opens it again there
    chatNow = null;
    offerFirst();
    showWelcome(fresh);
    fsChats();
  }
  function forgetPrompts() { promptHistory.length = 0; histIdx = 0; draft = ""; }
  let isPlan = false;
  let busy = false;
  let curAssistant = null;
  let curBody = null;
  let curRaw = "";
  let curWork = null;
  let curWorkBody = null;
  let workStart = 0;
  let workTimer = null;

  const syncJumpLatest = chat.syncJump;
  const scroll = chat.scroll;
  function scrollToLatestSoon() { chat.toLatestSoon(); }

  const MENTAT_QUOTES = [
    "It is by will alone I set my mind in motion.",
    "Walk without rhythm.",
    "Precision before force.",
    "No wasted motion.",
    "Still water holds the clearest reflection.",
    "The first step in avoiding a trap is knowing of its existence.",
    "A process cannot be understood by stopping it.",
    "Understanding must move with the flow of the process.",
    "Without change, something sleeps inside us, and seldom awakens.",
    "Deep in the human unconscious is a pervasive need for a logical universe.",
    "What do you despise? By this are you truly known.",
    "Seek freedom and become captive of your desires.",
    "Seek discipline and find your liberty.",
    "The mind can go either direction under stress.",
    "Truth suffers from too much analysis.",
    "Computation is only the beginning of comprehension.",
    "Every pattern conceals a deeper pattern.",
    "Observe the system before altering a single variable.",
    "Precision is the quietest form of power.",
    "Assumptions are the quietest source of failure.",
    "A Mentat does not guess; a Mentat computes.",
    "Clarity precedes speed.",
    "Measure twice; cut once; verify always.",
    "The simplest explanation is rarely the complete one.",
    "Noise hides the signal only from the impatient.",
    "Read the whole board before moving a piece.",
    "Small errors compound faster than large ones.",
    "Control the inputs and the outputs will follow.",
    "A calm mind sees the edge case first.",
    "Complexity is easy; simplicity requires discipline.",
    "Every bug is an unspoken assumption made visible.",
    "Trace the cause, not the symptom.",
    "Data without context is merely static.",
    "Question the premise before optimizing the method.",
    "Silence is where the sharpest deductions form.",
    "Verify the boundary; the center rarely breaks.",
    "One clean diff is worth a thousand theories.",
    "The system reveals itself to those who listen.",
    "Doubt is the whetstone of reason.",
    "Order emerges from patient attention.",
    "Never confuse motion with progress.",
    "Hold the whole graph in mind before touching a node.",
    "What is not tested is merely hoped for.",
    "Elegance is what remains when nothing else can be removed.",
    "Look where the invariants bend.",
    "A clear mind needs no external oracle.",
    "Every constraint is a guide, not a cage.",
    "Think in systems, act in small steps.",
    "The answer is already in the evidence.",
    "Patience turns impossible problems into routine ones.",
    "Master the fundamentals; the rest is composition.",
    "See what is there, not what you expect to see.",
    "Reason is a blade kept sharp by use.",
    "Begin with the facts; end with proof."
  ];
  let quotePin = saved().quotePin ?? -1;  // set by window.__mentat.pin() so mockups and their real renders show the same quote
  function pickQuote() { return MENTAT_QUOTES[quotePin >= 0 ? quotePin : Math.floor(Math.random() * MENTAT_QUOTES.length)]; }

  function setBusy(on) {
    document.body.classList.toggle("busy", !!on);
    if (busy !== on) setTimeout(() => fsTurn(on), 0);
    busy = on;
    sendBtn.style.display = on ? "none" : "inline-flex";
    stopBtn.style.display = on ? "inline-flex" : "none";
    liveStatus.classList.toggle("on", on);
    if (on) { turnLive.classList.remove("needs"); log.appendChild(turnLive); scroll(); }
    else { turnLive.querySelectorAll(".wchip").forEach((c) => c.remove()); turnLive.remove(); }  // a finished job took its line home
    if (on) {
      setQuote(pickQuote()); liveLabel.classList.remove("detail"); liveAction.textContent = "Thinking"; liveTime.textContent = "";
      runStart = Date.now(); lastEventAt = Date.now(); lastProgress = null; lastProgressAt = 0; curPhase = ""; toolCmd = "";
      curAction = "Thinking";
    } else {
      runStart = 0; stopping = false; stallBar.classList.remove("on");
    }
    if (!on && workTimer) { clearInterval(workTimer); workTimer = null; }
  }

  // Starters: the group in the + menu. Defaults are this list (label 2 words max, hint = tooltip). Custom starters are
  // markdown files in .mentat/starters/ (repo) and ~/.mentat/starters/ (user), sent by the extension host.
  // Order: pinned, repo, user, defaults; at most 8; never reordered by use. Right-click hides one.
  // Each starter also runs as /id in chat. ctx asks the host to add context: "file" (active file),
  // "problems" (VS Code diagnostics).
  const ICON = {
    folder: '<path d="M2 3.5h4.5l1.5 1.5H14v7.5H2z"/>',
    file: '<path d="M4 2h5l3 3v9H4zM9 2v3h3"/>',
    flask: '<path d="M6 2v4L2.8 12.2A1.2 1.2 0 0 0 3.9 14h8.2a1.2 1.2 0 0 0 1.1-1.8L10 6V2M5 2h6"/>',
    branch: '<circle cx="4.5" cy="4" r="1.6"/><circle cx="4.5" cy="12" r="1.6"/><circle cx="11.5" cy="8" r="1.6"/><path d="M4.5 5.6v4.8M6 4.3c3 .3 4 1.5 4.3 2.4"/>',
    doc: '<path d="M3 2.5h7.5L13 5v8.5H3zM5.5 7h5M5.5 9.5h5"/>',
    search: '<circle cx="7" cy="7" r="4.2"/><path d="M10.2 10.2 14 14"/>',
    wrench: '<path d="M10.5 2.5a3 3 0 0 0-2.8 4L2.5 11.7l1.8 1.8 5.2-5.2a3 3 0 0 0 4-2.8l-1.7 1.2-1.6-.4-.4-1.6z"/>',
    check: '<path d="M3 8.5 6.2 11.5 13 4.5"/>',
    commit: '<circle cx="8" cy="8" r="2.6"/><path d="M1.5 8h3.9M10.6 8h3.9"/>',
    spark: '<path d="M8 2v3M8 11v3M2 8h3M11 8h3M4 4l2 2M10 10l2 2M12 4l-2 2M6 10l-2 2"/>',
    ghost: '<path d="M2.5 14V7.5a5.5 5.5 0 0 1 11 0V14c-.9.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0z" fill="currentColor" fill-opacity=".16"/><ellipse cx="6" cy="7.6" rx="1" ry="1.3" fill="currentColor" stroke="none"/><ellipse cx="10" cy="7.6" rx="1" ry="1.3" fill="currentColor" stroke="none"/>',
  };
  const DEFAULT_STARTERS = [
    { id: "explain", label: "Explain project", hint: "Map the codebase", icon: "folder", prompt: "Summarize this project's structure and how the main pieces fit together." },
    { id: "explain-file", label: "Explain file", hint: "The file open in the editor", icon: "file", ctx: "file", prompt: "Explain what the active file does, its main parts, and how it fits into the project." },
    { id: "fix-problems", label: "Fix problems", hint: "Errors and warnings from VS Code", icon: "wrench", ctx: "problems", prompt: "Fix these problems reported by VS Code. Change as little as possible." },
    { id: "fix-tests", label: "Fix tests", hint: "Run the tests, fix failures", icon: "flask", prompt: "Run the tests and fix any failures." },
    { id: "write-tests", label: "Write tests", hint: "Tests for the open file", icon: "check", ctx: "file", prompt: "Write focused tests for the active file, using the project's existing test style, and run them." },
    { id: "review", label: "Review changes", hint: () => repoHints.dirtyCount ? repoHints.dirtyCount + " uncommitted file" + (repoHints.dirtyCount === 1 ? "" : "s") : "Check the git diff", icon: "branch", prompt: "Review my uncommitted changes (git diff) for bugs and risks." },
    { id: "commit-message", label: "Draft commit", hint: "Commit message only; doesn't commit", icon: "commit", prompt: "Write a commit message for my uncommitted changes (git diff): a short summary line, then a few bullet points. Don't commit." },
    { id: "rules", label: "Project rules", hint: "Write .mentat/rules.md", icon: "doc", prompt: "/init" },
  ];
  const MAX_STARTERS = 8;
  let customStarters = [];   // from the host: { id, label, hint, icon, prompt, pin, source: "repo" | "user" }
  let hiddenStarters = [];
  let pinnedStarters = [];  // ids pinned from the mentat menu (in pin order)
  let repoHints = { dirtyCount: 0 };
  function allStarters() {
    const seen = new Set(), out = [];
    const pinIdx = (c) => { const k = pinnedStarters.indexOf(c.id); return k >= 0 ? k : c.pin ? 999 : -1; };
    const rank = (c) => (pinIdx(c) >= 0 ? 0 : c.source === "repo" ? 1 : c.source === "user" ? 2 : 3);
    const list = customStarters.concat(DEFAULT_STARTERS).map((c, i) => ({ c, i }))
      .sort((x, y) => rank(x.c) - rank(y.c) || (rank(x.c) === 0 ? pinIdx(x.c) - pinIdx(y.c) : 0) || x.i - y.i);
    for (const { c } of list) { if (!seen.has(c.id)) { seen.add(c.id); out.push(c); } }
    return out;
  }
  function getStarters() {
    return allStarters().filter((c) => !hiddenStarters.includes(c.id)).slice(0, MAX_STARTERS);
  }
  function findStarter(id) { return allStarters().find((c) => c.id === id); }
  function starterHtml(c) {
    const hint = typeof c.hint === "function" ? c.hint() : (c.hint || "");
    return '<button class="starter" data-starter="' + escHtml(c.id) + '" data-tip="' + escHtml(hint + (hint ? " · " : "") + "/" + c.id) + '">'
      + '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">' + (ICON[c.icon] || ICON.spark) + '</svg>'
      + '<span class="s-label">' + escHtml(c.label) + '</span></button>';
  }
  function paintStarters() { document.getElementById("startersMenu").innerHTML = getStarters().map(starterHtml).join(""); }
  paintStarters();
  const GHOST_SVG = '<svg class="w-sigil" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"><path d="M2.5 14V7.5a5.5 5.5 0 0 1 11 0V14c-.9.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0z" fill="currentColor" fill-opacity=".16"/><ellipse cx="6" cy="7.6" rx="1" ry="1.3" fill="currentColor" stroke="none"/><ellipse cx="10" cy="7.6" rx="1" ry="1.3" fill="currentColor" stroke="none"/></svg>';
  let incognito = false;
  const SIGIL_SVG = '<svg class="w-sigil" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="butt">'
    + '<g class="lg-turn"><g transform="rotate(-45 12 12)"><path class="lg-a" d="M22 7 H10 Q7 7 7 10 V17"/><path class="lg-b" d="M2 17 H14 Q17 17 17 14 V7"/></g><path class="lg-slash" pathLength="1" d="M14 4.5 10 19.5"/></g>'
    + '<g class="lg-code"><g transform="rotate(-45 12 12)" stroke-dasharray="0 7.4 14 40"><path transform="translate(-2.1 -2.1)" d="M22 7 H10 Q7 7 7 10 V17"/><path transform="translate(2.1 2.1)" d="M2 17 H14 Q17 17 17 14 V7"/></g><path d="M14 4.5 10 19.5"/></g></svg>';
  // A ghost chat is still mentat: the logo and wordmark stay. A small ghost drifts onto the logo's corner and stays
  // as a badge (.w-ghost, shown by .welcome.ghost), and the line under the wordmark says what it means.
  // Ghost chat switch: the ghost in the panel's top right corner (.ghost-bar). It shows on the new-chat screen
  // (a dim ghost, click to turn on) and stays lit through a ghost chat as its sign; once the first message is
  // sent the choice is locked. A saved chat has no bar.
  const ghostSwitch = document.getElementById("ghostSwitch");
  const GHOST_SUB = "Nothing in this chat is saved.";
  const welcomeSubText = () => (incognito ? GHOST_SUB : welcomeQuote);
  ghostSwitch.onclick = (e) => {
    e.stopPropagation();
    if (log.querySelector(".welcome")) vscode.postMessage({ type: "set_incognito", on: !incognito });
  };
  let welcomeQuote = "";
  // The logo starts as </> and makes a half turn into itself (panel.css): once when mentat loads, once per new chat, and
  // on hover, again after LOGO_REST while the pointer stays. Reduced motion (the system's, or VS Code's own setting) gets
  // a fade instead, and no repeat.
  const LOGO_REST = 3000;
  const lessMotion = () => document.body.classList.contains("vscode-reduce-motion") || matchMedia("(prefers-reduced-motion: reduce)").matches;
  let logoRest = 0, logoPlays = 0;
  function playLogo(hover) {
    const logo = log.querySelector(".w-sigil");
    if (!logo || logo.dataset.play) return;
    clearTimeout(logoRest);
    logoPlays++;
    const calm = lessMotion();
    logo.dataset.play = (calm ? "fade" : "turn") + (hover ? "-hover" : "");
    Promise.allSettled(logo.getAnimations({ subtree: true }).map((a) => a.finished)).then(() => {
      delete logo.dataset.play;
      if (!calm) logoRest = setTimeout(() => { if (logo.parentElement.matches(":hover")) playLogo(true); }, LOGO_REST);
    });
  }
  log.addEventListener("pointerover", (e) => {
    const slot = e.target.closest(".w-sigil-slot");
    if (slot && !slot.contains(e.relatedTarget)) playLogo(true);
  });
  // fresh: mentat just loaded or a new chat was opened (not a redraw), so the logo plays.
  function showWelcome(fresh) {
    const shown = log.querySelector(".welcome");
    if (shown) {
      // Already on screen (Ghost chat on/off): update it in place, so its quote stays and a playing logo is not cut.
      for (const x of Array.from(log.children)) if (x !== shown) x.remove();
      paintWelcomeGhost();
    } else drawWelcome();
    syncHint();
    syncSendState();
    if (fresh) focusFirst();
    syncJumpLatest();
    vscode.postMessage({ type: "list_sessions" });
    vscode.postMessage({ type: "get_starters" });
    if (fresh) playLogo();
  }
  // The empty box. Until this workspace has a first chat, the new chat screen shows one fixed hint there. saved().chats is
  // the last answer known, so a reload shows the right text at once.
  const BASE_PLACEHOLDER = input.placeholder, FIRST_HINT = "Try: explain this project";
  let pastChats = [];
  function syncHint() {
    input.placeholder = incognito ? "Ghost chat" : log.querySelector(".welcome") && !saved().chats ? FIRST_HINT : BASE_PLACEHOLDER;
  }
  function drawWelcome() {
    composerCard.parentElement.getAnimations().forEach((x) => x.cancel());  // a new chat right after the first message
    document.querySelectorAll(".welcome.leaving").forEach((x) => x.remove());
    welcomeQuote = pickQuote();
    log.innerHTML = '<div class="welcome' + (incognito ? ' ghost' : '') + '">'
      + '<span class="w-sigil-slot">' + SIGIL_SVG + GHOST_SVG.replace(' class="w-sigil"', ' class="w-ghost" aria-hidden="true"') + '</span>'
      + '<div class="welcome-title">mentat</div>'
      + '<div class="welcome-sub">' + escHtml(welcomeSubText()) + '</div></div>';
  }
  // The line under the wordmark keeps the room of its first text, so another text there (ghost, a mode notice) never moves
  // the logo: its height where it is under the wordmark, its width (panel.css --sub-w) where it is beside it.
  function holdSub(sub) {
    if (sub.style.minHeight) return;
    sub.style.minHeight = sub.offsetHeight + "px";
    if (getComputedStyle(sub.parentElement).flexDirection === "row") sub.style.setProperty("--sub-w", sub.getBoundingClientRect().width + "px");
  }
  function paintWelcomeGhost() {
    const w = log.querySelector(".welcome");
    if (!w) return;
    w.classList.toggle("ghost", incognito);
    const sub = w.querySelector(".welcome-sub:not(.note)");
    if (!sub || sub.textContent === welcomeSubText()) return;
    holdSub(sub);
    sub.textContent = welcomeSubText();
  }
  showWelcome(true);

  // A short mode notice on the new chat screen: it takes the tagline's place (same height, one line), then
  // the quote comes back. Nothing moves and nothing is added to the chat.
  let welcomeNoteTimer = 0;
  function flashWelcomeNote(ev) {
    const sub = log.querySelector(".welcome .welcome-sub");
    if (!sub) return;
    clearTimeout(welcomeNoteTimer);
    holdSub(sub);
    sub.className = "welcome-sub note" + (ev.mode === "shai-hulud" ? " worm" : "");
    sub.setAttribute("role", "status");
    sub.dataset.tip = Array.isArray(ev.folders) ? ev.folders.join("\n") : "";
    sub.textContent = "";
    const ic = wormModeBtn && ev.mode === "shai-hulud" ? wormModeBtn.querySelector("svg") : null;
    if (ic) sub.appendChild(ic.cloneNode(true));
    const t = document.createElement("span");
    t.textContent = String(ev.text || "");
    sub.appendChild(t);
    welcomeNoteTimer = setTimeout(() => {
      if (!sub.isConnected) return;
      sub.className = "welcome-sub";
      sub.removeAttribute("role"); delete sub.dataset.tip;
      sub.textContent = welcomeSubText();
    }, 3500);
  }

  function clearWelcome() {
    const w = log.querySelector(".welcome");
    if (!w) return;
    w.remove();
    syncHint();
    fitInput();
  }
  // The first message: the input slides from the middle to the bottom while the logo and its line fade where they are.
  // The one movement on this screen (issue 721), and none with reduced motion.
  function leaveWelcome() {
    const w = log.querySelector(".welcome"), wrap = composerCard.parentElement;
    if (!w || lessMotion()) { clearWelcome(); return; }
    const at = w.getBoundingClientRect(), from = wrap.getBoundingClientRect().top, opacity = getComputedStyle(w).opacity;
    clearWelcome();
    const dy = from - wrap.getBoundingClientRect().top;
    if (!dy) return;
    const timing = { duration: 200, easing: "ease-out" };
    wrap.animate([{ transform: "translateY(" + dy + "px)" }, { transform: "none" }], timing);
    w.classList.add("leaving");
    Object.assign(w.style, { left: at.left + "px", top: at.top + "px", width: at.width + "px", height: at.height + "px" });
    document.body.append(w);
    w.animate([{ opacity }, { opacity: 0 }], timing).finished.finally(() => w.remove());
  }

  function renderDiffHtml(diffText) {
    return (diffText || "").split("\n").map((line) => {
      const safe = escHtml(line);
      // Every line is its own block, joined with nothing: a "\n" between block spans drew a blank line under each.
      const cls = line.startsWith("+") && !line.startsWith("+++") ? "diff-add"
        : line.startsWith("-") && !line.startsWith("---") ? "diff-del" : line.startsWith("@@") ? "diff-hunk" : "diff-ctx";
      return '<span class="' + cls + '">' + (safe || " ") + "</span>";
    }).join("");
  }

  function diffStats(diffText) {
    let add = 0, del = 0;
    for (const line of (diffText || "").split("\n")) {
      if (line.startsWith("+") && !line.startsWith("+++")) add++;
      else if (line.startsWith("-") && !line.startsWith("---")) del++;
    }
    return { add, del };
  }

  function runStarter(c, extra, typed) {
    if (c.prompt === "/init") { input.value = "/init"; sendTask(); return; }
    input.value = c.prompt + (extra ? "\n\n" + extra : "");
    sendTask(c.ctx || "", typed);
  }
  log.addEventListener("click", (e) => {
    const fl = e.target.closest(".file-link");
    if (fl) {
      e.preventDefault();
      vscode.postMessage({ type: "open_file", path: fl.getAttribute("data-path"), line: Number(fl.getAttribute("data-line") || 1) });
      return;
    }
    const runBtn = e.target.closest(".run-code-btn");
    if (runBtn) {
      const cmd = decodeURIComponent(runBtn.getAttribute("data-code") || "");
      if (cmd) vscode.postMessage({ type: "run_in_terminal", command: cmd });
      return;
    }
    const btn = e.target.closest(".copy-btn");
    if (!btn) return;
    const code = decodeURIComponent(btn.getAttribute("data-code") || "");
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(code).then(() => {
        btn.innerHTML = CHECK_SVG;
        setTimeout(() => { btn.innerHTML = COPY_SVG; }, 1200);
      });
    }
  });

  function addMsg(cls, text) {
    clearWelcome();
    const el = document.createElement("div");
    el.className = "msg " + cls;
    if (cls === "user" && text) {
      el.innerHTML = renderMarkdown(text, false);
      // With a quote, the rail and the job title go by the person's own words.
      if (el.querySelector(".md-quote")) el.dataset.turn = ownWords(text) || "Quote";
    } else {
      el.textContent = text;
    }
    log.appendChild(el);
    scroll();
    if (cls === "user") syncTurnRail();
    return el;
  }

  function ensureAssistant() {
    if (!curAssistant) {
      curAssistant = addMsg("assistant", "");
      curBody = document.createElement("div");
      curAssistant.appendChild(curBody);
      curRaw = "";
      curWork = null;
      curWorkBody = null;
    }
    return curAssistant;
  }

  // ---- Worker line (Dec 17, "worker chips"): the chat shows the conductor's one-line ack, then ONE fixed-height
  // line per worker job: a hook, the task title and a small status mark. Nothing in the chat grows or moves while
  // the worker runs. Hover or click the mark for the step checklist (an overlay, no layout shift). Click the title
  // to open the full transcript beside the chat (worker.js), where the person can also reply to the worker.
  function ensureWork() {
    ensureAssistant();
    if (!workStart) {
      workStart = Date.now();
      if (workTimer) clearInterval(workTimer);
      workTimer = setInterval(() => {
        if (busy) {
          const s = Math.max(1, Math.round((Date.now() - workStart) / 1000));
          if (s % 6 === 0 && !liveLabel.classList.contains("detail")) setQuote(pickQuote());
        }
      }, 1000);
    }
    return curAssistant;
  }
  const HOOK_SVG = '<svg class="wc-hook" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"><path d="M3 1.5v4.5a4 4 0 0 0 4 4h5"/></svg>';
  const jobs = new Map();
  let cpJob = null;  // the last job with checkpoints: an undo made after its run still shows there
  let curJob = null, jobSeq = 0, splitJob = 0, editorJob = 0, pendingThink = "";
  const AUTO_STEPS = ["Look at the code", "Make the changes", "Run checks", "Report back"];
  // A question about the code (summarize, explain, review...) never edits, so the four phases above sat at 0/4 for
  // the whole run. It gets its own three steps; if its worker starts editing after all, it switches to the four.
  const READ_STEPS = ["Find the relevant files", "Read them", "Write the answer"];
  const READ_ASK = /^\s*(?:\/explain\b|summari[sz]e|explain|describe|what\b|what's|why\b|how (?:does|do|is|are|can|would)|where\b|which\b|who\b|list\b|show me|tell me|give me an? (?:overview|summary)|walk me through|review|find\b|look at|check (?:what|how|whether|if)|is there|are there|does\b|do we|can you (?:explain|summari[sz]e|tell|describe|find|show))/i;
  const CHANGE_WORDS = /\b(?:fix|add|change|edit|write|create|implement|refactor|rename|remove|delete|update|make|bump|install|commit|push|merge|apply|replace|move|convert|generate|set up|run)\b/i;
  function readOnlyAsk(text) {
    if (curMode === "ask") return true;
    const t = firstLine(text);
    return READ_ASK.test(t) && !CHANGE_WORDS.test(t.replace(/^\s*\S+/, ""));
  }
  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
  function firstLine(t) { return (String(t || "").split("\n").map((x) => x.trim()).find(Boolean) || "").slice(0, 120); }
  function lastUserText() {
    const u = Array.from(log.querySelectorAll(".msg.user")).pop();
    return u ? u.dataset.turn || u.textContent : "";
  }
  function shortTitle(t) {
    t = firstLine(t).replace(/^\/\S+\s*/, "") || "Work on the request";
    if (t.length > 60) t = t.slice(0, 60).replace(/\s+\S*$/, "") + "…";
    return t.charAt(0).toUpperCase() + t.slice(1);
  }
  // Steps for the checklist: the worker's own (checklist tool), else an accepted plan, else four fixed phases
  // ticked off from what the worker actually did.
  function jobSteps(job) {
    if (job.steps.length) {
      return job.steps.map((text, i) => ({ text, state: i < job.done ? "done" : (i === job.done && job.status !== "done" ? (job.status === "working" || job.status === "needs" ? "cur" : "stopped") : (job.status === "done" ? "done" : "todo")) }));
    }
    const f = job.flags, fin = job.status !== "working" && job.status !== "needs";
    if (job.kind === "read" && !f.edit) {
      // Find (start) -> Read (first file read) -> Write the answer (the worker writes its reply after using tools).
      const cur = [true, f.read, f.report].lastIndexOf(true);
      return READ_STEPS.map((text, i) => {
        let state = i < cur ? "done" : i === cur ? "cur" : "todo";
        if (fin) state = job.status === "done" || i < cur ? "done" : i === cur ? "stopped" : "todo";
        return { text, state };
      });
    }
    // "Report back" is reached when the worker writes its answer after using tools (a read-only task never edits
    // or checks, so before this it sat on "Look at the code" 0/4 for the whole run).
    // A command run before any edit is still looking, and an edit after a check is making changes again (issue 529).
    const reached = [true, f.edit, f.checking, fin || f.report];
    let cur = reached.lastIndexOf(true);
    return AUTO_STEPS.map((text, i) => {
      let state = i < cur ? ((i === 1 && !f.edit) || (i === 2 && !f.check) ? "todo" : "done") : i === cur ? "cur" : "todo";
      if (fin) state = i === 3 ? (job.status === "done" ? "done" : "stopped") : (i === 0 || (i === 1 && f.edit) || (i === 2 && f.check)) ? "done" : "skip";
      return { text, state };
    });
  }
  function jobMeta(job) {
    return { id: job.id, title: job.title, status: job.status, steps: jobSteps(job), auto: !job.steps.length,
      start: job.start, end: job.end, now: job.now, model: job.model, ctx: job.ctx };
  }
  function startJob(title, ack) {
    if (curJob) { const j = curJob; finishJob(j, "done"); jobEvent(j, { type: "end", how: "Done" }); }
    const box = ensureWork();
    const id = ++jobSeq;
    if (ack) {
      let a = box.querySelector(":scope > .ack");
      if (!a) { a = el("div", "ack"); box.insertBefore(a, box.firstChild); }
      a.innerHTML = renderMarkdown(ack, false);
    }
    // While it runs the line sits in #turnLive, last in the chat; finishJob puts it back under its ack.
    let chips = box.querySelector(":scope > .wchips");
    if (!chips) { chips = el("div", "wchips"); box.insertBefore(chips, curBody); }
    const chip = el("div", "wchip working");
    chip.dataset.job = String(id);
    chip.innerHTML = HOOK_SVG;
    const t = el("button", "wc-title", title);
    t.dataset.tip = "Open the worker's transcript";
    const ind = el("button", "wc-ind");
    ind.setAttribute("aria-label", "Worker steps");
    ind.innerHTML = '<span class="wc-dots"><i></i><i></i><i></i></span><span class="wc-mark"></span>';
    // Live progress on the line itself (issues 313, 303): steps done and time, ticking every second while it works.
    const meta = el("span", "wc-meta");
    const more = el("span", "wc-more");
    more.innerHTML = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="m6 4 4 4-4 4"/></svg>';
    chip.append(t, ind, meta, more);
    turnLive.insertBefore(chip, live.el);
    const asks = log.querySelectorAll(".msg.user");
    const job = { id, title, ask: asks[asks.length - 1] || null, status: "working", steps: [], done: 0, flags: { edit: false, check: false, checking: false, read: false, report: false }, kind: readOnlyAsk(lastUserText()) ? "read" : "change", start: Date.now(), end: 0,
      events: [], chip, home: chips, ind, meta, now: "", stepAt: Date.now(), stepTools: 0, model: hasOrchestrator ? "" : modelName, ctx: null };
    jobs.set(id, job);
    curJob = job;
    chip.onclick = () => openSplit(job);
    ind.onmouseenter = () => showPop(job, false);
    ind.onmouseleave = () => { if (!pop.classList.contains("pinned")) hidePop(); };
    ind.onclick = (e) => { e.stopPropagation(); if (popJob === job && pop.classList.contains("pinned")) hidePop(); else showPop(job, true); };
    if (pendingThink) { jobEvent(job, { type: "think", text: pendingThink }); pendingThink = ""; }
    scroll();
    return job;
  }
  function ensureJob() {
    if (curJob) return curJob;
    const job = startJob(shortTitle(lastUserText()), "");
    // Single-agent mode: narration streamed before the first tool belongs to the worker's transcript.
    if (curRaw.trim()) { jobEvent(job, { type: "say", text: curRaw }); curRaw = ""; if (curBody) { curBody.innerHTML = ""; curBody.dataset.shown = ""; } }
    return job;
  }
  const STATUS_MARK = { done: "✓", stopped: "■", failed: "!", unfinished: "!", needs: "needs you" };
  function setJobStatus(job, status) {
    if (!job || job.status === status) return;
    job.status = status;
    jobTick(job);
    job.chip.className = "wchip " + status + (splitJob === job.id ? " viewing" : "");
    job.ind.querySelector(".wc-mark").textContent = STATUS_MARK[status] || "";
    job.ind.setAttribute("aria-label", "Worker " + (status === "working" ? "working" : status) + " · steps");
    jobChanged(job);
  }
  function finishJob(job, status) {
    if (!job) return;
    job.end = job.end || Date.now();
    job.now = "";
    job.home.appendChild(job.chip);
    setJobStatus(job, status);
    if (curJob === job) curJob = null;
  }
  // Every worker event is kept on its job (the transcript is rebuilt from them) and forwarded while it is open.
  const MAX_JOB_EVENTS = 4000;
  function jobEvent(job, ev) {
    if (!job) return;
    ev = Object.assign({ at: Date.now() }, ev);  // the transcript shows real step durations, also when replayed
    job.events.push(ev);
    if (job.events.length > MAX_JOB_EVENTS) job.events.splice(0, job.events.length - MAX_JOB_EVENTS);
    if (ev.type === "tool_start") {
      const n = String(ev.name || "");
      if (/^(write_file|append_file|replace_in_file|replace_lines|remote_write)$/.test(n)) { job.flags.edit = true; job.flags.checking = false; }
      if (/^(run_command|review|remote_exec)$/.test(n)) { job.flags.check = true; job.flags.checking = job.flags.edit; }
      if (/^(read_file|remote_read|outline)$/.test(n)) job.flags.read = true;
      if (n !== "checklist") { job.now = (STEP_VERB[n] || n.replace(/_/g, " ")) + " " + firstLine(ev.detail).slice(0, 60); job.tools = (job.tools || 0) + 1; job.stepTools = (job.stepTools || 0) + 1; job.flags.report = false; job.toolAt = ev.at; }
    } else if (ev.type === "say") {
      if (job.tools && String(ev.text || "").trim() && !job.flags.report) { job.flags.report = true; job.now = "Writing the report"; }
    } else if (ev.type === "checklist" || ev.type === "plan") {
      if (Array.isArray(ev.steps) && ev.steps.length) job.steps = ev.steps.map((x) => String(x)).slice(0, 12);
      const done = Math.max(0, Number(ev.done) || 0);
      if (done !== job.done) { job.stepAt = ev.at; job.stepTools = 0; }  // a new step: its own call count and time (issue 300)
      job.done = done;
    } else if (ev.type === "run_start") {
      if (ev.model) job.model = String(ev.model);
    } else if (ev.type === "worktree") {
      job.branch = String(ev.branch || "");
      job.base = String(ev.base || "");
    } else if (ev.type === "checkpoint") {
      job.cps = job.cps || [];
      job.cps.push({ sha: String(ev.sha || ""), label: String(ev.label || ""), n: Number(ev.n) || job.cps.length + 1 });
      if (ev.branch) job.branch = String(ev.branch);
    }
    if (splitJob === job.id) workerView.event(job.id, jobMeta(job), ev);
    if (editorJob === job.id) vscode.postMessage({ type: "worker_event", job: job.id, meta: jobMeta(job), ev });
    if (popJob === job && pop.classList.contains("open")) renderPop(job);
    jobTick(job);
  }
  function since(t, end) { return fmtElapsed(Math.max(end ? 1 : 0, Math.round(((end || Date.now()) - t) / 1000))); }
  function calls(n) { return n + (n === 1 ? " call" : " calls"); }
  // The worker line's text. Working: "2/6 · 4m 12s" (or just the time before a checklist). Finished: what it did and
  // how long it took, failures included (issue 570). It takes the place of the "Done" line under the answer.
  function jobTick(job) {
    if (!job || !job.meta) return;
    if (job.status !== "working" && job.status !== "needs") {
      const parts = job.acts ? job.acts.parts.map((p) => el("span", p.bad ? "acts-bad" : "", p.t)) : [];
      const how = { stopped: "Stopped", failed: "Failed", unfinished: "Not finished" }[job.status];
      const done = job.steps.length && job.status !== "done" ? [Math.min(job.done, job.steps.length) + "/" + job.steps.length] : [];
      const bits = [...(how ? [how] : []), ...done, ...parts];
      job.meta.replaceChildren(...bits.flatMap((b, i) => (i ? [" \u00b7 ", b] : [b])),
        el("span", "wc-took", (bits.length ? " \u00b7 " : "") + since(job.start, job.end)));
      job.meta.dataset.tip = job.acts ? job.acts.title : "";
      job.meta.dataset.tipKind = "list";  // a list of what ran, one line each
      return;
    }
    const steps = job.steps.length ? jobSteps(job) : [];
    const done = steps.filter((x) => x.state === "done" || x.state === "skip").length;
    job.meta.textContent = (steps.length ? done + "/" + steps.length + " · " : "") + since(job.start);
  }
  function jobChanged(job) {
    if (popJob === job && pop.classList.contains("open")) renderPop(job);
    if (splitJob === job.id) workerView.event(job.id, jobMeta(job), null);
    if (editorJob === job.id) vscode.postMessage({ type: "worker_event", job: job.id, meta: jobMeta(job), ev: null });
  }
  const STEP_VERB = { run_command: "Run", read_file: "Read", list_files: "List", search: "Search", outline: "Outline",
    write_file: "Write", append_file: "Append", replace_in_file: "Edit", replace_lines: "Edit", ask_specialist: "Ask",
    review: "Review", submit_plan: "Plan", remote_read: "Read", remote_write: "Write", remote_exec: "Run" };
  // The worker's transcript opens inside this view (#worker-drilldown): over the chat with a back button when the
  // view is narrow, as a second column beside the chat when it is 600px or wider (panel.css). The chat stays the
  // main page; "Open in editor" in the transcript's header still offers an editor tab.
  // Mounted in a child: .wk (worker.css, display:flex) on #workerView itself overrode its display:none, so the
  // empty transcript covered the chat on every load and Back did nothing (no worker was open).
  const workerViewEl = document.getElementById("workerView");
  const workerView = window.mentatWorker.mount(workerViewEl.appendChild(document.createElement("div")), {
    post: (m) => vscode.postMessage({ type: "worker_steer", job: m.job, text: m.text }),
    onBack: () => closeSplit(),
    onNeeds: () => {  // its question waits in the chat: go to that card
      const card = ovPending().pop();
      if (!card) return;
      if (window.innerWidth < 600) { ovFrom = false; closeSplit(); }
      else if (fsBody.contains("fs-full")) fsToggle("wide");  // the question must be in view before a key can answer it
      chat.unpin();
      card.scrollIntoView({ block: "center" });
      const b = card.querySelector(".card-actions button, .card-actions input");
      if (b) b.focus({ preventScroll: true });
    },
    onPopOut: (id) => { const j = jobs.get(id); if (!j) return; closeSplit(); editorJob = id; vscode.postMessage({ type: "open_worker", job: { meta: jobMeta(j), events: j.events } }); },
  });
  function openSplit(job) {
    hidePop();
    ovClose(); cxClose();
    splitJob = job.id; ovFrom = rightHidden = false;
    document.body.classList.add("wv-open");  // shown first: a hidden list of steps can't scroll to the current one
    sideSync();
    workerView.load({ meta: jobMeta(job), events: job.events });
    updatePlanBtn();
    requestAnimationFrame(() => { workerView.sync(); chat.sync(); });
    renderLive();
    log.querySelectorAll(".wchip.viewing").forEach((c) => c.classList.remove("viewing"));
    job.chip.classList.add("viewing");
  }
  // auto: mentat closed it, so the keyboard stays where the person has it, unless that was in the closed view.
  function closeSplit(auto) {
    const refocus = !auto || workerViewEl.contains(document.activeElement);
    const back = ovFrom && !auto;
    ovFrom = false;
    document.body.classList.remove("wv-open");  // Back always returns to the chat, even with no worker open
    const j = jobs.get(splitJob);
    if (j) j.chip.classList.remove("viewing");
    splitJob = 0;
    sideSync();
    if (back) ovOpen();
    else if (refocus) input.focus();
  }
  // A worker that finished well closes its view: the report is in the chat. It stays while the person is reading,
  // selecting or typing in it. One that failed, stopped or did not finish stays too.
  function closeDone(job) {
    if (job && splitJob === job.id && job.status === "done" && !workerView.reading()) closeSplit(true);
  }
  // An opened chat gets the lines of its workers back (they live as long as this panel).
  function homeJobs(ask, box) {
    const mid = ask && ask.dataset.mid;
    const mine = mid ? Array.from(jobs.values()).filter((j) => j.ask && j.ask.dataset.mid === mid) : [];
    if (!mine.length) return;
    const chips = el("div", "wchips");
    for (const j of mine) { j.ask = ask; j.home = chips; chips.append(j.chip); }
    box = box || addMsg("assistant", "");
    box.prepend(chips);
  }
  // The step popover: one element, positioned over the chat under the mark. Hover shows it, click pins it.
  const pop = el("div", "wpop");
  pop.setAttribute("role", "dialog");
  document.body.appendChild(pop);
  let popJob = null;
  function showPop(job, pinned) {
    popJob = job;
    pop.classList.add("open");  // shown first: a hidden spinner has no animation to keep steady
    renderPop(job);
    pop.classList.toggle("pinned", !!pinned);
    const r = job.ind.getBoundingClientRect();
    const w = Math.min(280, window.innerWidth - 16);
    pop.style.width = w + "px";
    pop.style.left = Math.max(8, Math.min(r.left - 12, window.innerWidth - w - 8)) + "px";
    const h = pop.offsetHeight;
    pop.style.top = (r.bottom + 4 + h > window.innerHeight - 8 ? Math.max(8, r.top - h - 4) : r.bottom + 4) + "px";
  }
  function hidePop() { pop.classList.remove("open", "pinned"); popJob = null; }
  function renderPop(job) {
    const steps = jobSteps(job);
    const done = steps.filter((s) => s.state === "done" || s.state === "skip").length;
    pop.innerHTML = "";
    const head = el("div", "wp-head");
    head.append(el("span", "wp-title", job.steps.length ? "Steps" : "Progress"), el("span", "wp-count", done + "/" + steps.length));
    pop.appendChild(head);
    const live = job.status === "working" || job.status === "needs";
    for (const s of steps) {
      const row = el("div", "wp-step " + s.state);
      row.append(el("span", "wp-ic"), el("span", "wp-tx", s.text));
      // The current step counts its own calls and time, so a long exploring step visibly moves (issue 300).
      if (live && s.state === "cur") row.appendChild(el("span", "wp-sub", (job.steps.length ? calls(job.stepTools || 0) + " · " + since(job.stepAt) : calls(job.tools || 0) + " · " + since(job.start))));
      row.dataset.tip = s.text;
      pop.appendChild(row);
    }
    // Checkpoints: one commit per finished step in the worker's worktree. "Undo to here" puts the files back as
    // they were at that point (as a new commit, so it can be redone from the list too).
    const cps = (job.cps || []).slice(-6);
    if (cps.length) {
      const ch = el("div", "wp-head wp-cphead");
      ch.append(el("span", "wp-title", "Checkpoints"), el("span", "wp-count wp-branch", job.branch || ""));
      pop.appendChild(ch);
      const rows = [{ sha: job.base, label: "Before the worker started", start: true }].filter((r) => r.sha).concat(cps);
      rows.forEach((c, i) => {
        const row = el("div", "wp-cp");
        row.append(el("span", "wp-cpn", c.start ? "0" : String(c.n)), el("span", "wp-tx", c.label));
        row.dataset.tip = c.label;
        if (i < rows.length - 1) {
          const b = el("button", "wp-undo", "Undo to here");
          b.disabled = busy && curJob === job;
          b.dataset.tip = b.disabled ? "Stop the worker first" : "Restore the files here";
          b.onclick = (e) => { e.stopPropagation(); vscode.postMessage({ type: "restore_checkpoint", sha: c.sha }); hidePop(); };
          row.appendChild(b);
        }
        pop.appendChild(row);
      });
    }
    const foot = el("div", "wp-now", job.status === "needs" ? "Waiting for you in the chat" : job.now ? "Now: " + job.now : job.status === "working" ? "Thinking" : "");
    pop.appendChild(foot);
    const open = el("button", "wp-open", "Open transcript");
    open.onclick = (e) => { e.stopPropagation(); openSplit(job); };
    pop.appendChild(open);
    // Every render makes a new spinner. Pinned to the page's clock, it carries on where the last one was (issue 529).
    for (const a of pop.getAnimations({ subtree: true })) if (a.animationName === "wp-spin") a.startTime = 0;
  }
  document.addEventListener("click", (e) => { if (pop.classList.contains("open") && !pop.contains(e.target)) hidePop(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") hidePop(); });
  log.addEventListener("scroll", () => { if (pop.classList.contains("open")) hidePop(); });
  function stepWaiting(on) {
    if (!curJob) return;
    if (on && curJob.status === "working") setJobStatus(curJob, "needs");
    else if (!on && curJob.status === "needs") setJobStatus(curJob, "working");
  }
  // "Replying to" header (like the Claude app): a reply that lands after the person wrote again (a worker's report
  // finishing behind a direct answer) goes to the bottom of the chat with one small line above it: a curved connector
  // and what it answers. Clicking the line scrolls back to the ask and marks it for a moment. A reply right under
  // its question gets no header.
  const RE_SVG = '<svg class="re-curve" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"><path d="M2.5 13V9.5a5 5 0 0 1 5-5H12"/></svg>';
  function userAfter(node) {
    return !!node && Array.from(log.querySelectorAll(".msg.user")).some((u) => node.compareDocumentPosition(u) & Node.DOCUMENT_POSITION_FOLLOWING);
  }
  function jumpToAsk(ask) {
    if (!ask || !ask.isConnected) return;
    chat.unpin();
    ask.scrollIntoView({ behavior: "smooth", block: "center" });
    ask.classList.remove("re-flash");
    void ask.offsetWidth;  // restart the mark's fade when clicked twice
    ask.classList.add("re-flash");
    clearTimeout(ask._reFlash);
    ask._reFlash = setTimeout(() => ask.classList.remove("re-flash"), 1800);
  }
  function addReHead(title, ask) {
    const h = el("button", "re-head");
    h.innerHTML = RE_SVG;
    h.appendChild(el("span", "re-title", title || "Earlier request"));
    h.dataset.tip = "Jump to the question";
    h.setAttribute("aria-label", "Replying to: " + (title || "earlier request") + ". Jump to the question");
    h.onclick = () => jumpToAsk(typeof ask === "function" ? ask() : ask);
    log.appendChild(h);
    return h;
  }
  // The person's bubble a restored reply answers: the last one before it whose text starts like the saved ask.
  function findAsk(before, askText) {
    const norm = (x) => String(x || "").replace(/[^\w]+/g, " ").trim().toLowerCase().slice(0, 40);  // markdown-proof
    const want = norm(askText);
    const us = Array.from(log.querySelectorAll(".msg.user")).filter((u) => u.compareDocumentPosition(before) & Node.DOCUMENT_POSITION_FOLLOWING);
    for (let i = us.length - 1; i >= 0; i--) {
      if (want && norm(us[i].textContent) === want) return us[i];
    }
    return null;
  }

  // A long report shows its first block in the chat; the rest is in the transcript ("Full report").
  // A finished run's report shows its first paragraphs, up to about 450 characters (a dozen lines in a
  // narrow sidebar); the rest is one click away under "Full report", in the worker's transcript.
  const REPORT_SHOW = 450;
  function reportHtml(text, job) {
    const t = String(text || "").trim();
    if (!job || t.length <= REPORT_SHOW) return renderMarkdown(t, false);
    const blocks = t.split(/\n\s*\n/);
    let head = blocks[0], i = 1;
    // "... as follows:" says nothing on its own: show the list it introduces too (cut below if long).
    if (/:\s*$/.test(head) && blocks[1]) head += "\n" + blocks[i++];
    while (i < blocks.length && !/^```/.test(blocks[i]) && head.length + blocks[i].length <= REPORT_SHOW) head += "\n\n" + blocks[i++];
    if (i >= blocks.length) return renderMarkdown(t, false);
    if (head.length > 500 || /^```/.test(head)) head = head.slice(0, 400).replace(/\s+\S*$/, "") + "…";
    return renderMarkdown(head, false) + '<button class="full-report" data-job="' + job.id + '">Full report</button>';
  }
  log.addEventListener("click", (e) => {
    const b = e.target.closest && e.target.closest(".full-report");
    if (b) { const j = jobs.get(Number(b.dataset.job)); if (j) openSplit(j); }
  });

  // The reply streams in whole blocks: only text up to the last blank line outside a code fence is shown,
  // already rendered as markdown, so nothing appears raw and then jumps when it turns into markdown.
  function renderStable() {
    let cut = -1, pos = 0, fence = false;
    for (const ln of curRaw.split("\n")) {
      if (/^\s*```/.test(ln)) fence = !fence;
      else if (!fence && !ln.trim() && pos > 0) cut = pos;
      pos += ln.length + 1;
    }
    const stable = cut > 0 ? curRaw.slice(0, cut).trim() : "";
    if (curBody.dataset.shown === String(stable.length)) return;
    curBody.dataset.shown = String(stable.length);
    curBody.innerHTML = stable ? renderMarkdown(stable, false) : "";
    scroll();
  }

  function finishWork() {
    if (workTimer) { clearInterval(workTimer); workTimer = null; }
  }

  function resetAssistant() {
    finishWork();
    curAssistant = null;
    curBody = null;
    curRaw = "";
    curWork = null;
    curWorkBody = null;
    workStart = 0;
  }

  // Images: shown like the Claude app (thumbnail in the bubble, click to enlarge), resized before sending.
  const lightbox = document.getElementById("lightbox");
  function openLightbox(src) { lightbox.querySelector("img").src = src; lightbox.classList.add("open"); }
  lightbox.onclick = () => lightbox.classList.remove("open");
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") lightbox.classList.remove("open"); });
  function imgSrc(b64) { return (b64.startsWith("/9j/") ? "data:image/jpeg;base64," : "data:image/png;base64,") + b64; }
  const MAX_IMG_SIDE = 1568;
  function fitImage(b64) {
    // Big screenshots cost thousands of context tokens; scale the longest side down to MAX_IMG_SIDE.
    return new Promise((resolve) => {
      const im = new Image();
      im.onload = () => {
        const w = im.naturalWidth, h = im.naturalHeight, k = Math.min(1, MAX_IMG_SIDE / Math.max(w, h));
        if (k >= 1 && b64.length < 2500000) { resolve(b64); return; }
        const c = document.createElement("canvas");
        c.width = Math.max(1, Math.round(w * k)); c.height = Math.max(1, Math.round(h * k));
        c.getContext("2d").drawImage(im, 0, 0, c.width, c.height);
        let out = c.toDataURL("image/png");
        if (out.length > 2500000) out = c.toDataURL("image/jpeg", 0.88);
        resolve(out.split(",")[1] || b64);
      };
      im.onerror = () => resolve(b64);
      im.src = imgSrc(b64);
    });
  }
  async function addPendingImage(b64) {
    pendingImages.push(await fitImage(b64));
    renderImgBar();
    syncSendState();
  }
  function addUserMsg(text, images, mid) {
    const el = addMsg("user", text || "");
    msgText.set(el, text || "");
    if (mid) el.dataset.mid = mid;
    if (text) addBar(el, text);
    if (images && images.length) {
      const box = document.createElement("div");
      box.className = "msg-imgs";
      images.forEach((b64) => {
        const im = document.createElement("img");
        im.className = "msg-img";
        im.alt = "pasted image";
        im.src = imgSrc(b64);
        im.onclick = () => openLightbox(im.src);
        box.appendChild(im);
      });
      el.insertBefore(box, el.firstChild);
      if (!text) el.classList.add("img-only");
      scroll();
    }
    return el;
  }
  // The conductor's react tool: an emoji pinned to the corner of a person's bubble instead of a reply.
  // Each one has a fixed meaning (orchestrator.REACTIONS), shown in a small themed hint on hover or focus.
  const REACTION_MEANINGS = {
    "👀": "Seen it, looking into it",
    "👍": "Got it, working on it",
    "✅": "Done, nothing more needed",
    "✋": "Stopped, as you asked",
  };
  function addReaction(el, emoji) {
    if (!el || !emoji) return;
    let pill = el.querySelector(":scope > .msg-react");
    if (!pill) {
      pill = document.createElement("span");
      pill.className = "msg-react";
      pill.setAttribute("role", "img");
      el.appendChild(pill);
      el.classList.add("reacted");
    }
    pill.textContent = emoji;
    const meaning = REACTION_MEANINGS[emoji.replace(/\uFE0F/g, "")] || "";
    if (meaning) { pill.dataset.tip = meaning; pill.tabIndex = 0; } else { delete pill.dataset.tip; pill.removeAttribute("tabindex"); }
    pill.setAttribute("aria-label", meaning || "Reaction " + emoji);
  }
  // ---- Edit a sent message (Claude-app style, without version branches). The pencil turns the bubble into a
  // small editor; sending it stops any running work, and the agent rewinds the chat (and its own memory) to before
  // this message and rolls the worker's files back to how they were then (rewind.py). Then the edited text goes
  // out as a new message. If files changed outside mentat since, the agent asks first (edit_confirm card).
  const msgText = new WeakMap();  // bubble -> the text as sent (the bubble itself holds rendered markdown)
  let editing = null;  // {el, html, ta} while a bubble is open for editing
  function newMid() { return "u" + Date.now().toString(36) + Math.random().toString(36).slice(2, 7); }
  // ---- Message bar (issue 674): time, quote, copy and, on the person's own messages, edit. Clicks are handled on the
  // log, because editing a bubble rebuilds what is in it. The time is drawn by CSS, so it is never part of the text.
  const BAR_ACTS = {
    quote: ["Quote in your message", '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M6.5 3.5 2.8 7.2l3.7 3.7M3 7.2h6.2a4 4 0 0 1 4 4v1"/></svg>'],
    copy: ["Copy message", COPY_SVG],
    edit: ["Edit and rerun", Q_EDIT_SVG],
  };
  function addBar(el, raw) {
    const ack = el.querySelector(":scope > .ack");
    raw = [ack ? ack.textContent.trim() : "", String(raw || "").trim()].filter(Boolean).join("\n\n");
    if (!raw) return;
    msgText.set(el, raw);
    const sent = el.classList.contains("user");
    const bar = document.createElement("div");
    bar.className = "msg-bar";
    bar.innerHTML = (sent ? ["quote", "copy", "edit"] : ["quote", "copy"]).map((k) =>
      '<button class="msg-' + k + '" data-act="' + k + '" data-tip="' + BAR_ACTS[k][0] + '" aria-label="' + BAR_ACTS[k][0] + '">' + BAR_ACTS[k][1] + "</button>").join("");
    el.appendChild(bar);
  }
  // A sent message's id starts with when it was sent, so its time survives a reload. Replies know theirs only live.
  function addLiveBar(el, raw) { el.dataset.at = Date.now(); addBar(el, raw); }
  function sentAt(el) {
    const t = el.dataset.mid ? parseInt(el.dataset.mid.slice(1, 9), 36) : Number(el.dataset.at);
    return t > 1.6e12 && t <= Date.now() + 60000 ? t : 0;
  }
  function ago(t) {
    const m = Math.max(0, Math.floor((Date.now() - t) / 60000));
    return m < 1 ? "now" : m < 60 ? m + "m" : m < 1440 ? Math.floor(m / 60) + "h" : Math.floor(m / 1440) + "d";
  }
  function stampBar(e) {
    const el = e.target.closest && e.target.closest(".msg");
    const bar = el && el.querySelector(":scope > .msg-bar"), t = bar ? sentAt(el) : 0;
    if (t && bar.dataset.ago !== ago(t)) bar.dataset.ago = ago(t);
  }
  log.addEventListener("pointerover", stampBar);
  log.addEventListener("focusin", stampBar);
  log.addEventListener("click", (e) => {
    const btn = e.target.closest(".msg-bar button");
    if (!btn) return;
    const el = btn.closest(".msg"), raw = msgText.get(el) || "";
    if (btn.dataset.act === "edit") startEdit(el);
    else if (btn.dataset.act === "quote") setReplyQuote(pickedIn(el) || raw);
    else if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(raw).then(() => {
        btn.innerHTML = CHECK_SVG;
        setTimeout(() => { btn.innerHTML = COPY_SVG; }, 1200);
      });
    }
  });
  // Text selected inside this message is quoted instead of the whole message.
  function pickedIn(el) {
    const s = window.getSelection();
    return s && !s.isCollapsed && el.contains(s.anchorNode) && el.contains(s.focusNode) ? s.toString().trim() : "";
  }
  // The quote waits above the input and goes out as "> " lines before the typed text.
  const MAX_QUOTE = 600;
  const quoteBar = document.getElementById("quoteBar");
  let quote = "";
  function setReplyQuote(text) {
    const own = ownWords(text) || String(text || "").trim();  // a quote inside the quoted message is left out
    quote = own.length > MAX_QUOTE ? own.slice(0, MAX_QUOTE).trimEnd() + "\u2026" : own;
    quoteBar.classList.toggle("has", Boolean(quote));
    quoteBar.innerHTML = "";
    if (!quote) { syncSendState(); return; }
    const t = document.createElement("div");
    t.className = "md-quote";
    t.innerHTML = renderMarkdown(quote, false);
    t.textContent = t.textContent.replace(/\s+/g, " ").trim();  // one plain line
    const rm = document.createElement("button");
    rm.dataset.tip = "Remove quote"; rm.setAttribute("aria-label", "Remove quote");
    rm.innerHTML = Q_DEL_SVG;
    rm.onclick = () => { setReplyQuote(""); input.focus(); };
    quoteBar.append(t, rm);
    syncSendState();
    input.focus();
  }
  function takeQuote(text) {
    if (!quote) return text;
    const out = quote.split("\n").map((l) => ("> " + l).trimEnd()).join("\n") + (text ? "\n\n" + text : "");
    setReplyQuote("");
    return out;
  }
  function userIndex(el) { return [...log.querySelectorAll(".msg.user")].indexOf(el); }
  function startEdit(el) {
    if (editing) cancelEdit();
    const html = el.innerHTML;
    const text = msgText.get(el) || el.textContent || "";
    const imgs = el.querySelector(":scope > .msg-imgs");
    el.classList.add("editing");
    el.innerHTML = "";
    if (imgs) el.appendChild(imgs);  // the images go with the edited text
    const ta = document.createElement("textarea");
    ta.className = "msg-edit-input";
    ta.rows = 1;
    ta.value = text;
    ta.setAttribute("aria-label", "Edit message");
    const bar = document.createElement("div");
    bar.className = "msg-edit-bar";
    const no = document.createElement("button");
    no.className = "msg-edit-btn"; no.dataset.tip = "Cancel"; no.setAttribute("aria-label", "Cancel");
    no.innerHTML = Q_DEL_SVG;
    const go = document.createElement("button");
    go.className = "msg-edit-btn go"; go.dataset.tip = "Rerun from here"; go.setAttribute("aria-label", "Rerun from here");
    go.innerHTML = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8.5 6.2 11.5 13 4.5"/></svg>';
    bar.append(no, go);
    el.append(ta, bar);
    editing = { el, html, ta, text };
    const fit = () => { ta.style.height = "auto"; ta.style.height = Math.min(ta.scrollHeight, 220) + "px"; go.disabled = !ta.value.trim(); };
    ta.addEventListener("input", fit);
    ta.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { e.preventDefault(); cancelEdit(); }
      else if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); submitEdit("ask"); }
    });
    no.onclick = (e) => { e.stopPropagation(); cancelEdit(); };
    go.onclick = (e) => { e.stopPropagation(); submitEdit("ask"); };
    fit();
    ta.focus();
    ta.setSelectionRange(ta.value.length, ta.value.length);
  }
  function cancelEdit() {
    if (!editing) return;
    const { el, html } = editing;
    editing = null;
    el.classList.remove("editing", "edit-wait");
    el.innerHTML = html;
    el.querySelectorAll(".msg-img").forEach((im) => { im.onclick = () => openLightbox(im.src); });
    log.querySelectorAll(".edit-card").forEach((c) => c.remove());
  }
  function submitEdit(code) {
    if (!editing) return;
    const text = editing.ta.value.trim();
    if (!text) return;
    editing.el.classList.add("edit-wait");
    editing.ta.readOnly = true;
    editing.sent = text;
    vscode.postMessage({ type: "edit_message", mid: editing.el.dataset.mid || null, index: userIndex(editing.el), text, code });
  }
  function editConfirm(ev) {
    log.querySelectorAll(".edit-card").forEach((c) => c.remove());
    if (!editing) return;
    const card = document.createElement("div");
    card.className = "card edit-card";
    const head = document.createElement("div");
    head.className = "card-head";
    head.textContent = ev.keep_only ? "Files can't be rolled back" : "Roll back files too?";
    card.appendChild(head);
    const list = document.createElement("ul");
    list.className = "edit-risks";
    (ev.risks || []).forEach((r) => { const li = document.createElement("li"); li.textContent = String(r); list.appendChild(li); });
    card.appendChild(list);
    const actions = document.createElement("div");
    actions.className = "card-actions";
    const pick = (code) => { card.remove(); submitEdit(code); };
    if (!ev.keep_only) {
      const roll = document.createElement("button");
      roll.className = "primary"; roll.textContent = "Roll back";
      roll.dataset.tip = "Saved first, can be undone";
      roll.onclick = () => pick("rollback");
      actions.append(roll);
    }
    const keep = document.createElement("button");
    keep.className = "outline"; keep.textContent = "Keep files";
    keep.dataset.tip = "Rewind the chat only";
    keep.onclick = () => pick("keep");
    const no = document.createElement("button");
    no.className = "outline"; no.textContent = "Cancel";
    no.onclick = () => cancelEdit();
    actions.append(keep, no);
    card.appendChild(actions);
    editing.el.classList.remove("edit-wait");
    editing.ta.readOnly = false;
    editing.el.after(card);
    card.scrollIntoView({ block: "nearest" });
  }
  function renderHistory(messages) {
    clearWelcome();
    log.innerHTML = "";
    forgetPrompts();
    let ask = null;  // the last message whose workers have no line yet
    for (const m of messages) {
      if (m.role === "user" && /^Summary of earlier work\b/i.test(String(m.content || ""))) {
        const det = document.createElement("details");
        det.className = "work";
        const sum = document.createElement("summary");
        sum.textContent = "Earlier conversation compacted";
        const body = document.createElement("div");
        body.className = "work-body";
        body.innerHTML = renderMarkdown(String(m.content).replace(/^Summary of earlier work[^:\n]*:\s*/i, ""), false);
        det.append(sum, body);
        log.appendChild(det);
      } else if (m.role === "assistant" && String(m.content || "").trim() === "Understood. Ready to continue.") {
        continue;
      } else if (m.role === "user") {
        homeJobs(ask);  // its run was stopped before a reply
        ask = addUserMsg(m.content, m.images, m.mid);
        addReaction(ask, m.reaction);
        const typed = String(m.content || "").replace(/^\(From the person, typed while you work:\) /, "");
        if (!(m.images && typed === "Inspect this image.")) remember(typed);  // the agent's text for a bare image
      } else if (m.role === "assistant") {
        // A saved report that answers an earlier ask (the person wrote in between) keeps its header.
        const prev = log.lastElementChild;
        const head = m.re && !(prev && prev.matches(".msg.user")) ? addReHead(String(m.re), null) : null;
        const el = addMsg("assistant", "");
        el.innerHTML = renderMarkdown(m.content, false);
        addBar(el, m.content);
        homeJobs(ask, el);
        ask = null;
        if (head) { const ask = findAsk(head, m.re_ask); head.onclick = () => jumpToAsk(ask); }
      }
    }
    homeJobs(ask);
    // Rough estimate (~4 chars/token) until the model reports real usage on the next turn
    ctxEstimate = Math.round(messages.reduce((n, m) => n + String(m.content || "").length, 0) / 4);
    setRing(ctxEstimate, true);
    scrollToLatestSoon();
  }
  function renderImgBar() {
    imgBar.innerHTML = "";
    imgBar.classList.toggle("has", pendingImages.length > 0);
    pendingImages.forEach((b64, idx) => {
      const chip = document.createElement("span");
      chip.className = "img-chip";
      const thumb = document.createElement("img");
      thumb.src = imgSrc(b64);
      thumb.alt = "pasted image";
      thumb.onclick = () => openLightbox(thumb.src);
      const rm = document.createElement("button");
      rm.textContent = "×";
      rm.dataset.tip = "Remove image";
      rm.onclick = () => { pendingImages.splice(idx, 1); renderImgBar(); syncSendState(); };
      chip.append(thumb, rm);
      imgBar.appendChild(chip);
    });
  }

  input.addEventListener("paste", (e) => {
    const items = (e.clipboardData && e.clipboardData.items) || [];
    for (const item of items) {
      if (item.type && item.type.startsWith("image/")) {
        e.preventDefault();
        const file = item.getAsFile();
        if (!file) continue;
        const reader = new FileReader();
        reader.onload = () => {
          const res = String(reader.result || "");
          const b64 = res.includes(",") ? res.split(",")[1] : res;
          if (b64) addPendingImage(b64);
        };
        reader.readAsDataURL(file);
      }
    }
  });

  function syncSendState() {
    sendBtn.classList.toggle("ready", input.value.trim().length > 0 || pendingImages.length > 0);
    fitInput();
  }
  input.addEventListener("input", syncSendState);
  // The input is one row (add, text, send) while the text fits on one line. Longer text, or an image, takes the full
  // width above the buttons and grows a line at a time, up to 8 lines or 40% of the panel, then scrolls inside.
  function fitInput() {
    const top = input.scrollTop, logTop = log.scrollTop;
    const atEnd = log.scrollHeight - logTop - log.clientHeight < 40;
    // Always measured at the one-row width, so the layout never flips back and forth on the same text.
    composerCard.classList.add("slim");
    input.classList.remove("capped");
    input.style.height = "";
    const line = parseFloat(getComputedStyle(input).lineHeight);
    let above = false;  // anything shown above the text (pasted images) needs the two-row layout
    for (let e = input.previousElementSibling; e; e = e.previousElementSibling) if (e.offsetHeight) above = true;
    const oneRow = !above && (!input.value || input.scrollHeight < input.clientHeight + line / 2);
    if (!oneRow) {
      composerCard.classList.remove("slim");
      input.style.height = "0px";
      const cs = getComputedStyle(input), pad = parseFloat(cs.paddingTop) + parseFloat(cs.paddingBottom);
      // On the new chat screen the box starts in the middle and grows down, so what is under it is its room.
      const card = composerCard.getBoundingClientRect(), room = log.querySelector(".welcome")
        ? window.innerHeight - input.getBoundingClientRect().top - (card.bottom - input.getBoundingClientRect().bottom) - (composerCard.parentElement.getBoundingClientRect().bottom - card.bottom) : Infinity;
      const cap = Math.floor(Math.max(line + pad, Math.min(8 * line + pad, window.innerHeight * 0.4, room)));
      const full = input.scrollHeight;
      input.classList.toggle("capped", full > cap + 1);
      input.style.height = Math.min(full, cap) + "px";
      input.scrollTop = top;
    }
    // Measuring resizes the chat for a moment, which can move it. A chat at its end stays there: a taller input never
    // covers the last reply.
    log.scrollTop = atEnd ? log.scrollHeight : logTop;
  }
  // Panel or split resized, or shown again. A frame later, because fitting resizes the card being observed.
  let fitW = 0, fitH = 0;
  const refit = () => requestAnimationFrame(() => {
    if (composerCard.clientWidth === fitW && window.innerHeight === fitH) return;
    fitW = composerCard.clientWidth; fitH = window.innerHeight;
    fitInput(); fitModel();
  });
  new ResizeObserver(refit).observe(composerCard);
  window.addEventListener("resize", refit);

  function sendTask(ctx, expanded) {
    ctx = typeof ctx === "string" ? ctx : "";
    const text = input.value.trim();
    if (!text && pendingImages.length === 0) return;
    if (!expanded) remember(text);  // as typed: a slash command, not the prompt it stands for
    if (text && pendingImages.length === 0) {
      const cmd = text.toLowerCase();
      if (cmd === "/plan" || cmd === "/act") {
        input.value = ""; syncSendState();
        isPlan = cmd === "/plan"; updatePlanBtn();
        vscode.postMessage({ type: "set_plan", plan: isPlan });
        return;
      }
      if (cmd === "/init") {
        input.value = "Inspect this repository (structure, stack, build/test commands, key conventions) and write a concise .mentat/rules.md file (under 40 lines) so future sessions start grounded.";
        sendTask("", true);
        return;
      }
      const slash = /^\/([a-z0-9][a-z0-9-]*)(?:\s+([^]*))?$/i.exec(text);
      const sc = slash && findStarter(slash[1].toLowerCase());
      if (sc && sc.prompt !== "/init") { runStarter(sc, (slash[2] || "").trim(), true); return; }
      if (cmd === "/undo" || cmd === "/rollback" || cmd === "/clear" || cmd === "/stats" || cmd === "/update") {
        input.value = ""; syncSendState();
        vscode.postMessage({ type: cmd.slice(1) });  // first: the new screen's list must hold the chat being left
        if (cmd === "/clear") emptyChat(true);
        return;
      }
    }
    const out = takeQuote(text);
    firstMsg = "";
    const imgs = pendingImages.slice();
    pendingImages = [];
    renderImgBar();
    input.value = "";
    syncSendState();
    if (busy && !hasOrchestrator) {
      const t = { id: ++qSeq, text: out, images: imgs, mode: "steer", sent: false };
      queuedTasks.push(t);
      if (!stopping) postSteer(t);
      renderQueue();
      return;
    }
    submitTask(out, imgs, ctx);
  }
  function submitTask(text, imgs, ctx) {
    const mid = newMid();
    const msg = ctx ? { type: "task", text, images: imgs, ctx, mid } : { type: "task", text, images: imgs, mid };
    if (busy && hasOrchestrator) {
      chat.auto = true;
      addUserMsg(text, imgs, mid);
      vscode.postMessage(msg);
      return;
    }
    resetAssistant();
    chat.auto = true;
    leaveWelcome();
    addUserMsg(text, imgs, mid);
    setBusy(true);
    ensureWork();
    vscode.postMessage(msg);
  }

  sendBtn.onclick = sendTask;
  const ctxMenu = document.getElementById("ctxMenu");
  const modelMenu = document.getElementById("modelMenu");
  const modelList = document.getElementById("modelList");
  const composerCardEl = document.getElementById("composerCard");
  // Ghost or not is picked with the ghost in the top right corner on the new-chat screen; lit, it is the sign of a ghost chat.
  function setIncognito(on) {
    incognito = on;
    ghostSwitch.classList.toggle("on", on);
    fsEl("fsGhost").classList.toggle("on", on);
    ghostSwitch.setAttribute("aria-checked", String(on));
    composerCardEl.classList.toggle("ghost", on);
    syncHint();
    paintWelcomeGhost();
  }
  const addCtxBtn = document.getElementById("addCtxBtn");
  addCtxBtn.onclick = (e) => { e.stopPropagation(); modelMenu.classList.remove("open"); if (ctxMenu.classList.toggle("open")) fitPop(ctxMenu); };
  document.addEventListener("click", () => { ctxMenu.classList.remove("open"); modelMenu.classList.remove("open"); });
  document.getElementById("serverBtn").onclick = (e) => {
    e.stopPropagation();
    ctxMenu.classList.remove("open");
    const willOpen = !modelMenu.classList.contains("open");
    modelMenu.classList.toggle("open", willOpen);
    if (willOpen) fitPop(modelMenu);
    if (willOpen) {
      modelList.innerHTML = '<div style="padding:4px 8px;opacity:0.6;font-size:11px;">Loading models...</div>';
      vscode.postMessage({ type: "list_models" });
    }
  };
  document.getElementById("menuUnloadBtn").onclick = () => { modelMenu.classList.remove("open"); vscode.postMessage({ type: "unload_gpu" }); };
  document.getElementById("addFileBtn").onclick = () => { ctxMenu.classList.remove("open"); vscode.postMessage({ type: "attach_context", selectionOnly: false }); };
  document.getElementById("addSelBtn").onclick = () => { ctxMenu.classList.remove("open"); vscode.postMessage({ type: "attach_context", selectionOnly: true }); };
  document.getElementById("pickFileBtn").onclick = () => { ctxMenu.classList.remove("open"); vscode.postMessage({ type: "pick_file" }); };
  document.getElementById("addDiffBtn").onclick = () => { ctxMenu.classList.remove("open"); vscode.postMessage({ type: "attach_diff" }); };
  document.getElementById("pickImgBtn").onclick = () => { ctxMenu.classList.remove("open"); vscode.postMessage({ type: "pick_image" }); };
  const startersMenu = document.getElementById("startersMenu");
  startersMenu.onclick = (e) => {
    const st = e.target.closest("[data-starter]"), c = st && findStarter(st.dataset.starter);
    if (!c) return;
    const typed = input.value;
    runStarter(c, typed.trim());  // like "/id text": what was already typed goes along
    if (c.prompt === "/init" && typed) { input.value = typed; syncSendState(); }  // it takes no text, so the draft stays
  };
  startersMenu.oncontextmenu = (e) => {
    const st = e.target.closest("[data-starter]");
    if (!st) return;
    e.preventDefault();
    vscode.postMessage({ type: "hide_starter", id: st.dataset.starter });
  };
  input.addEventListener("keydown", (e) => {
    if (e.key === "Tab" && e.shiftKey) {
      e.preventDefault();
      const order = ["ask", "edit", "auto"];
      const next = order[(order.indexOf(curMode) + 1) % order.length];
      setMode(next);
      return;
    }
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendTask(); }
    if (e.key === "Escape" && splitJob && fsBody.contains("side-open")) { closeSplit(); return; }
    if (e.key === "Escape" && busy) { stopBtn.click(); }
    if (e.key === "ArrowUp" || e.key === "ArrowDown") recallPrompt(e);
  });
  function recallPrompt(e) {
    if (e.shiftKey || e.ctrlKey || e.altKey || e.metaKey || e.isComposing) return;
    const from = input.selectionStart, to = input.selectionEnd, len = input.value.length;
    const atEnd = from === len && to === len;
    if (e.key === "ArrowUp") {
      if (!promptHistory.length || !((recalled() && atEnd) || to === 0)) return;
      if (!recalled()) {
        // A recalled prompt the person emptied keeps the earlier draft; anything they typed becomes the draft.
        if (input.value || histIdx === promptHistory.length) draft = input.value;
        histIdx = promptHistory.length;
      }
      e.preventDefault();
      if (histIdx === 0) return;
      histIdx--;
    } else {
      if (!atEnd || !recalled()) return;
      e.preventDefault();
      histIdx++;
    }
    input.value = histIdx < promptHistory.length ? promptHistory[histIdx] : draft;
    input.setSelectionRange(input.value.length, input.value.length);
    input.scrollTop = input.scrollHeight;
    syncSendState();
  }
  let pickedMode = "";  // a mode clicked before the agent's "ready" event: that event must not undo it
  function setMode(m) {
    if (m === "shai-hulud") { toggleModePop("worm"); return; }  // pick folders first; the agent's "mode" event switches us
    curMode = m;
    pickedMode = m;
    isPlan = (m === "ask");
    updatePlanBtn();
    vscode.postMessage({ type: "set_mode", mode: m });
  }
  askModeBtn.onclick = () => setMode("ask");
  editModeBtn.onclick = () => setMode("edit");
  autoModeBtn.onclick = (e) => { if (curMode === "auto") { e.stopPropagation(); toggleModePop("auto"); } else setMode("auto"); };
  wormModeBtn.onclick = (e) => { e.stopPropagation(); toggleModePop("worm"); };
  // ---- popover above a mode button (Shai-Hulud folders, Auto presets): the host sends the items ----
  const modePop = document.getElementById("modePop");
  let modePopKind = "";
  function closeModePop() { modePop.classList.remove("open", "worm", "auto"); modePopKind = ""; }
  function toggleModePop(kind) {
    if (modePopKind === kind) { closeModePop(); return; }
    modePopKind = kind;
    vscode.postMessage({ type: kind === "worm" ? "worm_menu" : "auto_menu" });
  }
  // A menu or popover never leaves the panel: it gets at most the room on its side of the box (panel.css --room). They open
  // upward, but the + menu goes down on the new chat screen when it fits better there.
  function fitPop(p) {
    p.classList.remove("down");
    let room = p.getBoundingClientRect().bottom - 8;
    if (p === ctxMenu && log.querySelector(".welcome")) {
      p.classList.add("down");
      const below = window.innerHeight - 8 - p.getBoundingClientRect().top;
      if (below >= p.scrollHeight || below >= room) room = below; else p.classList.remove("down");
    }
    p.style.setProperty("--room", Math.max(90, room) + "px");
  }
  function placeModePop(btn) {
    const wrap = modePop.offsetParent || modePop.parentElement;
    const wr = wrap.getBoundingClientRect(), br = btn.getBoundingClientRect();
    const w = modePop.offsetWidth;
    const left = Math.max(8, Math.min(br.left - wr.left + br.width / 2 - 24, wr.width - w - 8));
    modePop.style.left = left + "px";
    // Never taller than the room above the composer: the list scrolls instead of the popover leaving the panel.
    modePop.style.maxHeight = Math.max(90, wr.top - 12) + "px";
    modePop.style.setProperty("--mp-arrow", Math.max(10, br.left - wr.left + br.width / 2 - left - 4) + "px");
  }
  function el(tag, cls, text) { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function shortPath(p) {  // ~/ for home, and keep the end of a long path (the part that names the folder)
    const home = (window.__mentatHome || "");
    let t = home && (p === home || p.startsWith(home + "/")) ? "~" + p.slice(home.length) : p;
    return t.length > 38 ? "…" + t.slice(-37) : t;
  }
  // Popover icons (16px line icons, codicon-style). Rows show an icon and the short name; details live in tooltips.
  const MP_ICO = {
    folder: '<path d="M1.5 4.5v8a1 1 0 0 0 1 1h11a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1H7.5L6 3.5H2.5a1 1 0 0 0-1 1z"/>',
    git: '<circle cx="4.5" cy="3.5" r="1.5"/><circle cx="4.5" cy="12.5" r="1.5"/><circle cx="11.5" cy="4.5" r="1.5"/><path d="M4.5 5v6M11.5 6c0 3-7 2.5-7 5"/>',
    download: '<path d="M8 2v8M4.5 6.5 8 10l3.5-3.5M2.5 13.5h11"/>',
    temp: '<circle cx="8" cy="8" r="6"/><path d="M8 5v3l2 1.5"/>',
    cache: '<path d="M2 3h12v3H2zM3 6v7h10V6M6.5 9h3"/>',
    add: '<path d="M1.5 4.5v8a1 1 0 0 0 1 1h6M14.5 8V6a1 1 0 0 0-1-1H7.5L6 3.5H2.5a1 1 0 0 0-1 1M12.5 10v4.5M10.25 12.25h4.5"/>',
    check: '<path d="M3.5 8.5 6.5 11.5 12.5 4.5"/>',
    info: '<circle cx="8" cy="8" r="6.2"/><path d="M8 7.3v4M8 4.9v.1"/>',
    shield: '<path d="M8 1.5 13 3.5v4c0 3.2-2.2 5.5-5 7-2.8-1.5-5-3.8-5-7v-4z"/>',
    flame: '<path d="M8 14.5c-2.5 0-4.5-1.8-4.5-4.3 0-2.8 2.5-4 2.5-7.7 2 1.2 3 3 3 4.5.6-.5 1-1.4 1-2.2 1.6 1.4 2.5 3.2 2.5 5.4 0 2.5-2 4.3-4.5 4.3z"/>',
    person: '<circle cx="8" cy="5.5" r="2.5"/><path d="M3 14c0-2.8 2.2-4.5 5-4.5s5 1.7 5 4.5"/>',
    edit: '<path d="M10.5 2.5l3 3L6 13H3v-3z"/>',
    sliders: '<path d="M2 4.5h7M12 4.5h2M2 11.5h2M7 11.5h7"/><circle cx="10.5" cy="4.5" r="1.5"/><circle cx="5.5" cy="11.5" r="1.5"/>',
    worm: '<path d="M.8 15h1.4M6.2 15h9" stroke-width="1.3"/><path d="M3.5 15C3.5 8 6 4 10 3.2" stroke-width="3"/><path d="M10 3.2 14.6 1.4M10 3.2l3.8 3" stroke-width="2.2"/>',
  };
  function mpIco(name, cls) {
    const s = el("span", cls || "mp-ico");
    s.innerHTML = '<svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">' + (MP_ICO[name] || MP_ICO.folder) + "</svg>";
    return s;
  }
  function mpIconBtn(cls, icon, label, onclick) {
    const b = el("button", cls); b.append(mpIco(icon, "mp-bico")); b.dataset.tip = label; b.setAttribute("aria-label", label); b.onclick = onclick;
    return b;
  }
  function mpHead(icon, text, tip) {
    const h = el("div", "mp-title"); h.append(mpIco(icon), el("span", "mp-title-t", text));
    if (tip) { const i = mpIco("info", "mp-ico mp-info"); i.dataset.tip = tip; i.setAttribute("aria-label", tip); i.setAttribute("role", "img"); h.append(i); }
    return h;
  }
  function setRowOn(row, on) { row.setAttribute("aria-checked", on ? "true" : "false"); }
  function wormRow(it) {
    const row = el("div", "mp-row");
    row.setAttribute("role", "checkbox"); row.tabIndex = 0; row.dataset.path = it.path;
    setRowOn(row, !!it.on);
    row.dataset.tip = it.path + (it.why ? "\n" + it.why : "");
    const toggle = () => { setRowOn(row, row.getAttribute("aria-checked") !== "true"); syncWormGo(); };
    row.onclick = toggle;
    row.onkeydown = (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); toggle(); } };
    row.append(mpIco("check", "mp-check"), mpIco(it.kind || "folder"), el("span", "mp-path", shortPath(it.path)));
    return row;
  }
  function wormChecked() { return [...modePop.querySelectorAll('.mp-list .mp-row[aria-checked="true"]')].map((r) => r.dataset.path); }
  function syncWormGo() {
    const go = modePop.querySelector(".mp-go");
    if (go) go.disabled = !wormChecked().length;
  }
  function openWormPop(items) {
    if (modePopKind !== "worm") return;
    modePop.className = "mode-pop worm open";
    modePop.replaceChildren(mpHead("worm", "Acts without asking in", "Elsewhere, everything still asks"));
    const list = el("div", "mp-list"); list.setAttribute("role", "group"); items.forEach((it) => list.append(wormRow(it)));
    const warn = el("div", "mp-warn"); warn.id = "mpWarn";
    const foot = el("div", "mp-foot");
    const addB = mpIconBtn("mp-add", "add", "Add folder", () => vscode.postMessage({ type: "worm_add_folder" }));
    const go = el("button", "mp-go"); go.append(mpIco("worm", "mp-bico"), el("span", null, "Release"));
    go.dataset.tip = "Release the worm"; go.setAttribute("aria-label", "Release the worm");
    go.onclick = () => {
      const folders = wormChecked();
      if (!folders.length) return;
      closeModePop();
      vscode.postMessage({ type: "set_mode", mode: "shai-hulud", folders });
    };
    foot.append(addB, go);
    modePop.append(list, warn, foot);
    syncWormGo();
    placeModePop(wormModeBtn);
  }
  function openAutoPop(items, current) {
    if (modePopKind !== "auto") return;
    // One compact strip of icons, as wide as its buttons: Default (shield), Aggressive (flame), then your own presets
    // (person icon + their short name, the only way to tell them apart), then the edit pencil. Names live in tooltips.
    modePop.className = "mode-pop auto strip open";
    const list = el("div", "mp-strip");
    items.forEach((it) => {
      const cur = it.id === current;
      const own = it.id !== "default" && !it.hot;
      const b = el("button", "mp-row mp-chip" + (cur ? " cur" : "") + (it.hot ? " hot" : "") + (own ? " own" : ""));
      b.dataset.tip = it.detail || it.label;
      b.setAttribute("aria-label", it.label);
      if (cur) b.setAttribute("aria-current", "true");
      b.append(mpIco(it.id === "default" ? "shield" : it.hot ? "flame" : "person"));
      if (own) b.append(el("span", "mp-name", it.label));
      b.onclick = () => { closeModePop(); vscode.postMessage({ type: "set_auto_preset", id: it.id }); };
      list.append(b);
    });
    list.append(el("span", "mp-sep"),
      mpIconBtn("mp-add", "edit", "Add or edit presets", () => { closeModePop(); vscode.postMessage({ type: "set_auto_preset", id: "__edit" }); }));
    modePop.append(list);
    placeModePop(autoModeBtn);
  }
  modePop.addEventListener("click", (e) => e.stopPropagation());
  document.addEventListener("click", () => { if (modePopKind) closeModePop(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && modePopKind) { closeModePop(); input.focus(); } });
  stopBtn.onclick = () => {
    if (!busy) return;
    // Take steer messages back first so the agent doesn't run them after the stop; they stay queued, paused.
    queuedTasks.forEach((t) => unsteer(t));
    stopping = true;
    queuePaused = queuedTasks.length > 0;
    renderQueue();
    renderLive();
    vscode.postMessage({ type: "stop" });
  };

  let shownMode = null;  // last mode told to the host (the Settings tab takes its accent from it)
  function updatePlanBtn() {
    askModeBtn.className = curMode === "ask" ? "active plan" : "";
    editModeBtn.className = curMode === "edit" ? "active edit" : "";
    autoModeBtn.className = curMode === "auto" ? "active auto" : "";
    wormModeBtn.className = curMode === "shai-hulud" ? "worm active" : "worm";
    // Every composer card (the chat's and the worker view's) shows the mode, like the one composer it is.
    for (const c of document.querySelectorAll(".composer-card")) {
      c.classList.toggle("worm-mode", curMode === "shai-hulud");
      c.classList.toggle("plan-mode", curMode === "ask");
      c.classList.toggle("edit-mode", curMode === "edit");
      c.classList.toggle("auto-mode", curMode === "auto");
    }
    // The mode's accent (--mode-accent in panel.css) for its button, the composer and the active rail dot.
    const mk = { ask: "m-ask", edit: "m-edit", auto: "m-auto", "shai-hulud": "m-worm" }[curMode] || "m-edit";
    document.body.classList.remove("m-ask", "m-edit", "m-auto", "m-worm");
    document.body.classList.add(mk);
    if (curMode !== shownMode) { shownMode = curMode; vscode.postMessage({ type: "mode_shown", mode: curMode }); }
    renderAutoBtn();
  }

  // ---- Overview (inbox icon in the mode strip), the one place for status (issue 293): this chat's work grouped like
  // Claude's Overview (Waiting on you, Working, Queued, Done), then SSH hosts, the context and the GPU queue (odin). It
  // opens beside the chat when there is room, else over it, so opening it moves nothing.
  const ovBtn = document.getElementById("ovBtn"), ovBtnN = document.getElementById("ovBtnN");
  const ovEl = document.getElementById("overview"), ovBody = document.getElementById("ovBody");
  const OV_SVG = (d, w) => '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="' + (w || 1.5) + '" stroke-linecap="round" stroke-linejoin="round">' + d + "</svg>";
  const OV_ICON = {
    chev: '<path d="m4 6 4 4 4-4"/>',
    wait: '<circle cx="8" cy="8" r="5.6"/><path d="M8 2.4a5.6 5.6 0 0 1 0 11.2z" fill="currentColor"/>',
    work: '<path d="M8 2.4a5.6 5.6 0 1 1-5.6 5.6"/>',
    queue: '<circle cx="8" cy="8" r="5.6"/><path d="M8 5v3.2l2 1.3"/>',
    done: '<circle cx="8" cy="8" r="5.6"/><path d="m5.6 8.2 1.7 1.7 3.2-3.4"/>',
    stop: '<rect x="4.5" y="4.5" width="7" height="7" rx="1.2" fill="currentColor"/>',
    hold: GPU_ICON.run, idle: GPU_ICON.idle, lock: GPU_ICON.lock, ram: GPU_ICON.ram,
    cx: '<path d="M8 2.2 2.2 5.2 8 8.2l5.8-3z"/><path d="m2.2 8 5.8 3 5.8-3"/><path d="m2.2 10.8 5.8 3 5.8-3"/>',
    inbox: '<path d="M2.5 9.5 4.2 3.5h7.6l1.7 6"/><path d="M2.5 9.5h3.2l.9 1.6h2.8l.9-1.6h3.2v3.5h-11z"/>',
  };
  const ovShut = new Set();
  let ovCards = [], ovFrom = false;  // ovFrom: the open worker was opened from here, so Back returns here
  // Cards that wait on the person carry what they are about (ovTag at creation); answered ones lose their buttons.
  function ovTag(card, kind, title) {
    const j = Array.from(jobs.values()).reverse().find((x) => x.status === "working" || x.status === "needs");
    card.dataset.ovKind = kind; card.dataset.ovTitle = String(title || "").replace(/\s+/g, " ").trim().slice(0, 200);
    card.dataset.ovAt = String(Date.now()); card.dataset.ovJob = j ? j.title : "";
  }
  const ovPending = () => Array.from(log.querySelectorAll(".card[data-ov-kind]")).filter((c) => c.querySelector(".card-actions button, .card-actions input"));
  const ovAgo = (t) => (t ? gpuDur((Date.now() - t) / 1000) : "");
  function ovModel() {
    ovCards = ovPending();
    const wait = ovCards.map((c, i) => ({ k: "wait", ico: "wait", t: c.dataset.ovTitle, s: c.dataset.ovKind + (c.dataset.ovJob ? " · " + c.dataset.ovJob : ""), tm: ovAgo(Number(c.dataset.ovAt)), act: "card:" + i }));
    const all = Array.from(jobs.values());
    const work = all.filter((j) => j.status === "working" || j.status === "needs").map((j) => {
      const st = j.steps.length ? " · " + Math.min(j.done, j.steps.length) + "/" + j.steps.length : "";
      return { k: j.status === "needs" ? "wait" : "work", ico: j.status === "needs" ? "wait" : "work", t: j.title, s: (j.status === "needs" ? "Needs you" : j.now || "Starting") + st, tm: ovAgo(j.start), act: "job:" + j.id };
    });
    if (busy && !curJob) work.push({ k: "work", ico: "work", t: shortTitle(lastUserText()) || "Reply", s: curAction || "Thinking", tm: ovAgo(workStart), act: "" });
    const queue = queuedTasks.map((t) => ({ k: "queue", ico: "queue", t: t.text || "Image", s: t.mode === "steer" ? "Steers this run" : queuePaused ? "Paused" : "After this run", tm: "", act: "queue" }));
    const HOW = { done: "Done", stopped: "Stopped", failed: "Failed", unfinished: "Not finished" };
    const done = all.filter((j) => HOW[j.status]).sort((a, b) => b.end - a.end).slice(0, 20).map((j) => ({ k: j.status === "done" ? "done" : "stop", ico: j.status === "done" ? "done" : "stop",
      t: j.title, s: HOW[j.status] + (j.tools ? " · " + j.tools + (j.tools === 1 ? " step" : " steps") : ""), tm: ovAgo(j.end), act: "job:" + j.id }));
    let gpu = null;
    if (gpuOn && gpuSnap) {
      const row = (j, run) => ({ k: run ? "hold" : "gw", ico: run ? "hold" : j.on === "lock" ? "lock" : j.on === "ram" ? "ram" : "idle", t: j.name, s: "", tm: gpuDur(j.seconds), act: "",
        tip: (j.where ? j.where + ", " : "") + (run ? "holds the GPU" : j.on === "lock" ? "waits for lock" : j.on === "ram" ? "waits for RAM" : "waits for idle GPU") });
      gpu = gpuSnap.running.map((j) => row(j, true)).concat(gpuSnap.waiting.map((j) => row(j, false)));
    }
    return { wait, work, queue, done, gpu };
  }
  // Each part is redrawn only when it changed, so a ticking time never takes a host's button away under a click.
  function ovPut(id, html) { const p = document.getElementById(id); if (p._html !== html) { p._html = html; p.innerHTML = html; } }
  function ovRender() {
    const m = ovModel();
    const row = (r) => '<li class="ov-row k-' + r.k + (r.act ? "" : " inert") + '"' + (r.act ? ' tabindex="0" data-act="' + r.act + '"' : "") + (r.tip ? ' data-tip="' + escHtml(r.tip) + '"' : "") + ">"
      + '<span class="ov-ico">' + OV_SVG(OV_ICON[r.ico]) + '</span><span class="ov-txt"><div class="ov-t">' + escHtml(r.t) + "</div>"
      + (r.s ? '<div class="ov-s">' + escHtml(r.s) + "</div>" : "") + '</span><span class="ov-tm">' + escHtml(r.tm) + "</span></li>";
    const sec = (id, name, rows, cls, extra, body) => !rows || !rows.length && id !== "ovGpu" ? "" : '<section class="ov-sec' + (cls ? " " + cls : "") + (ovShut.has(id) ? " shut" : "") + '" id="' + id + '">'
      + '<button class="ov-sh" data-sec="' + id + '" aria-expanded="' + !ovShut.has(id) + '">' + OV_SVG(OV_ICON.chev, 1.6) + "<span>" + name + '</span><span class="ov-n">· ' + rows.length + "</span>" + (extra || "") + "</button>"
      + (body ? '<div class="ov-rows">' + body + "</div></section>" : '<ul class="ov-rows">' + (rows.length ? rows.map(row).join("") : '<li class="ov-row inert k-gw"><span class="ov-ico">' + OV_SVG(OV_ICON.idle) + '</span><span class="ov-txt"><div class="ov-t">GPU free</div></span><span class="ov-tm"></span></li>') + "</ul></section>");
    let vram = "";
    const g = gpuSnap && gpuSnap.gpu;
    if (m.gpu && g && g.total_mb) vram = '<span class="ov-vram" data-tip="VRAM ' + (g.used_mb / 1024).toFixed(1) + " / " + Math.round(g.total_mb / 1024) + ' GB"><i style="width:' + Math.min(100, g.used_mb / g.total_mb * 100).toFixed(0) + '%"></i></span>';
    let html = sec("ovWait", "Waiting on you", m.wait) + sec("ovWork", "Working", m.work) + sec("ovQueue", "Queued", m.queue) + sec("ovDone", "Done", m.done);
    if (!html && !sshActive.length) html = '<div class="ov-empty">' + OV_SVG(OV_ICON.inbox, 1.3) + "<span>Nothing running</span></div>";
    ovPut("ovTop", html);
    ovPut("ovMid", hostsList.length ? sec("ovHosts", "SSH hosts", hostsList, "", "", hostsHtml()) : hostsErr ? hostsHtml() : "");
    const n = (k, word) => { const x = cxData && cxData[k] ? cxData[k].length : 0; return x + " " + word + (word === "note" && x !== 1 ? "s" : ""); };
    ovPut("ovEnd", '<ul class="ov-rows ov-cx">' + row({ k: "cx", ico: "cx", t: "Context", s: n("pins", "pinned") + " \u00b7 " + n("notes", "note"), tm: "", act: "cx:" }) + "</ul>"
      + sec("ovGpu", "GPU", m.gpu, "ov-gpu", vram));
  }
  // Beside the chat, Esc closes the column only when the keyboard is in it; over the chat (narrow), always.
  const escFor = (id, e) => window.innerWidth < 600 || document.getElementById(id).contains(e.target) || e.target === document.body || e.target === document;
  function ovChanged() { ovBadge(); if (ovIsOpen()) ovRender(); }
  function ovBadge() {
    const n = ovPending().length || Array.from(jobs.values()).filter((j) => j.status === "needs").length;  // a card and the job it stops are one wait
    ovBtn.classList.toggle("needs", n > 0);
    ovBtnN.textContent = fsEl("fsOvN").textContent = badgeCount(n);
    const run = gpuOn && gpuSnap && gpuSnap.running[0], gw = gpuOn && gpuSnap ? gpuSnap.waiting.length : 0;
    const on = [...new Set(sshActive.map((a) => a.host))];
    ovBtn.classList.toggle("running", !!curJob || on.length > 0);
    ovBtn.dataset.tip = n ? n + " waiting on you" : on.length ? "Running on " + (on.length === 1 ? on[0] : on.length + " hosts") : run ? "GPU: " + run.name + (gw ? ", " + gw + " waiting" : "") : "Overview";
  }
  function ovOpen() {
    hidePop(); usagePop.classList.remove("open"); cxClose();
    ovRender();
    rightHidden = false; document.body.classList.add("ov-open"); ovBtn.classList.add("open"); sideSync();
    vscode.postMessage({ type: "hosts" }); cxSend({ op: "get" });
    if (gpuOn) vscode.postMessage({ type: "gpu_queue" });
    const back = document.getElementById("ovBack"); if (back) back.focus();
  }
  function ovClose() { document.body.classList.remove("ov-open"); ovBtn.classList.remove("open"); sideSync(); }
  // The column beside the chat holds one thing at a time: a worker, the Overview or the context (panel.css .side-open).
  function sideSync() {
    const b = document.body.classList;
    fsSync();
    b.toggle("side-open", (b.contains("wv-open") || b.contains("ov-open") || b.contains("cx-open")) && !(rightHidden && fsMq.matches));
    chat.syncSoon();
  }
  // ---- mentat in full screen (issue 762; layout in panel.css). The left side's state is the person's, for every
  // window (the extension keeps it); the right side comes back when they open something in it.
  const fsMq = matchMedia("(min-width: 1200px)");
  const fsBody = document.body.classList;
  const fsEl = (id) => document.getElementById(id);
  let rightHidden = false, chatNow = null;
  let fsLeaving = false;
  const fsRightHas = () => ["wv-open", "ov-open", "cx-open"].some((c) => fsBody.contains(c));
  function fsSync() {
    const has = fsRightHas();
    if (!has && !fsLeaving && (rightHidden || fsBody.contains("fs-full"))) {  // not at once: a worker opened from the Overview closes one and opens the other
      fsLeaving = true;
      queueMicrotask(() => {
        fsLeaving = false;
        if (fsRightHas()) return;
        fsBody.remove("fs-full"); rightHidden = false;
        fsSync();
      });
    }
    const mac = /Mac/.test(navigator.platform);
    const btn = (id, tip, keys, on) => {
      const b = fsEl(id);
      b.dataset.tip = tip + (keys ? " (" + keys + ")" : "");
      b.setAttribute("aria-label", tip);
      b.setAttribute("aria-disabled", String(!on));
    };
    btn("fsLeft", (fsBody.contains("fs-noleft") ? "Show" : "Hide") + " left side", mac ? "\u2303\u2318B" : "Alt+B", true);
    btn("fsRight", (rightHidden || !has ? "Show" : "Hide") + " right side", mac ? "\u21e7\u2303\u2318B" : "Alt+Shift+B", has);
    btn("fsWide", fsBody.contains("fs-full") ? "Back to half" : "Full width", mac ? "\u2303\u2318M" : "Alt+M", has && !rightHidden);
    btn("fsFiles", "Your files", "", true);
    fsEl("fsOv").classList.toggle("on", fsBody.contains("ov-open"));
  }
  function fsToggle(what) {
    if (!fsMq.matches) return;
    const has = fsRightHas(), on = document.activeElement;
    if (what === "left") vscode.postMessage({ type: "left_side", hidden: fsBody.toggle("fs-noleft") });
    else if (what === "right" && has) rightHidden = !rightHidden;
    else if (what === "wide" && has && !rightHidden) fsBody.toggle("fs-full");
    sideSync();
    // The keyboard never stays in a part that is covered or put away.
    if (what === "left" || !has) return;
    if (rightHidden) { if (!on || on.closest(".ov, .worker-view")) input.focus(); }
    else if (fsBody.contains("fs-full")) {
      const right = fsEl(fsBody.contains("cx-open") ? "cxPage" : fsBody.contains("ov-open") ? "overview" : "workerView");
      if (right === workerViewEl) workerView.focus();
      if (!right.contains(document.activeElement)) right.querySelector("button").focus();
    }
  }
  // Past chats by day. The open chat keeps its place until a message is sent in it.
  function fsChats() {
    const first = log.querySelector(".msg.user");
    const now = incognito || !first ? null : chatNow || { ts: Date.now() / 1000, title: (first.dataset.turn || first.textContent).replace(/\s+/g, " ").trim().slice(0, 80) };
    const rows = (now ? [{ ...now, on: true }] : []).concat(pastChats).sort((a, b) => b.ts - a.ts);
    const day = new Date(); day.setHours(0, 0, 0, 0);
    const today = day.getTime() / 1000; day.setDate(day.getDate() - 1);
    const group = (t) => (t >= today ? "Today" : t >= day.getTime() / 1000 ? "Yesterday" : "Earlier");
    let last = "";
    fsEl("fsList").innerHTML = rows.map((x) => {
      const g = group(x.ts), head = g === last ? "" : '<div class="fs-h">' + g + "</div>";
      last = g;
      const t = escHtml(x.title || "Untitled chat");
      return head + '<div class="fs-row fs-chat' + (x.on ? ' on" aria-current="true"' : '" data-sid="' + escHtml(x.id) + '"') + ' role="button" tabindex="0"><span>' + t + "</span>"
        + (x.on ? "" : '<button class="r-del" data-tip="Delete chat" aria-label="Delete chat"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg></button>') + "</div>";
    }).join("");
  }
  // A message moves the chat to the top of the list at once; when the answer is in, the agent's own list replaces it.
  function fsTurn(on) {
    if (on && chatNow) chatNow.ts = Date.now() / 1000;
    if (on) fsChats(); else if (fsMq.matches) fsAsk();
  }
  const fsAsk = () => vscode.postMessage({ type: "list_sessions" });
  fsEl("fsList").addEventListener("click", (e) => {
    const r = e.target.closest(".fs-chat[data-sid]");
    if (!r || busy) return;  // the agent would only do it when the run ends
    if (e.target.closest(".r-del")) vscode.postMessage({ type: "delete_sessions", ids: [r.dataset.sid] });
    else { vscode.postMessage({ type: "load_session", id: r.dataset.sid }); input.focus(); }
  });
  fsEl("fsList").addEventListener("keydown", (e) => {
    if (!e.target.matches(".fs-chat")) return;
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.target.click(); }
    else if (e.key === "Delete" && e.target.dataset.sid) { e.preventDefault(); e.target.querySelector(".r-del").click(); }
  });
  fsEl("fsNew").onclick = () => { vscode.postMessage({ type: "clear" }); emptyChat(true); input.focus(); };
  fsEl("fsFind").onclick = () => vscode.postMessage({ type: "show_history" });
  fsEl("fsGhost").onclick = () => { if (busy) return; vscode.postMessage({ type: "set_incognito", on: true }); input.focus(); };
  fsEl("fsOv").onclick = () => { if (ovIsOpen() && rightHidden) fsToggle("right"); else ovBtn.click(); };
  fsEl("fsSet").onclick = () => vscode.postMessage({ type: "open_settings" });
  fsEl("fsLeft").onclick = () => fsToggle("left");
  fsEl("fsRight").onclick = () => fsToggle("right");
  fsEl("fsWide").onclick = () => fsToggle("wide");
  fsEl("fsFiles").onclick = () => vscode.postMessage({ type: "show_files" });
  // For the shortcuts' "when" in package.json: VS Code's own focusedView stays empty while a webview has the keyboard.
  for (const t of ["focus", "blur"]) window.addEventListener(t, () => vscode.postMessage({ type: "panel_focus", on: t === "focus" }));
  if (document.hasFocus()) vscode.postMessage({ type: "panel_focus", on: true });
  fsMq.addEventListener("change", () => {
    if (!fsMq.matches && rightHidden) { closeSplit(true); ovClose(); cxClose(); }  // narrow has one column: the chat, not what was put away
    sideSync(); if (fsMq.matches) fsAsk();
  });
  fsSync();
  const ovIsOpen = () => document.body.classList.contains("ov-open");
  ovBtn.onclick = (e) => { e.stopPropagation(); if (ovIsOpen()) ovClose(); else ovOpen(); };
  ovBtn.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); ovBtn.onclick(e); } };
  document.getElementById("ovBack").onclick = () => { ovClose(); input.focus(); };
  ovBody.addEventListener("click", (e) => {
    const h = e.target.closest(".ov-sh");
    if (h) { const id = h.dataset.sec; if (ovShut.has(id)) ovShut.delete(id); else ovShut.add(id); ovRender(); return; }
    const li = e.target.closest("li[data-alias]");
    if (li) { hostClick(li, e); return; }
    const r = e.target.closest(".ov-row[data-act]"); if (!r) return;
    const [kind, arg] = r.dataset.act.split(":");
    if (kind === "card") { const c = ovCards[Number(arg)]; ovClose(); if (c) { jumpToAsk(c); const f = c.querySelector(".card-actions input, .card-actions button.primary"); if (f) f.focus({ preventScroll: true }); } }
    else if (kind === "job") { const j = jobs.get(Number(arg)); ovClose(); if (j) { openSplit(j); ovFrom = true; } }
    else if (kind === "cx") cxOpen();
    else if (kind === "queue") { ovClose(); input.focus(); }
  });
  ovBody.addEventListener("keydown", (e) => { if ((e.key === "Enter" || e.key === " ") && e.target.closest(".ov-row[data-act]")) { e.preventDefault(); e.target.click(); } });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && ovIsOpen() && escFor("overview", e)) { ovClose(); input.focus(); } });
  setInterval(() => { if (document.hidden) return; ovBadge(); if (ovIsOpen()) ovRender(); }, 1000);
  // The badge follows the cards the moment they appear or go, not up to a second later (a picture taken in
  // that second showed the icon lit or not depending on timing). The interval above stays for job changes.
  let ovBadgeQueued = false;
  new MutationObserver(() => { if (ovBadgeQueued) return; ovBadgeQueued = true; requestAnimationFrame(() => { ovBadgeQueued = false; ovBadge(); }); })
    .observe(log, { childList: true, subtree: true });
  // For tests: when anything last changed in the panel (the ticking live line aside), so a picture is taken
  // only once the panel has been still, never after a longer sleep. See window.__mentat.quiet().
  let lastChange = Date.now();
  new MutationObserver((muts) => {
    if (muts.some((m) => !turnLive.contains(m.target))) lastChange = Date.now();
  }).observe(document.body, { childList: true, subtree: true, attributes: true, characterData: true });


  // Context page (a row of the Overview): what the model gets with every message (instructions, pins, notes) and saved
  // items, from the folder's store (src/mentat/context.py). Same frame as Overview.
  const cxBody = document.getElementById("cxBody");
  const cxTok = document.getElementById("cxTok"), cxBarFill = document.getElementById("cxBarFill"), cxMeter = document.getElementById("cxMeter");
  const CX_ICON = {
    rules: '<path d="M4 1.8h5.5L12 4.3v9.9H4z"/><path d="M6.2 7h3.6M6.2 9.4h3.6M6.2 11.8h2.2"/>',
    file: '<path d="M4 1.8h5.5L12 4.3v9.9H4z"/><path d="M9.5 1.8v2.5H12"/>',
    lines: '<path d="M4 1.8h5.5L12 4.3v9.9H4z"/><path d="M6 8h4M6 10.5h2.5" stroke-width="1.8"/>',
    folder: '<path d="M1.8 4.2h4.3l1.5 1.5h6.6v7.5H1.8z"/>',
    note: '<path d="M3 2.5h10v7.2L9.7 13H3z"/><path d="M9.7 13V9.7H13"/>',
    screenshot: '<rect x="1.8" y="3" width="12.4" height="10" rx="1.5"/><circle cx="5.6" cy="6.6" r="1.2"/><path d="m2.4 12 3.8-3.6 2.6 2.4 2-1.8 3 2.6"/>',
    report: '<path d="M2.5 13.5h11"/><path d="M4.5 11V8M8 11V4.5M11.5 11V6.5" stroke-width="1.8"/>',
    plan: '<path d="M6.5 4h7M6.5 8h7M6.5 12h7"/><path d="m2 4 1 1 1.6-1.8M2 8l1 1 1.6-1.8"/><circle cx="3" cy="12" r=".9"/>',
    diff: '<path d="M4.5 2v12M11.5 2v12"/><path d="M2.5 6h4M9.5 6h4M11.5 4v4" stroke-width="1.5"/><path d="M2.5 11h4" stroke-width="1.5"/>',
    plus: '<path d="M8 3.5v9M3.5 8h9"/>',
    x: '<path d="M4.5 4.5l7 7M11.5 4.5l-7 7"/>',
  };
  CX_ICON.file_saved = CX_ICON.file;
  const cxShut = new Set();
  let cxData = null, cxNoteOpen = false;
  const cxK = (n) => (n >= 1000 ? (n / 1000).toFixed(1).replace(/\.0$/, "") + "k" : String(n || 0));
  const cxAgo = (at) => { const s = Math.max(0, Date.now() / 1000 - (at || 0)); return s < 60 ? "now" : s < 3600 ? Math.floor(s / 60) + " m" : s < 86400 ? Math.floor(s / 3600) + " h" : Math.floor(s / 86400) + " d"; };
  const cxBase = (p) => String(p || "").replace(/\/+$/, "").split("/").pop() || p;
  const cxDir = (p) => { const a = String(p || "").replace(/\/+$/, "").split("/"); a.pop(); return a.join("/"); };
  function cxRender() {
    const d = cxData;
    if (!d) { cxBody.innerHTML = ""; return; }
    const win = d.window || 32768;
    cxTok.textContent = cxK(d.tokens) + " / " + Math.round(win / 1024) + "k";
    cxBarFill.style.width = Math.min(100, (d.tokens / win) * 100).toFixed(1) + "%";
    cxMeter.classList.toggle("over", d.tokens > (d.budget || 3000) + d.rules.reduce((a, r) => a + r.tokens, 0));
    const row = (r) => '<li class="ov-row cx-row' + (r.cls ? " " + r.cls : "") + '" tabindex="0" data-act="' + escHtml(r.act) + '"' + (r.tip ? ' data-tip="' + escHtml(r.tip) + '"' : "") + ">"
      + '<span class="ov-ico">' + OV_SVG(CX_ICON[r.ico] || CX_ICON.file, 1.4) + '</span><span class="ov-txt"><div class="ov-t">' + escHtml(r.t) + '</div><div class="ov-s">' + escHtml(r.s) + "</div></span>"
      + '<span class="ov-tm">' + escHtml(r.tm || "") + "</span>"
      + (r.rm ? '<button class="cx-rm" data-rm="' + escHtml(r.rm) + '" data-tip="' + r.rmTip + '" aria-label="' + r.rmTip + '">' + OV_SVG(CX_ICON.x, 1.6) + "</button>" : "") + "</li>";
    const sec = (id, name, rows, add, empty, pre) => '<section class="ov-sec' + (cxShut.has(id) ? " shut" : "") + '" id="' + id + '"><div class="ov-sh cx-sh">'
      + '<button class="cx-shb" data-sec="' + id + '" aria-expanded="' + !cxShut.has(id) + '">' + OV_SVG(OV_ICON.chev, 1.6) + "<span>" + name + '</span><span class="ov-n">· ' + rows.length + "</span></button>"
      + (add ? '<button class="cx-add" data-add="' + id + '" data-tip="' + add + '" aria-label="' + add + '">' + OV_SVG(CX_ICON.plus, 1.6) + "</button>" : "")
      + '</div><ul class="ov-rows">' + (pre || "") + rows.map(row).join("") + "</ul>" + (!rows.length && !pre && empty ? '<div class="cx-empty">' + empty + "</div>" : "") + "</section>";
    const HOW = { whole: "", outline: "outline", lines: "", list: "file list", missing: "missing" };
    const rules = d.rules.map((r, i) => ({ ico: "rules", t: r.label, s: r.sub + (r.rules ? " · " + r.rules + (r.rules === 1 ? " rule" : " rules") : ""), tm: cxK(r.tokens), act: "rules:" + i }));
    const pins = d.pins.map((p, i) => ({ ico: p.kind === "folder" ? "folder" : p.kind === "lines" ? "lines" : "file",
      t: p.kind === "folder" ? cxBase(p.path) + "/" : cxBase(p.path) + (p.start ? " " + p.start + "–" + (p.end || p.start) : ""),
      s: [cxDir(p.path), HOW[p.how]].filter(Boolean).join(" · ") || "Project folder", tm: p.how === "missing" ? "" : cxK(p.tokens),
      tip: p.how === "outline" ? "Big file: names and lines only" : "", cls: p.how === "missing" ? "missing" : "", act: "pin:" + i, rm: "pin:" + i, rmTip: "Unpin" }));
    const notes = d.notes.map((n, i) => ({ ico: "note", t: n.text, s: (n.by === "mentat" ? "mentat" : "You") + " · " + cxAgo(n.at), tm: "", cls: n.by === "mentat" ? "by-mentat" : "", act: "note:" + i, rm: "note:" + i, rmTip: "Delete" }));
    const saved = d.saved.map((x) => ({ ico: CX_ICON[x.kind] ? x.kind : "file", t: x.title || x.name, s: x.kind.charAt(0).toUpperCase() + x.kind.slice(1) + " · " + (x.by === "mentat" ? "mentat" : "you"), tm: cxAgo(x.at), act: "saved:" + x.name, rm: "saved:" + x.name, rmTip: "Delete" }));
    const noteIn = cxNoteOpen ? '<li class="ov-row cx-row cx-new" id="cxNewNote"><span class="ov-ico">' + OV_SVG(CX_ICON.note, 1.4) + '</span><input class="cx-in" id="cxNoteIn" type="text" spellcheck="false" maxlength="300" placeholder="Note for mentat" aria-label="Note for mentat"><span class="ov-tm cx-enter">↵</span></li>' : "";
    const keep = document.getElementById("cxNoteIn"), typed = keep ? keep.value : "";
    cxBody.innerHTML = sec("cxRules", "Instructions", rules)
      + sec("cxPins", "Pinned", pins, "Pin file or folder", "Pin files mentat should always see")
      + sec("cxNotes", "Notes", notes, "Add note", "Facts mentat should remember", noteIn)
      + sec("cxSaved", "Saved", saved, "", "Reports and plans mentat saves");
    const ni = document.getElementById("cxNoteIn");
    if (ni) { ni.value = typed; ni.focus(); }
  }
  const cxSend = (m) => vscode.postMessage(Object.assign({ type: "context" }, m));
  function cxOpen() {
    hidePop(); usagePop.classList.remove("open"); ovClose();
    rightHidden = false; document.body.classList.add("cx-open"); sideSync();
    cxRender(); cxSend({ op: "get" });
    const back = document.getElementById("cxBack"); if (back) back.focus();
  }
  function cxClose() { document.body.classList.remove("cx-open"); sideSync(); cxNoteOpen = false; }
  const cxIsOpen = () => document.body.classList.contains("cx-open");
  function onContext(ev) {
    if (ev.type === "context_changed") { if (cxIsOpen()) cxSend({ op: "get" }); return; }
    if (ev.context) cxData = ev.context;
    if (ev.op === "note" && !ev.error) cxNoteOpen = false;
    if (cxIsOpen()) cxRender();
    else ovChanged();
  }
  document.getElementById("cxBack").onclick = () => ovOpen();
  cxBody.addEventListener("click", (e) => {
    const h = e.target.closest(".cx-shb");
    if (h) { const id = h.dataset.sec; if (cxShut.has(id)) cxShut.delete(id); else cxShut.add(id); cxRender(); return; }
    const add = e.target.closest(".cx-add");
    if (add) {
      if (add.dataset.add === "cxPins") cxSend({ op: "pin_pick" });
      else { cxNoteOpen = true; cxShut.delete("cxNotes"); cxRender(); }
      return;
    }
    const rm = e.target.closest(".cx-rm");
    if (rm) {
      const [k, ...rest] = rm.dataset.rm.split(":"), arg = rest.join(":");
      if (k === "pin") cxSend({ op: "unpin", index: Number(arg) });
      else if (k === "note") cxSend({ op: "unnote", index: Number(arg) });
      else if (k === "saved") cxSend({ op: "unsave", name: arg });
      return;
    }
    const r = e.target.closest(".cx-row[data-act]");
    if (!r || !cxData) return;
    const [k, ...rest] = r.dataset.act.split(":"), arg = rest.join(":");
    if (k === "rules") cxSend({ op: "open", what: "rules", index: Number(arg) });
    else if (k === "pin") cxSend({ op: "open", what: "pin", index: Number(arg) });
    else if (k === "saved") cxSend({ op: "open", what: "saved", name: arg });
  });
  cxBody.addEventListener("keydown", (e) => {
    if (e.target.id === "cxNoteIn") {
      if (e.key === "Enter" && e.target.value.trim()) { e.preventDefault(); cxSend({ op: "note", text: e.target.value.trim() }); }
      else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); cxNoteOpen = false; cxRender(); }
      return;
    }
    if ((e.key === "Enter" || e.key === " ") && e.target.matches(".cx-row[data-act]")) { e.preventDefault(); e.target.click(); }
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && cxIsOpen() && escFor("cxPage", e)) { cxClose(); input.focus(); } });

  // Test hook for scripts/uicheck: read-only panel state plus a few actions. Nothing calls it in normal use.
  window.__mentat = {
    // Tests: always show the first quote, so a screenshot is the same every run (scripts/mockups).
    pin() {
      quotePin = 0; save({ quotePin }); welcomeQuote = MENTAT_QUOTES[0];
      const sub = log.querySelector(".welcome .welcome-sub:not(.note)");
      if (sub) sub.removeAttribute("style");
      if (sub) sub.textContent = welcomeSubText();
      return true;
    },
    // True once the panel has been still for ms, the logo is at rest and the Overview badge matches the cards on screen.
    quiet(ms) {
      ovBadge();
      return !log.querySelector(".w-sigil[data-play]") && Date.now() - lastChange >= (ms || 400);
    },
    state() {
      const shown = (el) => !!el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden";
      const btns = (c) => Array.from(c.querySelectorAll("button")).filter((b) => !b.disabled).map((b) => b.textContent.trim() || b.getAttribute("aria-label") || "");
      return {
        busy, mode: curMode, phase: curPhase, stopping, logoPlays,
        queue: queuedTasks.map((t) => ({ text: t.text, mode: t.mode, sent: !!t.sent })),
        paused: queuePaused,
        live: shown(liveStatus) ? liveStatus.textContent.replace(/\s+/g, " ").trim().slice(0, 200) : "",
        stall: shown(stallBar),
        cards: Array.from(log.querySelectorAll(".card")).map((c) => ({ text: c.textContent.replace(/\s+/g, " ").trim().slice(0, 200), buttons: btns(c) })),
        jobs: Array.from(jobs.values()).map((j) => ({ id: j.id, title: j.title, status: j.status,
          chip: j.chip.isConnected ? j.chip.textContent.replace(/\s+/g, " ").trim() : "",
          h: Math.round(j.chip.getBoundingClientRect().height), steps: jobSteps(j).map((x) => x.state + ":" + x.text),
          events: j.events.length, branch: j.branch || "", cps: (j.cps || []).map((c) => c.label), ack: ((j.home.closest(".msg") || document).querySelector(".ack") || {}).textContent || "" })),
        pop: pop.classList.contains("open") ? pop.textContent.replace(/\s+/g, " ").trim() : "",
        split: splitJob, editorJob,
        context: document.body.classList.contains("cx-open") ? Array.from(cxBody.querySelectorAll(".ov-sec")).map((x) => x.id + ":" + x.querySelectorAll(".cx-row:not(.cx-new)").length).join(",") : "",
        overview: document.body.classList.contains("ov-open") ? Array.from(ovBody.querySelectorAll(".ov-sec")).map((x) => x.id + ":" + x.querySelectorAll(".ov-row").length).join(",") : "",
        ovBadge: ovBtnN.textContent,
        worker: splitJob ? workerView.state() : null,
        workerShown: workerViewEl.getClientRects().length > 0,
        workerRect: (() => { const r = workerViewEl.getBoundingClientRect(); return splitJob ? [Math.round(r.left), Math.round(r.width)] : null; })(),
        logRect: (() => { const r = log.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.width)]; })(),
        messages: Array.from(log.querySelectorAll(".msg")).map((m) => ({ role: m.classList.contains("user") ? "user" : "assistant", text: m.textContent.replace(/\s+/g, " ").trim().slice(0, 300),
          reaction: (m.querySelector(":scope > .msg-react") || {}).textContent || "" })),
        editing: editing ? editing.ta.value : null,
        notes: Array.from(log.querySelectorAll(".rewind-note")).map((n) => n.textContent.trim()),
        input: input.value, images: pendingImages.length, incognito,
        recent: pastChats.map((x) => x.title || "Untitled chat"),
        reHeads: Array.from(log.querySelectorAll(".re-head")).map((h) => ({ text: h.textContent.trim(), h: Math.round(h.getBoundingClientRect().height),
          below: (h.nextElementSibling || {}).textContent || "" })),
        flash: Array.from(log.querySelectorAll(".msg.user.re-flash")).map((u) => u.textContent.trim()).join("|"),
        scroll: { away: Math.round(log.scrollHeight - log.scrollTop - log.clientHeight), auto: chat.auto },
      };
    },
    send(text) { input.value = text; syncSendState(); sendTask(); },
    stop() { stopBtn.click(); },
    replyWorker(text) { workerView.reply(text); },
    undoTo(label) {
      const row = Array.from(pop.querySelectorAll(".wp-cp")).find((r) => r.textContent.includes(label));
      const b = row && row.querySelector(".wp-undo");
      if (b && !b.disabled) b.click();
      return !!(b && !b.disabled);
    },
    clickReHead(i) { const h = log.querySelectorAll(".re-head")[i]; if (h) h.click(); return !!h; },
    hoverJob(i) { const j = Array.from(jobs.values())[i]; if (j) showPop(j, true); return !!j; },
    context(m) { cxSend(m); return true; },
    openChat(i) { vscode.postMessage({ type: "load_session", id: pastChats[i].id }); },
    clickCard(label) {
      const b = Array.from(log.querySelectorAll(".card button")).reverse().find((x) => !x.disabled && (x.textContent.trim() || x.getAttribute("aria-label") || "").startsWith(label));
      if (b) b.click();
      return !!b;
    },
  };

  let hasOrchestrator = false;
  window.addEventListener("message", ({ data: ev }) => {
    if (ev.type === "gpu_queue") { onGpuQueue(ev); return; }
    if (ev.type === "hosts") { onHosts(ev); return; }
    if (ev.type === "ssh_activity") { onSshActivity(ev); return; }
    if (ev.type === "ssh_job_end") return;  // the extension shows a notice when the panel is hidden
    if (ev.type === "context" || ev.type === "context_changed") { onContext(ev); return; }
    lastEventAt = Date.now();
    if (ev.type === "ready") {
      clearsDrawn = 0;  // a restarted agent never answers the old one's clears
      if (typeof ev.orchestrator === "boolean") hasOrchestrator = ev.orchestrator;
      if (typeof ev.incognito === "boolean") setIncognito(ev.incognito);
      if (log.querySelector(".welcome")) vscode.postMessage({ type: "list_sessions" });
      setModel(ev.model);
      save({ model: modelName });
      // A ready without a mode means the host's saved mode was edit when it sent it; a click since then is newer.
      curMode = ev.mode || (ev.plan ? "ask" : pickedMode || "edit");
      isPlan = curMode === "ask";
      updatePlanBtn();  // the saved mode: its buttons, composer tint and accent, not just the variable
    } else if (ev.type === "orch_reply" && ev.text) {
      const el = addMsg("assistant", "");
      el.innerHTML = renderMarkdown(ev.text, false);
      addLiveBar(el, ev.text);
      scroll();
      isPlan = curMode === "ask";
      updatePlanBtn();
    } else if (ev.type === "starters_menu_request") {
      vscode.postMessage({ type: "starters_menu", items: allStarters().map((c) => ({ id: c.id, label: c.label, source: c.source || "default",
        hint: typeof c.hint === "function" ? "" : (c.hint || ""), pin: !!c.pin, file: c.file || "" })) });
    } else if (ev.type === "starters") {
      customStarters = Array.isArray(ev.items) ? ev.items : [];
      hiddenStarters = Array.isArray(ev.hidden) ? ev.hidden : [];
      pinnedStarters = Array.isArray(ev.pinned) ? ev.pinned : [];
      paintStarters();
    } else if (ev.type === "incognito") {
      setIncognito(Boolean(ev.on));
    } else if (ev.type === "rail_style") {
      const worm = ev.value === "sandworm";
      const dots = ev.value === "dots";
      document.body.classList.toggle("rail-line", !worm && !dots);
      document.body.classList.toggle("rail-worm", worm);
      document.body.classList.toggle("rail-dots", dots);
      document.body.classList.toggle("rail-head", worm);
      for (const d of turnDots.children) { d.style.removeProperty("--w"); d.style.removeProperty("--o"); d.style.removeProperty("--dx"); d.style.removeProperty("--dw"); d.style.removeProperty("--dh"); }
      syncTurnRail();
    } else if (ev.type === "open_allow") {
      openAllow();
    } else if (ev.type === "allow_list" && Array.isArray(ev.items)) {
      const wasSaving = /saving…$/.test(allowStatus.textContent);
      allowItems = ev.items.slice();
      renderAllow();
      if (wasSaving) {
        allowStatus.textContent = ev.pending ? "Saved · applies next turn" : "Saved";
        allowStatus.classList.add("saved");
      }
    } else if (ev.type === "models_list") {
      const models = Array.isArray(ev.models) ? ev.models : [];
      modelList.innerHTML = "";
      if (!models.length) {
        modelList.innerHTML = '<div style="padding:4px 8px;opacity:0.6;font-size:11px;">No local models found</div>';
      } else {
        const trashSvg = '<svg width="11" height="11" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M2.5 4h11M6 4V2.5h4V4M4.5 4l.6 9.5h5.8l.6-9.5"/></svg>';
        const visRe = /qwen3.5|gemma4|llava|vision/i;
        const allVis = models.every((n) => visRe.test(n)); // only tag Vision when it tells models apart
        for (const name of models) {
          const b = document.createElement("button");
          const active = name === ev.current;
          const isVis = !allVis && visRe.test(name);
          b.dataset.tip = name + (visRe.test(name) ? " · can read images" : "");
          const right = '<span class="m-slot">' + (active
            ? '<span class="chk">&#10003;</span>'
            : '<span class="m-rm" data-tip="Remove ' + escHtml(name) + '">' + trashSvg + '</span>') + "</span>";
          b.innerHTML = '<span class="m-row">' + modelIcon(name) + '<span class="m-name">' + escHtml(name) + '</span>'
            + (isVis ? '<span class="m-tag">Vision</span>' : '') + '</span>' + right;
          const rmBtn = b.querySelector(".m-rm");
          if (rmBtn) {
            rmBtn.onclick = (e) => {
              e.stopPropagation();
              modelMenu.classList.remove("open");
              vscode.postMessage({ type: "remove_model_direct", model: name });
            };
          }
          b.onclick = () => {
            modelMenu.classList.remove("open");
            if (!active) vscode.postMessage({ type: "select_model", model: name });
          };
          modelList.appendChild(b);
        }
      }
      const recs = Array.isArray(ev.recommended) ? ev.recommended : [];
      if (recs.length) {
        const div = document.createElement("div");
        div.className = "menu-div";
        modelList.appendChild(div);
        const hdr = document.createElement("div");
        hdr.className = "ctx-menu-title";
        hdr.textContent = "Recommended";
        modelList.appendChild(hdr);
        for (const r of recs) {
          const b = document.createElement("button");
          b.dataset.tip = "Download " + r.name + " (" + r.note + ")";
          const tagCls = r.tag === "New" ? "m-tag new" : "m-tag";
          b.innerHTML = '<span class="m-row">' + modelIcon(r.name) + '<span class="m-name">' + escHtml(r.name) + '</span>'
            + '<span class="' + tagCls + '">' + escHtml(r.tag) + '</span></span>'
            + '<span class="m-slot"><span class="m-dl">&#8595;</span></span>';
          b.onclick = () => {
            modelMenu.classList.remove("open");
            vscode.postMessage({ type: "download_model", model: r.name });
          };
          modelList.appendChild(b);
        }
      }
    } else if (ev.type === "toggle_side") {
      fsToggle(ev.side);
    } else if (ev.type === "sessions") {
      pastChats = Array.isArray(ev.sessions) ? ev.sessions : [];
      save({ chats: pastChats.length > 0 });
      syncHint();
      chatNow = ev.current || null;
      fsChats();
    } else if (ev.type === "restored" && Array.isArray(ev.messages) && ev.messages.length > 0) {
      setReplyQuote("");
      if (firstMsg && input.value === firstMsg) { input.value = ""; syncSendState(); }  // it is for a new chat, not an old one
      renderHistory(ev.messages);
    } else if (ev.type === "edit_confirm") {
      editConfirm(ev);
    } else if (ev.type === "rewound") {
      // The agent dropped the edited message and everything after it, and put the files back: redraw the chat as
      // it now is, then send the edited text as a new message.
      editing = null;
      setReplyQuote("");
      closeSplit(); hidePop();
      curJob = null; cpJob = null; jobs.clear();
      resetAssistant();
      setBusy(false);
      queuedTasks = []; queuePaused = false; renderQueue();
      if (Array.isArray(ev.messages) && ev.messages.length) renderHistory(ev.messages);
      else { clearWelcome(); log.innerHTML = ""; forgetPrompts(); }
      remember(String(ev.text || ""));
      if (ev.note) {
        const n = document.createElement("div");
        n.className = "mode-note rewind-note";
        n.setAttribute("role", "status");
        n.innerHTML = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3v4h4"/><path d="M3.5 7A5 5 0 1 1 5 11.5"/></svg>';
        const t = document.createElement("span");
        t.textContent = ev.note.charAt(0).toUpperCase() + ev.note.slice(1);
        n.appendChild(t);
        log.appendChild(n);
      }
      submitTask(String(ev.text || ""), Array.isArray(ev.images) ? ev.images : [], "");
    } else if (ev.type === "worm_menu") {
      if (ev.home) window.__mentatHome = ev.home;
      openWormPop(ev.items || []);
    } else if (ev.type === "worm_added") {
      if (modePopKind === "worm") {
        const list = modePop.querySelector(".mp-list");
        const rows = [...list.querySelectorAll(".mp-row")];
        (ev.items || []).forEach((it) => { const r = rows.find((x) => x.dataset.path === it.path); if (r) setRowOn(r, true); else list.append(wormRow(it)); });
        const w = modePop.querySelector("#mpWarn"); if (w) w.textContent = (ev.refused || []).map((r) => "Not allowed: " + r).join(" · ");
        syncWormGo();
      }
    } else if (ev.type === "auto_menu") {
      openAutoPop(ev.items || [], ev.current || "default");
    } else if (ev.type === "mode") {
      if (ev.mode) curMode = ev.mode;
      if (ev.preset) autoPreset = ev.preset;
      isPlan = Boolean(ev.plan);
      wormModeBtn.dataset.tip = curMode === "shai-hulud" && ev.folders
        ? "Shai-Hulud loose in:\n" + ev.folders.join("\n") : WORM_TITLE;
      updatePlanBtn();
    } else if (ev.type === "attach_image" && ev.b64) {
      addPendingImage(ev.b64);
    } else if (ev.type === "repo_hints") {
      repoHints = { dirtyCount: Number(ev.dirtyCount || 0) };
      paintStarters();
    } else if (ev.type === "run_init") {
      input.value = "/init";
      sendTask();
    } else if (ev.type === "insert_input") {
      input.value = (input.value ? input.value + "\n" : "") + ev.text;
      syncSendState();
      input.focus();
    } else if (ev.type === "usage") {
      ctxTotal = Number(ev.context) || ctxTotal;
      ctxEstimate = 0;
      setRing(Number(ev.prompt_tokens || 0), false);
      if (curJob) { curJob.ctx = { used: Number(ev.prompt_tokens) || 0, total: ctxTotal }; jobChanged(curJob); }
    } else if (ev.type === "cleared") {
      const sent = !ev.fresh && clearsDrawn && !log.querySelector(".welcome");
      if (!sent) firstMsg = String(ev.first || "");
      if (!ev.fresh && clearsDrawn) {  // already emptied: a message sent since then stays
        clearsDrawn--;
        if (!sent) { offerFirst(); syncSendState(); }
      } else emptyChat(ev.fresh);
    } else if (ev.type === "think") {
      curAction = "Thinking";
      if (curJob) jobEvent(curJob, ev);
      else if (busy) pendingThink = (pendingThink + String(ev.text || "")).slice(-20000);
    } else if (ev.type === "say") {
      // While a worker runs, its narration is transcript (split view), not chat: the chat gets the report at the end.
      if (busy && (curJob || hasOrchestrator)) { jobEvent(ensureJob(), ev); return; }
      ensureAssistant();
      curRaw += ev.text;
      renderStable();
    } else if (ev.type === "job_start") {
      if (busy) startJob(String(ev.title || "") || shortTitle(lastUserText()), String(ev.ack || ""));
    } else if (ev.type === "checklist" || ev.type === "plan") {
      if (busy) jobEvent(ensureJob(), ev);
    } else if (ev.type === "worktree" || ev.type === "checkpoint") {
      // Undo points (#worktrees): each lands on the job that made it; an undo after the run lands on the last one.
      const j = curJob || cpJob;
      if (j) { jobEvent(j, ev); cpJob = j; }
    } else if (ev.type === "worker_reply") {
      const j = jobs.get(Number(ev.job));
      if (j) jobEvent(j, { type: "reply", text: String(ev.text || "") });
    } else if (ev.type === "split_closed") {
      editorJob = 0;
    } else if (ev.type === "mode_note") {
      // A mode change is a status line in the chat, not something the assistant said. On the new chat screen it
      // must not start a chat: it shows for a moment in place of the tagline, and the welcome stays.
      if (log.querySelector(".welcome")) { flashWelcomeNote(ev); return; }
      const n = document.createElement("div");
      n.className = "mode-note" + (ev.mode === "shai-hulud" ? " worm" : "");
      n.setAttribute("role", "status");
      const ic = wormModeBtn && ev.mode === "shai-hulud" ? wormModeBtn.querySelector("svg") : null;
      if (ic) n.appendChild(ic.cloneNode(true));
      const t = document.createElement("span");
      t.textContent = String(ev.text || "");
      if (Array.isArray(ev.folders) && ev.folders.length) n.dataset.tip = ev.folders.join("\n");
      n.appendChild(t);
      log.appendChild(n);
      scroll();
    } else if (ev.type === "info" && /^MCP:/.test(String(ev.text || ""))) {
      // MCP status line: keep it visible above the reply rather than inside the collapsed work log
      clearWelcome();
      const n = document.createElement("div");
      n.className = "mcp-note";
      n.textContent = ev.text;
      log.appendChild(n);
      scroll();
    } else if (ev.type === "info") {
      if (busy) {
        const it = String(ev.text || "");
        // "→ tool(...)" and "$ cmd" lines duplicate tool_start, which draws the step row; the rest are notes.
        if (/^→ /.test(it)) { curPhase = "tool"; toolName = it.slice(2).split("(")[0]; toolCmd = it.slice(2); }
        else if (/^\$ /.test(it)) { curPhase = "tool"; toolName = "run_command"; toolCmd = it.slice(2); }
        // A command's output lines go to its tail, also when a progress event moved curPhase meanwhile: they used
        // to land as a column of italic note rows in the worker's transcript (issue 307).
        else if ((curPhase === "tool" || cmdOpen) && /^  /.test(it)) jobEvent(curJob, { type: "tool_output", text: cleanOut(it.slice(2)) });
        else if (it.trim()) jobEvent(ensureJob(), { type: "info", text: it.trim() });
        curAction = curPhase === "tool" && TOOL_LABELS[toolName] ? TOOL_LABELS[toolName] : it.replace(/^[|]$/g, "").slice(0, 60);
        if (workStart) { liveAction.textContent = curAction; liveTime.textContent = fmtElapsed(Math.max(1, Math.round((Date.now() - workStart) / 1000))); }
      } else {
        addMsg("assistant", ev.text);
      }
    } else if (ev.type === "stats" && ev.stats && wantUsagePop) {
      wantUsagePop = false;
      renderUsagePop(ev.stats);
    } else if (ev.type === "stats" && ev.stats) {
      const s = ev.stats;
      const h = s.historic || {};
      const pct = Math.min(100, Math.max(0, Number(s.context_pct) || 0));
      const barCls = pct >= 85 ? "stat-bar-fill crit" : pct >= 70 ? "stat-bar-fill warn" : "stat-bar-fill";
      const ctxK = (s.prompt_tokens / 1000).toFixed(1) + "k / " + Math.round(s.context / 1000) + "k (" + pct + "%)";
      const row = (k, v) => '<span class="stats-k">' + escHtml(k) + '</span><span class="stats-v">' + escHtml(String(v)) + '</span>';
      let sparkHtml = "";
      const pts = Array.isArray(s.tok_s_history) ? s.tok_s_history.filter((x) => x > 0) : [];
      if (pts.length >= 2) {
        const mn = Math.min(...pts), mx = Math.max(...pts), span = Math.max(1, mx - mn);
        const coords = pts.map((v, i) => {
          const x = (i / (pts.length - 1)) * 100;
          const y = 22 - ((v - mn) / span) * 18;
          return x.toFixed(1) + "," + y.toFixed(1);
        }).join(" ");
        sparkHtml = '<div class="stat-bar-wrap"><svg class="spark-svg" viewBox="0 0 100 26" preserveAspectRatio="none">'
          + '<polyline fill="none" stroke="var(--m-teal)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" points="' + coords + '"/>'
          + '</svg></div>';
      }
      let modelsHtml = "";
      const mEntries = Object.entries(h.models || {}).filter(([n]) => !n.startsWith("fake:")).sort((a, b) => (b[1].turns || 0) - (a[1].turns || 0)).slice(0, 5);
      if (mEntries.length) {
        const maxT = Math.max(1, ...mEntries.map(([, v]) => v.turns || 0));
        modelsHtml = '<div class="stats-sec">Models Used</div>' + mEntries.map(([mName, mv]) => {
          const w = Math.max(6, Math.round(100 * (mv.turns || 0) / maxT));
          const pk = mv.peak_tok_s ? " · " + mv.peak_tok_s + " tok/s" : "";
          return '<div class="mb-row"><div class="mb-head"><span>' + escHtml(mName) + '</span><span>'
            + (mv.turns || 0) + ' turns' + escHtml(pk) + '</span></div>'
            + '<div class="stat-bar-track"><div class="stat-bar-fill" style="width:' + w + '%"></div></div></div>';
        }).join("");
      }
      const savedUsd = (((h.total_eval_tokens || 0) * 15) / 1e6 + ((h.turns || 0) * 4000 * 3) / 1e6);
      const savedStr = "$" + savedUsd.toFixed(2) + " est. vs cloud API";
      const html = [
        '<div class="stats-sec">Session</div>',
        row("mentat", "v" + (s.ext_version || "0.1")),
        row("Model", s.model + " (" + s.profile + " · " + s.mode + ")"),
        row("Speed", (s.last_tok_s ? s.last_tok_s + " tok/s" : "—") + (s.last_prefill_s ? " · prefill " + s.last_prefill_s + "s" : "")),
        sparkHtml,
        row("Context", ctxK),
        '<div class="stat-bar-wrap"><div class="stat-bar-track"><div class="' + barCls + '" style="width:' + pct + '%"></div></div></div>',
        row("Activity", s.turns + " turns · " + s.tool_calls + " tools · " + s.files_edited + " edits"),
        row("Output", s.total_eval_tokens + " tok"),
        row("GPU", s.gpu || "idle"),
        row("MCP", s.mcp_servers && s.mcp_servers.length ? s.mcp_servers.join(", ") : "none"),
        '<div class="stats-sec">All-Time (local)</div>',
        row("Totals", (h.turns || 0) + " turns · " + (h.tool_calls || 0) + " tools"),
        row("Output", (h.total_eval_tokens || 0) + " tok"),
        row("API saved", savedStr),
        row("Peak", h.peak_tok_s ? h.peak_tok_s + " tok/s" : "—"),
        modelsHtml,
      ].join("");
      usagePop.innerHTML = '<div class="up-head"><strong>Stats for Nerds</strong><span class="up-acts" style="margin-left:auto;">'
        + '<button id="closeStatsPop" data-tip="Close">✕</button></span></div>'
        + '<div class="stats-grid">' + html + '</div>';
      usagePop.classList.add("open");
    fitPop(usagePop);
      const cb = document.getElementById("closeStatsPop");
      if (cb) cb.onclick = () => usagePop.classList.remove("open");
    } else if (ev.type === "progress") {
      lastProgress = ev; lastProgressAt = Date.now();
      curPhase = ev.phase; if (ev.phase !== "drafting") toolCmd = "";
      renderLive();
    } else if (ev.type === "tool_start") {
      curPhase = "tool"; toolName = String(ev.name || ""); toolCmd = String(ev.detail || ""); hb = null;
      cmdOpen = /^(run_command|remote_exec)$/.test(toolName);
      curAction = TOOL_LABELS[toolName] || toolName.replace(/^mcp__/, "MCP ");
      if (busy) jobEvent(ensureJob(), ev);
      renderLive();
    } else if (ev.type === "tool_end") {
      cmdOpen = false;
      jobEvent(curJob, ev);
    } else if (ev.type === "run_start") {
      if (busy) jobEvent(ensureJob(), ev);
    } else if (ev.type === "heartbeat") {
      hb = ev;
      if (ev.what === "person" && curPhase !== "person") waitingOnPerson();
      renderLive();
      stepWaiting(ev.what === "person");
    } else if (ev.type === "tool_output") {
      const clean = cleanOut(ev.text);
      if (clean) jobEvent(curJob, { type: "tool_output", text: clean });
    } else if (ev.type === "steered") {
      (ev.ids || []).forEach((id) => {
        const i = queuedTasks.findIndex((t) => t.id === id);
        if (i < 0) return;
        const t = queuedTasks.splice(i, 1)[0];
        if (curBody && curRaw.trim()) { curBody.innerHTML = renderMarkdown(curRaw.trim(), false); addLiveBar(curAssistant, curRaw); }
        const keepStart = runStart;
        resetAssistant();
        addUserMsg(t.text, t.images).dataset.at = Date.now();
        if (!busy) setBusy(true); else runStart = keepStart;
        ensureWork();
      });
      renderQueue();
    } else if (ev.type === "cancelled") {
      if (ev.idle && !busy) return;
      if (curBody && curRaw.trim()) { curBody.innerHTML = renderMarkdown(curRaw.trim(), false); addLiveBar(curAssistant, curRaw); }
      log.querySelectorAll(".card-actions").forEach((a) => {
        if (a.querySelector("button")) a.innerHTML = '<span style="font-size:11px;opacity:0.6;">Cancelled by Stop</span>';
      });
      log.querySelectorAll(".ask-card .ask-input, .ask-card button").forEach((x) => { x.disabled = true; });
      const ran = curJob;
      if (curJob) { const j = curJob; j.acts = actionsSummary(ev.actions); finishJob(j, "stopped"); jobEvent(j, { type: "end", how: "Stopped", text: String(ev.text || "") }); }
      const hadWork = Boolean(workStart);
      setBusy(false);
      resetAssistant();
      if (ran) scroll();  // no "Done" line under a worker's answer, so bring its end into view here
      else if (hadWork || ev.text) addFoot("Stopped", ev.actions);
      queuePaused = queuedTasks.length > 0;
      renderQueue();
    } else if (ev.type === "error") {
      if (editing) cancelEdit();
      if (curJob) { const j = curJob; finishJob(j, "failed"); jobEvent(j, { type: "end", how: "Error", text: String(ev.text || "") }); }
      setBusy(false);
      resetAssistant();
      addMsg("error", ev.text);
    } else if (ev.type === "reaction" && ev.emoji) {
      const users = log.querySelectorAll(".msg.user");
      addReaction(users[users.length - 1], String(ev.emoji));
    } else if (ev.type === "done" && ev.reacted && !String(ev.text || "").trim()) {
      // A reaction was the whole answer: drop the empty reply bubble, no footer.
      if (curAssistant && !curRaw.trim() && !curJob) curAssistant.remove();
      if (curJob) { const j = curJob; finishJob(j, "done"); jobEvent(j, { type: "end", how: "Done" }); closeDone(j); }
      setBusy(false);
      resetAssistant();
      if (!queuePaused && queuedTasks.length && !queuedTasks.some((t) => t.sent)) sendNextQueued();
      else renderQueue();
    } else if (ev.type === "done") {
      const finalTxt = String(ev.text || "").trim();
      const job = curJob;
      if (job && finalTxt && curAssistant && userAfter(curAssistant)) {
        // The person wrote again while the worker ran: the report goes to the bottom, tied to its ask by a header.
        if (curBody) { const out = curRaw.trim(); curBody.innerHTML = out ? renderMarkdown(out, false) : ""; curBody.dataset.shown = ""; addLiveBar(curAssistant, out); }
        addReHead(job.title, job.ask);
        const el = addMsg("assistant", "");
        el.innerHTML = reportHtml(finalTxt, job);
        addLiveBar(el, finalTxt);
        scroll();
      } else if (curBody) {
        let out = curRaw.trim();
        if (finalTxt && !out.endsWith(finalTxt)) out = (out ? out + "\n\n" : "") + finalTxt;
        curBody.innerHTML = reportHtml(out, job);
        curBody.dataset.shown = "";
        addLiveBar(curAssistant, out);
      } else if (finalTxt) {
        const el = addMsg("assistant", "");
        el.innerHTML = reportHtml(finalTxt, job);
        addLiveBar(el, finalTxt);
      }
      const unfinished0 = (Array.isArray(ev.unfinished) && ev.unfinished.length) || /^(\*\*)?not finished/i.test(finalTxt);
      if (job) { job.acts = actionsSummary(ev.actions); finishJob(job, unfinished0 ? "unfinished" : "done"); jobEvent(job, { type: "end", how: unfinished0 ? "Not finished" : "Done", text: finalTxt }); closeDone(job); }
      const hadWork = Boolean(workStart);
      setBusy(false);
      resetAssistant();
      const unfinished = Array.isArray(ev.unfinished) ? ev.unfinished : [];
      if (job) scroll();
      else if (hadWork || (ev.actions && ev.actions.length) || unfinished.length) addFoot(unfinished.length || unfinished0 ? "Not finished" : "Done", ev.actions);
      // Steer messages already handed to the agent run next on their own; "After" items go when nothing is pending.
      if (!queuePaused && queuedTasks.length && !queuedTasks.some((t) => t.sent)) sendNextQueued();
      else renderQueue();
    } else if (ev.type === "approve_edit") {
      waitingOnPerson();
      finishWork();
      clearWelcome();
      const st = diffStats(ev.diff || "");
      const card = document.createElement("div");
      card.className = "card";
      const head = document.createElement("div");
      head.className = "card-head";
      head.innerHTML = "<strong>" + escHtml(ev.path) + '</strong><span class="stats"><span class="stat-add">+'
        + st.add + '</span> <span class="stat-del">-' + st.del + "</span></span>";
      card.appendChild(head);
      ovTag(card, "Edit", ev.path);
      const pre = document.createElement("pre");
      pre.innerHTML = renderDiffHtml(ev.diff || "");
      card.appendChild(pre);
      const actions = document.createElement("div");
      actions.className = "card-actions";
      const accept = document.createElement("button");
      // VS Code's own codicons (check, close, diff; CC BY 4.0), as its inline chat and diff editor use them.
      const ic = (b, cls, label, path) => {
        b.className = cls + " ic"; b.setAttribute("aria-label", label); b.dataset.tip = label;
        b.innerHTML = '<svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="' + path + '"/></svg>';
      };
      ic(accept, "primary", "Accept", "M13.6572 3.13573C13.8583 2.9465 14.175 2.95614 14.3643 3.15722C14.5535 3.35831 14.5438 3.675 14.3428 3.86425L5.84277 11.8642C5.64597 12.0494 5.33756 12.0446 5.14648 11.8535L1.64648 8.35351C1.45121 8.15824 1.45121 7.84174 1.64648 7.64647C1.84174 7.45121 2.15825 7.45121 2.35351 7.64647L5.50976 10.8027L13.6572 3.13573Z");
      const reject = document.createElement("button");
      ic(reject, "outline", "Reject", "M13.85 13.1502C14.05 13.3502 14.05 13.6602 13.85 13.8602C13.75 13.9602 13.62 14.0102 13.5 14.0102C13.38 14.0102 13.24 13.9602 13.15 13.8602L8 8.71023L2.85 13.8602C2.75 13.9602 2.62 14.0102 2.5 14.0102C2.38 14.0102 2.24 13.9602 2.15 13.8602C1.95 13.6602 1.95 13.3502 2.15 13.1502L7.3 8.00023L2.15 2.85023C1.95 2.65023 1.95 2.34023 2.15 2.14023C2.35 1.94023 2.66 1.94023 2.86 2.14023L8.01 7.29023L13.16 2.14023C13.36 1.94023 13.67 1.94023 13.87 2.14023C14.07 2.34023 14.07 2.65023 13.87 2.85023L8.72 8.00023L13.87 13.1502H13.85Z");
      const show = document.createElement("button");
      ic(show, "outline", "Open diff", "M5.5 2H2.5C1.673 2 1 2.673 1 3.5V12.5C1 13.327 1.673 14 2.5 14H5.5C6.327 14 7 13.327 7 12.5V3.5C7 2.673 6.327 2 5.5 2ZM2.5 3H5.5C5.775 3 6 3.224 6 3.5V5H2V3.5C2 3.224 2.225 3 2.5 3ZM5.5 13H2.5C2.225 13 2 12.776 2 12.5V6H6V12.5C6 12.776 5.775 13 5.5 13ZM13.5 2H10.5C9.673 2 9 2.673 9 3.5V12.5C9 13.327 9.673 14 10.5 14H13.5C14.327 14 15 13.327 15 12.5V3.5C15 2.673 14.327 2 13.5 2ZM10.5 3H13.5C13.775 3 14 3.224 14 3.5V8H10V3.5C10 3.224 10.225 3 10.5 3ZM13.5 13H10.5C10.225 13 10 12.776 10 12.5V10H14V12.5C14 12.776 13.775 13 13.5 13Z");
      show.onclick = () => vscode.postMessage({ type: "show_diff", id: ev.id });
      const resolve = (approved) => {
        actions.innerHTML = approved
          ? '<span style="font-size:11px;color:var(--m-teal);">&#10003; Accepted</span>'
          : '<span style="font-size:11px;color:var(--m-danger);">&#10005; Rejected</span>';
        personAnswered();
        vscode.postMessage({ type: "approval", id: ev.id, approved });
      };
      accept.onclick = () => resolve(true);
      reject.onclick = () => resolve(false);
      actions.append(accept, reject, show);
      card.appendChild(actions);
      log.appendChild(card);
      scroll();
    } else if (ev.type === "approve_command") {
      waitingOnPerson();
      finishWork();
      clearWelcome();
      const card = document.createElement("div");
      card.className = "card";
      const cmdText = String(ev.command || "");
      let label = "", body = "$ " + cmdText;
      if (ev.host) { label = String(ev.host); body = (/^(read|write) \//.test(cmdText) ? "" : "$ ") + cmdText; }
      else if (/^start MCP server/i.test(cmdText)) { label = "MCP server"; body = cmdText.replace(/^start MCP servers*/i, ""); }
      else if (/^mcp:/i.test(cmdText)) { label = "MCP tool"; body = cmdText.replace(/^mcp:/i, ""); }
      if (label) {
        const lab = document.createElement("div");
        lab.className = ev.host ? "cmd-label host-label" : "cmd-label";
        if (ev.host) lab.innerHTML = '<svg class="host-ico" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><rect x="2" y="2.5" width="12" height="4.5" rx="1.2"/><rect x="2" y="9" width="12" height="4.5" rx="1.2"/></svg>';
        lab.appendChild(document.createTextNode(label));
        card.appendChild(lab);
      }
      const pre = document.createElement("pre");
      pre.className = "wrap";
      pre.textContent = body;
      card.appendChild(pre);
      ovTag(card, ev.host ? "Command on " + ev.host : label || "Command", cmdText.replace(/^mcp:/i, ""));
      const actions = document.createElement("div");
      actions.className = "card-actions";
      const run = document.createElement("button");
      run.className = "primary"; run.textContent = "Once";
      const deny = document.createElement("button");
      deny.className = "outline"; deny.textContent = "Decline";
      const resolve = (approved, remember) => {
        card.remove();
        const m = { type: "approval", id: ev.id, approved };
        if (remember) m.remember = remember;
        personAnswered();
        vscode.postMessage(m);
      };
      run.onclick = () => resolve(true);
      deny.onclick = () => resolve(false);
      actions.append(run);
      const rem = ev.remember || {};
      if (rem.chat) {
        const chat = document.createElement("button");
        chat.className = "outline"; chat.textContent = "Session";
        chat.dataset.tip = ev.host ? "Allow on " + ev.host + " this chat" : rem.project && rem.project.kind === "prefix"
          ? "Allow in this chat:\n" + rem.project.rule
          : "Allow this command in this chat";
        chat.onclick = () => resolve(true, "chat");
        actions.append(chat);
      }
      if (rem.project) {
        const always = document.createElement("button");
        always.className = "outline";
        always.textContent = "Always";
        always.dataset.tip = ev.host ? "Always allow on " + ev.host + ":\n" + rem.project.rule + (rem.project.kind === "prefix" ? " ..." : "") : rem.project.kind === "prefix"
          ? "Always allow in this project:\n" + rem.project.rule
          : "Always allow this command here";
        always.onclick = () => resolve(true, "project");
        actions.append(always);
      }
      actions.append(deny);
      if (rem.why) {
        const w = document.createElement("div");
        w.className = "cmd-why";
        w.textContent = rem.why;
        card.appendChild(w);
      }
      card.appendChild(actions);
      log.appendChild(card);
      scroll();
    } else if (ev.type === "ssh_prompt") {
      // ssh asks: trust a new host key, or a login / sudo password. The password goes to the agent once and is
      // never kept: not in the chat, the session file or any log.
      waitingOnPerson();
      finishWork();
      clearWelcome();
      const card = document.createElement("div");
      card.className = "card ssh-card";
      const lab = document.createElement("div");
      lab.className = "cmd-label host-label";
      lab.innerHTML = '<svg class="host-ico" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><rect x="2" y="2.5" width="12" height="4.5" rx="1.2"/><rect x="2" y="9" width="12" height="4.5" rx="1.2"/></svg>';
      lab.appendChild(document.createTextNode(String(ev.host || "")));
      card.appendChild(lab);
      const q = document.createElement("div");
      q.className = "ssh-q";
      const who = (ev.user ? ev.user + "@" : "") + (ev.host || "");
      q.textContent = ev.kind === "hostkey" ? "New host" + (ev.address && ev.address !== ev.host ? " " + ev.address : "") + ". Trust it only if this key is right."
        : ev.kind === "sudo" ? "sudo password for " + who : "Password for " + who;
      card.appendChild(q);
      ovTag(card, "SSH " + (ev.kind === "hostkey" ? "host key" : "password"), q.textContent);
      if (ev.kind === "hostkey" || (ev.kind === "sudo" && ev.command)) {
        // A host key: the strongest fingerprint ("256 SHA256:x addr (ED25519)" -> type + hash); the rest on hover.
        const fps = (Array.isArray(ev.fingerprints) ? ev.fingerprints : []).map((f) => {
          const m = /(SHA256:\S+).*\((\w+)\)\s*$/.exec(String(f)); return m ? [m[2], m[1]] : ["", String(f)];
        });
        const pre = document.createElement("pre");
        pre.className = "wrap ssh-fp";
        if (ev.kind === "hostkey" && fps.length) {
          const t = document.createElement("span"); t.className = "ssh-kt"; t.textContent = fps[0][0];
          pre.append(t, document.createTextNode(fps[0][1]));
          if (fps.length > 1) pre.dataset.tip = fps.slice(1).map((x) => x[0] + " " + x[1]).join("\n");
        } else pre.textContent = ev.kind === "hostkey" ? "(no key)" : "$ " + ev.command;
        card.appendChild(pre);
      }
      const actions = document.createElement("div");
      actions.className = "card-actions";
      let input = null;
      const resolve = (approved) => {
        const m = { type: "approval", id: ev.id, approved };
        if (approved && input) m.secret = input.value;
        if (input) input.value = "";
        card.remove();
        personAnswered();
        vscode.postMessage(m);
      };
      if (ev.kind === "hostkey") {
        const trust = document.createElement("button");
        trust.className = "primary"; trust.textContent = "Trust";
        trust.dataset.tip = "Save this key for " + (ev.host || "host");
        trust.onclick = () => resolve(true);
        actions.append(trust);
      } else {
        const row = document.createElement("div");
        row.className = "ssh-pw";
        input = document.createElement("input");
        input.type = "password"; input.autocomplete = "off"; input.spellcheck = false;
        input.setAttribute("aria-label", q.textContent);
        const go = document.createElement("button");
        go.className = "icon-btn ssh-go";
        go.dataset.tip = "Send once, never saved";
        go.setAttribute("aria-label", "Send password");
        go.innerHTML = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8h9.5M8.5 4l4 4-4 4"/></svg>';
        go.onclick = () => { if (input.value) resolve(true); };
        input.onkeydown = (e) => { if (e.key === "Enter" && input.value) { e.preventDefault(); resolve(true); } };
        row.append(input, go);
        card.appendChild(row);
      }
      const no = document.createElement("button");
      no.className = "outline"; no.textContent = "Decline";
      no.onclick = () => resolve(false);
      actions.append(no);
      card.appendChild(actions);
      log.appendChild(card);
      scroll();
      if (input) setTimeout(() => input.focus(), 0);
    } else if (ev.type === "approve_access") {
      waitingOnPerson();
      finishWork();
      clearWelcome();
      const card = document.createElement("div");
      card.className = "card";
      const lab = document.createElement("div");
      lab.className = "cmd-label";
      lab.textContent = ev.kind === "credentials" ? "Credentials" : ev.kind === "env" ? "Secrets file" : "Outside the project";
      card.appendChild(lab);
      const q = document.createElement("div");
      q.textContent = String(ev.question || "Allow access?");
      card.appendChild(q);
      ovTag(card, lab.textContent, q.textContent);
      const actions = document.createElement("div");
      actions.className = "card-actions";
      const choices = Array.isArray(ev.choices) ? ev.choices : ["once"];
      const labels = { once: "Once", always: "Always" };
      const titles = {
        once: "Allow this access once",
        always: ev.kind === "env" ? "Always allow .env files here" : "Always allow this folder",
      };
      const resolve = (choice) => {
        card.remove();
        personAnswered();
        vscode.postMessage({ type: "approval", id: ev.id, approved: choice !== "no", choice });
      };
      choices.forEach((c, i) => {
        const b = document.createElement("button");
        b.className = i === 0 ? "primary" : "outline";
        b.textContent = labels[c] || c;
        if (titles[c]) b.dataset.tip = titles[c];
        b.onclick = () => resolve(c);
        actions.appendChild(b);
      });
      const no = document.createElement("button");
      no.className = "outline"; no.textContent = "Decline";
      no.onclick = () => resolve("no");
      actions.appendChild(no);
      card.appendChild(actions);
      log.appendChild(card);
      scroll();
    } else if (ev.type === "ask") {
      waitingOnPerson();
      finishWork();
      clearWelcome();
      const card = document.createElement("div");
      card.className = "card ask-card";
      const lbl = document.createElement("div");
      lbl.className = "ask-label";
      lbl.textContent = "Question";
      const q = document.createElement("div");
      q.className = "ask-q";
      q.innerHTML = renderMarkdown(String(ev.question || ""), false);
      const row = document.createElement("div");
      row.className = "card-actions";
      const ans = document.createElement("input");
      ans.className = "ask-input";
      ans.placeholder = "Type your reply and press Enter...";
      const btn = document.createElement("button");
      btn.className = "ask-reply-btn"; btn.textContent = "Reply";
      const submit = () => {
        const val = ans.value.trim();
        row.innerHTML = '<span style="font-size:11px;color:var(--m-teal);">&#10003; Replied: ' + escHtml(val || "(empty)") + '</span>';
        resetAssistant();
        personAnswered();
        vscode.postMessage({ type: "answer", id: ev.id, text: val });
      };
      btn.onclick = submit;
      ans.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); submit(); } };
      row.append(ans, btn);
      card.append(lbl, q, row);
      ovTag(card, "Question", q.textContent);
      log.appendChild(card);
      scroll();
      ans.focus();
    }
  });
  document.body.classList.remove("boot");
  // A hidden box can't take the focus, and VS Code hides the page while it loads: again once it is drawn or focused.
  requestAnimationFrame(focusFirst);
  window.addEventListener("focus", focusFirst);
  vscode.postMessage({ type: "webview_ready" });
