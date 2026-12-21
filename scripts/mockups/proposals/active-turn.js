// Proposal mockup (scripts/mockups/proposals/active-turn.json):
// Unified Active Turn Card (issue 570 + issue 530 + issue 529) drawn over the real panel. Not part of the extension.
(() => {
  const log = document.getElementById("log");
  if (!log) return;

  const CHECK_SVG =
    '<svg class="tc-check" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8.5 6.2 11.5 13 4.5"/></svg>';
  const SPLIT_SVG =
    '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2" y="2.5" width="12" height="11" rx="1.6"/><path d="M9.5 2.5v11"/></svg>';
  const WORM_HTML =
    '<span class="wc-worm" aria-hidden="true"><i class="s1"></i><i class="s2"></i><i class="s3"></i><i class="s4"></i><i class="s5"></i><i class="wc-worm-head"></i></span>';

  const AUTO_STEPS = ["Look at the code", "Make the changes", "Run checks", "Report back"];
  const READ_STEPS = ["Find the relevant files", "Read them", "Write the answer"];
  const READ_ASK =
    /^\s*(?:\/explain\b|summari[sz]e|explain|describe|what\b|what's|why\b|how (?:does|do|is|are|can|would)|where\b|which\b|who\b|list\b|show me|tell me|give me an? (?:overview|summary)|walk me through|review|find\b|look at|check (?:what|how|whether|if)|is there|are there|does\b|do we|can you (?:explain|summari[sz]e|tell|describe|find|show))/i;
  const CHANGE_WORDS =
    /\b(?:fix|add|change|edit|write|create|implement|refactor|rename|remove|delete|update|make|bump|install|commit|push|merge|apply|replace|move|convert|generate|set up|run)\b/i;

  const PROGRESSIVE_VERB = {
    read_file: "Reading",
    remote_read: "Reading",
    outline: "Outlining",
    list_files: "Listing",
    search: "Searching",
    write_file: "Editing",
    append_file: "Editing",
    replace_in_file: "Editing",
    replace_lines: "Editing",
    remote_write: "Editing",
    run_command: "Running",
    remote_exec: "Running",
    review: "Reviewing",
    ask_specialist: "Asking",
    submit_plan: "Planning",
  };

  const EDIT_TOOLS = /^(?:write_file|append_file|replace_in_file|replace_lines|remote_write)$/;
  const CHECK_TOOLS = /^(?:run_command|review|remote_exec)$/;
  const READ_TOOLS = /^(?:read_file|remote_read|outline)$/;

  let vsc = null;
  const postToHost = (msg) => {
    try {
      if (!vsc && typeof window.acquireVsCodeApi === "function") vsc = window.acquireVsCodeApi();
      if (vsc && typeof vsc.postMessage === "function") vsc.postMessage(msg);
    } catch {}
  };

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }

  function firstLine(t) {
    return (String(t || "").split("\n").map((x) => x.trim()).find(Boolean) || "").slice(0, 120);
  }

  function fmtElapsed(sec) {
    if (sec < 60) return sec + "s";
    if (sec < 3600) return Math.floor(sec / 60) + "m " + String(sec % 60).padStart(2, "0") + "s";
    return Math.floor(sec / 3600) + "h " + String(Math.floor(sec / 60) % 60).padStart(2, "0") + "m";
  }

  function since(ts) {
    return fmtElapsed(Math.max(1, Math.round((Date.now() - ts) / 1000)));
  }

  function callsText(n) {
    return n + (n === 1 ? " call" : " calls");
  }

  function renderCodePills(container, rawText) {
    const str = String(rawText || "");
    if (container.dataset.raw === str) return;
    container.dataset.raw = str;
    container.textContent = "";
    const parts = str.split(/`([^`]+)`/g);
    for (let i = 0; i < parts.length; i++) {
      if (!parts[i]) continue;
      if (i % 2 === 1) {
        const c = document.createElement("code");
        c.textContent = parts[i];
        container.appendChild(c);
      } else {
        container.appendChild(document.createTextNode(parts[i]));
      }
    }
  }

  function setUserReaction(userEl, emoji, tip) {
    if (!userEl || !userEl.isConnected) return;
    let pill = userEl.querySelector(":scope > .msg-react");
    if (!pill) {
      pill = document.createElement("span");
      pill.className = "msg-react";
      pill.setAttribute("role", "img");
      pill.tabIndex = 0;
      userEl.appendChild(pill);
      userEl.classList.add("reacted");
    }
    if (pill.textContent !== emoji) pill.textContent = emoji;
    if (pill.dataset.tip !== tip) {
      pill.dataset.tip = tip;
      pill.setAttribute("aria-label", tip);
    }
  }

  function findPrecedingUser(node) {
    let cur = node && node.closest ? node.closest(".msg.assistant") : null;
    while (cur) {
      cur = cur.previousElementSibling;
      if (cur && cur.matches && cur.matches(".msg.user")) return cur;
    }
    const all = log.querySelectorAll(".msg.user");
    return all.length ? all[all.length - 1] : null;
  }

  function readOnlyAsk(text) {
    if (document.body.classList.contains("m-ask")) return true;
    const t = firstLine(text);
    return READ_ASK.test(t) && !CHANGE_WORDS.test(t.replace(/^\s*\S+/, ""));
  }

  // Tracked jobs keyed by numeric job id matching panel.js's .wchip[data-job]
  const tracked = new Map();
  let curTracked = null;
  let lastCpTracked = null;

  function computeSteps(j) {
    const fin = j.status !== "working" && j.status !== "needs";
    if (j.steps.length) {
      return j.steps.map((text, i) => ({
        key: "cl-" + i,
        text,
        state:
          i < j.done
            ? "done"
            : i === j.done && !fin
              ? "cur"
              : i === j.done && fin
                ? j.status === "done"
                  ? "done"
                  : "stopped"
                : j.status === "done"
                  ? "done"
                  : "todo",
      }));
    }
    const f = j.flags;
    if (j.kind === "read" && !f.edit) {
      const cur = [true, f.read, f.report].lastIndexOf(true);
      return READ_STEPS.map((text, i) => {
        let state = i < cur ? "done" : i === cur ? "cur" : "todo";
        if (fin) state = j.status === "done" || i < cur ? "done" : i === cur ? "stopped" : "todo";
        return { key: "rd-" + i, text, state };
      });
    }
    // Causal phase ordering (issue 529): check only marks reached AFTER edit has occurred,
    // so an exploratory pre-edit command never marks "Make the changes" as skipped.
    const reached = [true, f.edit, f.edit && f.checkAfterEdit, fin || f.report];
    const cur = reached.lastIndexOf(true);
    return AUTO_STEPS.map((text, i) => {
      let state;
      if (!fin) {
        state = i < cur ? "done" : i === cur ? "cur" : "todo";
      } else {
        if (i === 3) state = j.status === "done" ? "done" : "stopped";
        else if (i === 0 || (i === 1 && f.edit) || (i === 2 && f.checkAfterEdit)) state = "done";
        else state = "skip";
      }
      return { key: "au-" + i, text, state };
    });
  }

  function createCard(j) {
    const card = el("div", "turn-card is-live");
    card.dataset.job = String(j.id);

    const line1 = el("div", "tc-line1");
    const glyph = el("span", "tc-glyph");
    const headBtn = el("button", "tc-head-btn");
    headBtn.type = "button";
    const titleSpan = el("span", "wc-title");
    const doneMeta = el("span", "tc-done-meta");
    const doneCaret = el("span", "tc-done-caret");
    headBtn.append(titleSpan, doneMeta, doneCaret);

    const right = el("span", "tc-right");
    const liveMeta = el("span", "tc-live-meta");
    const chevBtn = el("button", "tc-chev-btn");
    chevBtn.type = "button";
    chevBtn.setAttribute("aria-expanded", "false");
    const splitBtn = el("button", "tc-split-btn");
    splitBtn.type = "button";
    splitBtn.innerHTML = SPLIT_SVG;
    splitBtn.dataset.tip = "Open transcript";
    splitBtn.setAttribute("aria-label", "Open transcript");
    right.append(liveMeta, chevBtn, splitBtn);
    line1.append(glyph, headBtn, right);

    const line2 = el("div", "tc-line2");
    const bcVerb = el("span", "tc-bc-verb");
    const bcTarget = el("code", "tc-bc-target");
    line2.append(bcVerb, bcTarget);

    const drawer = el("div", "tc-drawer");
    const stepsSec = el("div", "tc-sec-steps");
    const stepsHead = el("div", "tc-sec-head");
    const stepsLabel = el("span", "tc-sec-label");
    const stepsCount = el("span", "tc-sec-count");
    stepsHead.append(stepsLabel, stepsCount);
    const stepsList = el("div", "tc-steps");
    stepsSec.append(stepsHead, stepsList);

    const cpsSec = el("div", "tc-sec-cps");
    const cpsHead = el("div", "tc-sec-head");
    const cpsLabel = el("span", "tc-sec-label", "Checkpoints");
    const branchBadge = el("span", "tc-branch");
    branchBadge.dataset.tip = "Worktree branch";
    cpsHead.append(cpsLabel, branchBadge);
    const cpsList = el("div", "tc-cps");
    cpsSec.append(cpsHead, cpsList);

    drawer.append(stepsSec, cpsSec);
    card.append(line1, line2, drawer);

    const ensureCardVisible = () => {
      if (!j.expanded || !j.ui || !j.ui.card) return;
      const cr = j.ui.card.getBoundingClientRect();
      const lr = log.getBoundingClientRect();
      if (cr.bottom > lr.bottom - 4) {
        log.scrollTop += Math.ceil(cr.bottom - lr.bottom + 8);
      }
    };

    const toggleDrawer = (e) => {
      if (e) e.stopPropagation();
      j.expanded = !j.expanded;
      renderCard(j);
      if (j.expanded) ensureCardVisible();
    };

    const openTranscript = (e) => {
      if (e) e.stopPropagation();
      const origTitle = j.origChip && j.origChip.querySelector(".wc-title");
      if (origTitle) origTitle.click();
    };

    chevBtn.onclick = toggleDrawer;
    splitBtn.onclick = openTranscript;
    headBtn.onclick = (e) => {
      if (j.status === "working" || j.status === "needs") toggleDrawer(e);
      else toggleDrawer(e);
    };

    j.ui = {
      card,
      glyph,
      headBtn,
      titleSpan,
      doneMeta,
      doneCaret,
      liveMeta,
      chevBtn,
      splitBtn,
      line2,
      bcVerb,
      bcTarget,
      stepsLabel,
      stepsCount,
      stepsList,
      cpsSec,
      branchBadge,
      cpsList,
      glyphMode: "",
    };
    return card;
  }

  function renderGlyph(j) {
    const u = j.ui;
    const mode = j.status;
    if (u.glyphMode === mode) return;
    u.glyphMode = mode;
    if (mode === "working") {
      u.glyph.innerHTML = WORM_HTML;
    } else if (mode === "done") {
      u.glyph.innerHTML = CHECK_SVG;
    } else if (mode === "needs") {
      u.glyph.innerHTML = '<span class="tc-needs-dot" aria-hidden="true"></span>';
    } else if (mode === "stopped") {
      u.glyph.innerHTML = '<span class="tc-stopped-sq" aria-hidden="true"></span>';
    } else {
      u.glyph.innerHTML = '<span class="tc-failed-bang" aria-hidden="true">!</span>';
    }
  }

  function renderBreadcrumb(j) {
    const u = j.ui;
    let verb = "Thinking";
    let target = "";
    if (j.status === "needs") {
      verb = "Waiting for you";
    } else if (j.nowVerb) {
      verb = j.nowVerb;
      target = j.nowTarget || "";
    }
    if (u.bcVerb.textContent !== verb) u.bcVerb.textContent = verb;
    u.bcVerb.classList.toggle("solo", !target);
    if (u.bcTarget.textContent !== target) u.bcTarget.textContent = target;
  }

  // Reconcile step rows IN PLACE by dataset.key so .wp-step.cur .wp-ic never resets its spin (issue 529).
  function reconcileSteps(j, steps, live) {
    const u = j.ui;
    const done = steps.filter((s) => s.state === "done" || s.state === "skip").length;
    const labelText = j.steps.length ? "Steps" : "Progress";
    const countText = done + "/" + steps.length;
    if (u.stepsLabel.textContent !== labelText) u.stepsLabel.textContent = labelText;
    if (u.stepsCount.textContent !== countText) u.stepsCount.textContent = countText;

    const existing = new Map();
    for (const child of Array.from(u.stepsList.children)) {
      if (child.dataset.key) existing.set(child.dataset.key, child);
    }

    const keep = new Set();
    steps.forEach((s, idx) => {
      keep.add(s.key);
      let row = existing.get(s.key);
      if (!row) {
        row = el("div", "wp-step " + s.state);
        row.dataset.key = s.key;
        const ic = el("span", "wp-ic");
        const tx = el("span", "wp-tx");
        const sub = el("span", "wp-sub");
        row.append(ic, tx, sub);
      } else {
        const wantCls = "wp-step " + s.state;
        if (row.className !== wantCls) row.className = wantCls;
      }
      const tx = row.children[1];
      const sub = row.children[2];
      renderCodePills(tx, s.text);
      const subText =
        live && s.state === "cur"
          ? j.steps.length
            ? callsText(j.stepTools || 0) + " · " + since(j.stepAt)
            : callsText(j.tools || 0) + " · " + since(j.start)
          : "";
      if (sub.textContent !== subText) sub.textContent = subText;

      const curAtIdx = u.stepsList.children[idx];
      if (curAtIdx !== row) u.stepsList.insertBefore(row, curAtIdx || null);
    });

    for (const [k, node] of existing) {
      if (!keep.has(k)) node.remove();
    }
  }

  function reconcileCheckpoints(j, live) {
    const u = j.ui;
    const cps = (j.cps || []).slice(-6);
    u.cpsSec.classList.toggle("has", cps.length > 0);
    if (!cps.length) return;

    const branchText = j.branch || "";
    if (u.branchBadge.textContent !== branchText) u.branchBadge.textContent = branchText;
    u.branchBadge.style.display = branchText ? "" : "none";

    const rows = (j.base ? [{ sha: j.base, label: "Before the worker started", n: "0", start: true }] : []).concat(
      cps.map((c) => ({ sha: c.sha, label: c.label, n: String(c.n), start: false }))
    );

    const existing = new Map();
    for (const child of Array.from(u.cpsList.children)) {
      if (child.dataset.key) existing.set(child.dataset.key, child);
    }

    const keep = new Set();
    rows.forEach((c, idx) => {
      const key = (c.start ? "base-" : "cp-") + c.sha + "-" + idx;
      keep.add(key);
      let row = existing.get(key);
      if (!row) {
        row = el("div", "wp-cp");
        row.dataset.key = key;
        const num = el("span", "wp-cpn", c.n);
        const tx = el("span", "wp-tx");
        row.append(num, tx);
      }
      const num = row.children[0];
      const tx = row.children[1];
      if (num.textContent !== c.n) num.textContent = c.n;
      renderCodePills(tx, c.label);

      const needUndo = idx < rows.length - 1;
      let btn = row.querySelector(":scope > .tc-undo");
      if (needUndo) {
        if (!btn) {
          btn = el("button", "tc-undo", "Undo to here");
          btn.type = "button";
          row.appendChild(btn);
        }
        btn.disabled = live;
        const tip = live ? "Stop the worker first" : "Restore files to this checkpoint";
        if (btn.dataset.tip !== tip) {
          btn.dataset.tip = tip;
          btn.setAttribute("aria-label", tip);
        }
        btn.onclick = (e) => {
          e.stopPropagation();
          if (btn.disabled) return;
          postToHost({ type: "restore_checkpoint", sha: c.sha });
        };
      } else if (btn) {
        btn.remove();
      }

      const curAtIdx = u.cpsList.children[idx];
      if (curAtIdx !== row) u.cpsList.insertBefore(row, curAtIdx || null);
    });

    for (const [k, node] of existing) {
      if (!keep.has(k)) node.remove();
    }
  }

  function renderCard(j) {
    if (!j || !j.ui) return;
    const u = j.ui;
    const live = j.status === "working" || j.status === "needs";
    u.card.classList.toggle("is-live", live);
    u.card.classList.toggle("is-done", !live);
    u.card.classList.toggle("expanded", !!j.expanded);

    renderGlyph(j);
    renderCodePills(u.titleSpan, j.heading);

    const steps = computeSteps(j);
    const doneCount = steps.filter((s) => s.state === "done" || s.state === "skip").length;

    if (live) {
      u.doneMeta.style.display = "none";
      u.doneCaret.style.display = "none";
      u.liveMeta.style.display = "";
      u.chevBtn.style.display = "inline-flex";
      u.splitBtn.style.display = "none";

      const metaStr = (j.steps.length ? doneCount + "/" + steps.length + " · " : "") + since(j.start);
      if (u.liveMeta.textContent !== metaStr) u.liveMeta.textContent = metaStr;

      const chevGlyph = j.expanded ? "▴" : "▾";
      if (u.chevBtn.textContent !== chevGlyph) u.chevBtn.textContent = chevGlyph;
      const chevTip = j.expanded ? "Hide steps" : "Show steps";
      if (u.chevBtn.dataset.tip !== chevTip) {
        u.chevBtn.dataset.tip = chevTip;
        u.chevBtn.setAttribute("aria-label", chevTip);
      }
      u.chevBtn.setAttribute("aria-expanded", String(!!j.expanded));
      delete u.headBtn.dataset.tip;
      renderBreadcrumb(j);
    } else {
      u.liveMeta.style.display = "none";
      u.chevBtn.style.display = "none";
      u.splitBtn.style.display = "inline-flex";
      u.doneMeta.style.display = "";
      u.doneCaret.style.display = "";

      const dur = fmtElapsed(Math.max(1, Math.round(((j.end || Date.now()) - j.start) / 1000)));
      const parts = [dur];
      const nf = j.files.size;
      if (nf > 0) parts.push(nf + (nf === 1 ? " file" : " files"));
      const nc = (j.cps || []).length;
      if (nc > 0) parts.push(nc + (nc === 1 ? " checkpoint" : " checkpoints"));
      const summary = "· " + parts.join(" · ");
      if (u.doneMeta.textContent !== summary) u.doneMeta.textContent = summary;

      const caret = j.expanded ? "▾" : "▸";
      if (u.doneCaret.textContent !== caret) u.doneCaret.textContent = caret;
      const tip = j.expanded ? "Hide steps and checkpoints" : "Show steps and checkpoints";
      if (u.headBtn.dataset.tip !== tip) {
        u.headBtn.dataset.tip = tip;
        u.headBtn.setAttribute("aria-label", tip);
      }
      u.headBtn.setAttribute("aria-expanded", String(!!j.expanded));
    }

    if (j.expanded) {
      reconcileSteps(j, steps, live);
      reconcileCheckpoints(j, live);
    }
  }

  function statusFromChip(chip) {
    for (const s of ["working", "needs", "done", "stopped", "failed", "unfinished"]) {
      if (chip.classList.contains(s)) return s;
    }
    return "working";
  }

  function attachChip(chip) {
    const id = Number(chip.dataset.job || 0);
    if (!id) return;
    let j = tracked.get(id);
    if (!j) {
      const titleEl = chip.querySelector(".wc-title");
      const ask = findPrecedingUser(chip);
      j = {
        id,
        heading: titleEl ? titleEl.textContent : "Working",
        ask,
        status: statusFromChip(chip),
        steps: [],
        done: 0,
        flags: { edit: false, checkAfterEdit: false, read: false, report: false },
        kind: readOnlyAsk(ask ? ask.textContent : "") ? "read" : "change",
        start: Date.now(),
        end: 0,
        stepAt: Date.now(),
        tools: 0,
        stepTools: 0,
        files: new Set(),
        branch: "",
        base: "",
        cps: [],
        nowVerb: "Thinking",
        nowTarget: "",
        expanded: false,
        origChip: chip,
        ui: null,
      };
      tracked.set(id, j);
      curTracked = j;
      const card = createCard(j);
      chip.parentElement.insertBefore(card, chip.nextSibling);
      if (j.ask) setUserReaction(j.ask, "👍", "Working on it");
      renderCard(j);
    } else {
      const nextStatus = statusFromChip(chip);
      if (nextStatus !== j.status) {
        const wasLive = j.status === "working" || j.status === "needs";
        j.status = nextStatus;
        const isLive = nextStatus === "working" || nextStatus === "needs";
        if (wasLive && !isLive) {
          j.end = j.end || Date.now();
          j.expanded = false;
          if (curTracked === j) curTracked = null;
          if (j.ask) {
            if (nextStatus === "done") setUserReaction(j.ask, "✅", "Done");
            else if (nextStatus === "stopped") setUserReaction(j.ask, "✋", "Stopped");
          }
        }
        renderCard(j);
      }
    }
  }

  function scanChips() {
    log.querySelectorAll(".wchips > .wchip[data-job]").forEach(attachChip);
  }

  new MutationObserver(() => scanChips()).observe(log, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ["class"],
  });

  // Listen to real agent events so Line 2 breadcrumb, steps, causal phases, files, and checkpoints stay exact.
  window.addEventListener("message", ({ data: ev }) => {
    if (!ev || typeof ev !== "object") return;
    // Allow panel.js's message listener (registered earlier) to create .wchip first
    scanChips();
    if (ev.type === "job_start") {
      if (curTracked && ev.title) {
        curTracked.heading = String(ev.title);
        renderCard(curTracked);
      }
      return;
    }
    const j = curTracked;
    if (ev.type === "tool_start" && j) {
      const name = String(ev.name || "");
      const detail = firstLine(ev.detail || "");
      if (EDIT_TOOLS.test(name)) {
        j.flags.edit = true;
        if (detail) j.files.add(detail);
      }
      if (CHECK_TOOLS.test(name) && j.flags.edit) {
        j.flags.checkAfterEdit = true;
      }
      if (READ_TOOLS.test(name)) {
        j.flags.read = true;
      }
      if (name !== "checklist") {
        j.nowVerb = PROGRESSIVE_VERB[name] || name.replace(/_/g, " ");
        j.nowTarget = detail.slice(0, 60);
        j.tools += 1;
        j.stepTools += 1;
        j.flags.report = false;
      }
      renderCard(j);
    } else if (ev.type === "say" && j) {
      if (j.tools && String(ev.text || "").trim() && !j.flags.report) {
        j.flags.report = true;
        j.nowVerb = "Writing the report";
        j.nowTarget = "";
        renderCard(j);
      }
    } else if ((ev.type === "checklist" || ev.type === "plan") && j) {
      if (Array.isArray(ev.steps) && ev.steps.length) {
        j.steps = ev.steps.map((x) => String(x)).slice(0, 12);
      }
      const done = Math.max(0, Number(ev.done) || 0);
      if (done !== j.done) {
        j.stepAt = Date.now();
        j.stepTools = 0;
      }
      j.done = done;
      renderCard(j);
    } else if (ev.type === "worktree") {
      const tgt = curTracked || lastCpTracked;
      if (tgt) {
        tgt.branch = String(ev.branch || "");
        tgt.base = String(ev.base || "");
        lastCpTracked = tgt;
        renderCard(tgt);
      }
    } else if (ev.type === "checkpoint") {
      const tgt = curTracked || lastCpTracked;
      if (tgt) {
        tgt.cps.push({
          sha: String(ev.sha || ""),
          label: String(ev.label || ""),
          n: Number(ev.n) || tgt.cps.length + 1,
        });
        if (ev.branch) tgt.branch = String(ev.branch);
        lastCpTracked = tgt;
        renderCard(tgt);
      }
    }
  });

  // 1s tick for elapsed time and current-step timer (reconciles in place without resetting spinner)
  setInterval(() => {
    if (!curTracked) return;
    if (curTracked.status === "working" || curTracked.status === "needs") {
      renderCard(curTracked);
    }
  }, 1000);

  // Small proposal helper hook for deterministic uicheck steps
  const scrollCardIntoView = (j) => {
    if (!j || !j.expanded || !j.ui || !j.ui.card) return;
    const cr = j.ui.card.getBoundingClientRect();
    const lr = log.getBoundingClientRect();
    if (cr.bottom > lr.bottom - 4) {
      log.scrollTop += Math.ceil(cr.bottom - lr.bottom + 8);
    }
  };
  window.__activeTurn = {
    toggle(index) {
      const list = Array.from(tracked.values());
      const j = list[index || 0];
      if (!j) return false;
      j.expanded = !j.expanded;
      renderCard(j);
      scrollCardIntoView(j);
      return j.expanded;
    },
    setExpanded(index, on) {
      const list = Array.from(tracked.values());
      const j = list[index || 0];
      if (!j) return false;
      j.expanded = !!on;
      renderCard(j);
      scrollCardIntoView(j);
      return j.expanded;
    },
  };

  scanChips();
})();
