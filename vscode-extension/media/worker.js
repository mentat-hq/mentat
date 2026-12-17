"use strict";
// Worker transcript beside the chat (split view). The chat panel keeps every worker event on its job and sends
// { type: "load", job: { meta, events } } when the person clicks a worker line, then { type: "event", job, meta, ev }
// as the worker goes on. Replies typed here go to the running worker as a steer message.
(function () {
  const vscode = acquireVsCodeApi();
  const { escHtml, renderMarkdown } = window.mentatMd;
  const $ = (id) => document.getElementById(id);
  const scrollBox = $("wkScroll"), logEl = $("wkLog"), checkEl = $("wkCheck");
  const titleEl = $("wkTitle"), statusEl = $("wkStatus"), timeEl = $("wkTime");
  const input = $("wkInput"), sendBtn = $("wkSend"), hint = $("wkHint");
  let meta = null, jobId = 0;
  let last = null;          // the last timeline item: { kind: "say" | "steps" | "think", el, ... }
  let cur = null;           // the open step row
  let lastEnd = 0;          // when the last step ended (or the run started), for step times that include thinking
  const STEP_VERB = { run_command: "Run", read_file: "Read", list_files: "List", search: "Search", outline: "Outline",
    write_file: "Write", append_file: "Append", replace_in_file: "Edit", replace_lines: "Edit", ask_specialist: "Ask",
    review: "Review", submit_plan: "Plan", remote_read: "Read", remote_write: "Write", remote_exec: "Run" };
  const STATUS = { working: "working", needs: "needs you", done: "done", stopped: "stopped", failed: "error", unfinished: "not finished" };
  const MARK = { ok: "✓", failed: "✗", "timed out": "✗", declined: "–", stopped: "■" };
  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
  function fmtElapsed(sec) { return sec < 60 ? sec + "s" : Math.floor(sec / 60) + "m " + String(sec % 60).padStart(2, "0") + "s"; }
  function fmtDur(ms) { const s = ms / 1000; return s < 10 ? s.toFixed(1) + "s" : fmtElapsed(Math.round(s)); }
  function kTok(n) { return n >= 1000 ? (n / 1000).toFixed(1) + "k" : String(n); }
  function runLabel(kind) {
    if (!kind || kind === "new") return "New request";
    if (kind === "restart") return "Restarted";
    if (kind === "retry") return "Fix retry";
    if (kind === "review") return "Final review";
    return String(kind).replace(/^step /, "Step ");
  }
  let stick = true;
  scrollBox.addEventListener("scroll", () => { stick = scrollBox.scrollHeight - scrollBox.scrollTop - scrollBox.clientHeight < 40; });
  function scroll() { if (stick) scrollBox.scrollTop = scrollBox.scrollHeight; }

  function renderMeta() {
    if (!meta) return;
    titleEl.textContent = meta.title || "Worker";
    titleEl.title = meta.title || "";
    document.title = meta.title || "Worker";
    statusEl.textContent = STATUS[meta.status] || meta.status || "";
    statusEl.className = "wk-status " + (meta.status || "");
    for (const c of Array.from(document.body.classList)) if (/^st-/.test(c)) document.body.classList.remove(c);
    document.body.classList.add("st-" + (meta.status || "none"));
    document.body.classList.toggle("closed", !(meta.status === "working" || meta.status === "needs"));
    const steps = Array.isArray(meta.steps) ? meta.steps : [];
    checkEl.innerHTML = "";
    if (steps.length) {
      const done = steps.filter((s) => s.state === "done").length;
      const head = el("div", "ck-head");
      head.append(el("span", "", meta.auto ? "Progress" : "Steps"), el("span", "", done + "/" + steps.length));
      checkEl.appendChild(head);
      for (const s of steps) {
        const row = el("div", "ck " + s.state);
        row.append(el("span", "ic"), el("span", "", s.text));
        row.title = s.text;
        checkEl.appendChild(row);
      }
    }
    const open = meta.status === "working" || meta.status === "needs";
    input.disabled = !open;
    input.placeholder = open ? "Reply to the worker..." : "This worker has finished. Continue in the chat.";
    hint.textContent = open ? (meta.status === "needs" ? "It is waiting on a card in the chat" : "Goes to this worker at its next step") : "";
    syncSend();
    tick();
  }
  function tick() {
    if (!meta) return;
    const end = meta.end || Date.now();
    timeEl.textContent = meta.start ? fmtElapsed(Math.max(1, Math.round((end - meta.start) / 1000))) : "";
    if (cur && !meta.end) cur.d.textContent = fmtElapsed(Math.max(0, Math.round((Date.now() - cur.start) / 1000)));
  }
  setInterval(tick, 1000);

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
    cur.d.title = "thinking " + fmtDur(cur.think) + " + " + cur.verb + " " + fmtDur(ran);
    if (detail && status !== "ok") cur.row.title = detail;
    if (cur.tail) cur.tail.remove();
    cur = null;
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
      if (ev.title) r.title = ev.title;
      logEl.appendChild(r);
      last = null;
    } else if (t === "say") {
      if (!last || last.kind !== "say") {
        const m = el("div", "msg assistant");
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
      last.b.textContent = "Thinking · " + kTok(Math.max(1, Math.round(last.raw.length / 4))) + " tok";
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
      tg.title = String(ev.detail || "");
      const d = el("span", "d", "");
      row.append(ic, verb, tg, d);
      box.el.appendChild(row);
      let tail = null;
      if (name === "run_command" || name === "remote_exec") { tail = el("div", "tail"); box.el.appendChild(tail); }
      // #138: the model's thinking before a step counts toward it (reads take ~0s, so tool time alone was "0.0s").
      cur = { row, ic, d, tail, verb: verb.textContent, start: at, think: at && lastEnd ? Math.max(0, at - lastEnd) : 0, out: [] };
    } else if (t === "tool_end") {
      if (String(ev.name || "") === "checklist") return;
      closeStep(String(ev.status || "ok"), String(ev.detail || ""), at);
    } else if (t === "tool_output") {
      if (!cur || !cur.tail) return;
      cur.out.push(...String(ev.text || "").split("\n").filter((x) => x.trim()));
      if (cur.out.length > 3) cur.out = cur.out.slice(-3);
      cur.tail.textContent = cur.out.join("\n");
    } else if (t === "info") {
      const box = stepsBox();
      const row = el("div", "st note");
      row.append(el("span", "ic dim", "·"), el("span", "tg", String(ev.text || "")));
      row.title = String(ev.text || "");
      box.el.appendChild(row);
    } else if (t === "reply") {
      closeStep("ok", "", 0);
      const m = el("div", "msg user");
      m.append(el("span", "via", "you → worker"), document.createTextNode(String(ev.text || "")));
      logEl.appendChild(m);
      last = null;
    } else if (t === "end") {
      closeStep(ev.how === "Stopped" ? "stopped" : "ok", "", at);
      const text = String(ev.text || "").trim();
      // The report is usually the worker's last reply, already shown above; don't print it twice.
      const shown = Array.from(logEl.querySelectorAll(".msg.assistant")).some((m) => m._raw && m._raw.trim().endsWith(text));
      if (text && !shown) {
        const m = el("div", "msg assistant");
        m.innerHTML = renderMarkdown(text, false);
        logEl.appendChild(m);
      } else if (last && last.kind === "say") {
        last.el.innerHTML = renderMarkdown(last.raw, false);
      }
      const e = el("div", "wk-end " + (ev.how === "Done" ? "done" : "bad"));
      e.innerHTML = "<b>" + escHtml(String(ev.how || "Done")) + "</b>";
      logEl.appendChild(e);
      last = null;
    }
  }
  function load(job) {
    logEl.innerHTML = "";
    last = null; cur = null; lastEnd = 0; stick = true;
    meta = job.meta || null;
    jobId = meta ? meta.id : 0;
    for (const ev of job.events || []) apply(ev, false);
    if (!logEl.children.length) logEl.appendChild(el("div", "wk-empty", "The worker is starting..."));
    renderMeta();
    scrollBox.scrollTop = scrollBox.scrollHeight;
  }
  window.addEventListener("message", ({ data: m }) => {
    if (!m) return;
    if (m.type === "load" && m.job) load(m.job);
    else if (m.type === "event" && m.job === jobId) {
      if (m.ev) {
        const empty = logEl.querySelector(".wk-empty");
        if (empty) empty.remove();
        apply(m.ev, true);
      }
      if (m.meta) { meta = m.meta; renderMeta(); }
      scroll();
    }
  });

  function syncSend() { sendBtn.classList.toggle("ready", !input.disabled && !!input.value.trim()); }
  function send() {
    const text = input.value.trim();
    if (!text || input.disabled) return;
    vscode.postMessage({ type: "worker_reply", job: jobId, text });
    input.value = "";
    syncSend();
  }
  input.addEventListener("input", syncSend);
  input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
  sendBtn.onclick = send;
  // Test hook for scripts/uicheck (headless only).
  window.__worker = {
    state() {
      return { job: jobId, title: titleEl.textContent, status: statusEl.textContent, check: Array.from(checkEl.querySelectorAll(".ck")).map((r) => r.className.replace("ck ", "") + ":" + r.textContent),
        steps: Array.from(logEl.querySelectorAll(".st")).map((r) => r.textContent.replace(/\s+/g, " ").trim()),
        says: Array.from(logEl.querySelectorAll(".msg")).map((r) => r.textContent.replace(/\s+/g, " ").trim().slice(0, 200)),
        runs: Array.from(logEl.querySelectorAll(".wk-run")).map((r) => r.textContent), canReply: !input.disabled };
    },
    reply(text) { input.value = text; syncSend(); send(); },
  };
  vscode.postMessage({ type: "worker_ready" });
})();
