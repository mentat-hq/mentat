"use strict";
// Proposal mockup (scripts/mockups/proposals/worker-unified.json):
// Split Worker Transcript Pane = Main Chat (issue 301). Not part of the extension.
(() => {
  const workerView = document.getElementById("workerView");
  const mainLog = document.getElementById("log");
  const mainComposer = document.getElementById("composerCard");
  if (!workerView || !mainLog) return;

  const MODE_CLASSES = ["plan-mode", "edit-mode", "auto-mode", "worm-mode", "ghost"];
  const openThoughts = new Set();
  let lastJobKey = "";
  let lastLogSig = "";
  let syncing = false;
  let rafId = 0;

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }

  function cleanUserBubbleText(bubble) {
    if (!bubble) return "";
    const clone = bubble.cloneNode(true);
    for (const extra of clone.querySelectorAll(".msg-edit, .msg-react")) extra.remove();
    return (clone.textContent || "").replace(/\s+/g, " ").trim();
  }

  function findTaskPrompt(wkRoot) {
    const viewing = mainLog.querySelector(".wchip.viewing");
    if (viewing) {
      let cur = viewing.closest(".msg.assistant");
      while (cur) {
        cur = cur.previousElementSibling;
        if (cur && cur.matches && cur.matches(".msg.user")) {
          const t = cleanUserBubbleText(cur);
          if (t) return t;
        }
      }
    }
    const users = mainLog.querySelectorAll(".msg.user");
    if (users.length) {
      const t = cleanUserBubbleText(users[users.length - 1]);
      if (t) return t;
    }
    const title = wkRoot.querySelector(".wk-title");
    return title ? (title.textContent || "").trim() : "";
  }

  function wormSvgClone() {
    const btn = document.getElementById("wormModeBtn");
    const svg = btn && btn.querySelector("svg");
    return svg ? svg.cloneNode(true) : null;
  }

  function syncChrome(wkRoot) {
    // 2. Essential header tooltips (max 6 words, no trailing period)
    const popBtn = wkRoot.querySelector(".wk-pop");
    if (popBtn) {
      if (popBtn.dataset.tip !== "Open in editor") popBtn.dataset.tip = "Open in editor";
      if (popBtn.getAttribute("aria-label") !== "Open in editor") popBtn.setAttribute("aria-label", "Open in editor");
    }
    const closeBtn = wkRoot.querySelector(".wk-close");
    if (closeBtn) {
      if (closeBtn.dataset.tip !== "Close worker view") closeBtn.dataset.tip = "Close worker view";
      if (closeBtn.getAttribute("aria-label") !== "Close worker view") closeBtn.setAttribute("aria-label", "Close worker view");
    }

    // 3. Progress strip tooltip
    const progBtn = wkRoot.querySelector(".wk-prog");
    if (progBtn) {
      const tip = wkRoot.classList.contains("prog-open") ? "Hide steps" : "Show all steps";
      if (progBtn.dataset.tip !== tip) progBtn.dataset.tip = tip;
    }

    // 8. Deduplicate live status line when split pane is showing the active worker
    const wkLive = wkRoot.querySelector(":scope > .live-status");
    const dedup = document.body.classList.contains("wv-open") && !!wkLive && wkLive.classList.contains("on");
    if (document.body.classList.contains("wv-live-dedup") !== dedup) {
      document.body.classList.toggle("wv-live-dedup", dedup);
    }

    // 9. Identical .composer-card chrome
    const wkCard = wkRoot.querySelector(".composer-card");
    if (wkCard && mainComposer) {
      for (const cls of MODE_CLASSES) {
        const has = mainComposer.classList.contains(cls);
        if (wkCard.classList.contains(cls) !== has) wkCard.classList.toggle(cls, has);
      }
    }
    const wkInput = wkRoot.querySelector(".wk-input");
    const wkSend = wkRoot.querySelector(".wk-send");
    if (wkInput) {
      if (wkInput.rows !== 2) wkInput.rows = 2;
      const wantPh = wkInput.disabled ? "Worker finished — continue in chat" : "Steer this worker...";
      if (wkInput.placeholder !== wantPh) wkInput.placeholder = wantPh;
    }
    if (wkSend && wkInput) {
      const wantTip = wkInput.disabled ? "Worker finished" : "Applies at next step";
      if (wkSend.dataset.tip !== wantTip) wkSend.dataset.tip = wantTip;
    }
  }

  function extractToolRow(st) {
    const ic = st.querySelector(".ic");
    const verb = st.querySelector(".v");
    const tg = st.querySelector(".tg");
    const dur = st.querySelector(".d");
    const isCur = st.classList.contains("cur");
    let status = "ok";
    if (isCur || (ic && ic.classList.contains("live"))) status = "live";
    else if (ic && ic.classList.contains("bad")) status = "bad";
    else if (ic && ic.classList.contains("dim")) status = "dim";
    const tailEl = st.nextElementSibling && st.nextElementSibling.classList.contains("tail") ? st.nextElementSibling : null;
    const tailLines = tailEl ? Array.from(tailEl.querySelectorAll(".tl")).map((x) => x.textContent || "") : [];
    return {
      status,
      verb: verb ? (verb.textContent || "").trim() : "",
      target: tg ? (tg.textContent || "").trim() : "",
      targetTip: (tg && tg.dataset.tip) || "",
      dur: dur ? (dur.textContent || "").trim() : "",
      durTip: (dur && dur.dataset.tip) || "",
      rowTip: st.dataset.tip || "",
      isCur,
      tailLines,
    };
  }

  function buildTraceEl(group, traceIdx) {
    const wrap = el("div", "wk-trace");
    wrap.dataset.wu = "1";
    wrap.dataset.traceIdx = String(traceIdx);

    if (group.thoughts.length) {
      const combined = group.thoughts.join("\n\n").trim();
      const isOpen = openThoughts.has(traceIdx);
      const box = el("div", "wk-trace-think" + (isOpen ? " open" : ""));
      const btn = el("button", "");
      btn.type = "button";
      btn.setAttribute("aria-expanded", String(isOpen));
      btn.dataset.tip = isOpen ? "Hide worker thought" : "Show worker thought";
      btn.append(
        el("span", "wk-tt-label", "Thought"),
        el("span", "wk-tt-chev", "▸")
      );
      const pre = el("pre", "", combined);
      btn.onclick = (e) => {
        e.stopPropagation();
        const nowOpen = !box.classList.contains("open");
        if (nowOpen) openThoughts.add(traceIdx);
        else openThoughts.delete(traceIdx);
        box.classList.toggle("open", nowOpen);
        btn.setAttribute("aria-expanded", String(nowOpen));
        btn.dataset.tip = nowOpen ? "Hide worker thought" : "Show worker thought";
      };
      box.append(btn, pre);
      wrap.appendChild(box);
    }

    for (const r of group.tools) {
      const row = el("div", "wk-trow" + (r.isCur ? " cur" : ""));
      const glyph = r.status === "live" ? "●" : r.status === "bad" ? "✕" : r.status === "dim" ? "–" : "✓";
      const ic = el("span", "wk-tic " + r.status, glyph);
      const v = el("span", "wk-tverb", r.verb);
      const pill = el("code", "wk-tpill", r.target);
      if (r.targetTip) pill.dataset.tip = r.targetTip;
      const d = el("span", "wk-tdur", r.dur);
      if (r.durTip) d.dataset.tip = r.durTip;
      if (r.rowTip) row.dataset.tip = r.rowTip;
      row.append(ic, v, pill, d);
      wrap.appendChild(row);

      if (r.tailLines.length) {
        const tail = el("div", "wk-ttail");
        for (const line of r.tailLines) {
          const tl = el("div", "wk-ttl", line);
          tl.dataset.tip = line;
          tail.appendChild(tl);
        }
        wrap.appendChild(tail);
      }
    }

    return wrap;
  }

  function buildModeNoteEl(text) {
    const isWorm = /^Shai-Hulud\b/i.test(text);
    const n = el("div", "mode-note" + (isWorm ? " worm" : ""));
    n.dataset.wu = "1";
    n.setAttribute("role", "status");
    if (isWorm) {
      const svg = wormSvgClone();
      if (svg) n.appendChild(svg);
    }
    const span = el("span", "", text);
    n.appendChild(span);
    return n;
  }

  function syncLog(wkRoot) {
    const logEl = wkRoot.querySelector(".wk-log");
    if (!logEl) return;

    const titleEl = wkRoot.querySelector(".wk-title");
    const jobKey = (titleEl ? titleEl.textContent : "") + "|" + (mainLog.querySelector(".wchip.viewing")?.dataset.job || "");
    if (jobKey !== lastJobKey) {
      lastJobKey = jobKey;
      openThoughts.clear();
      lastLogSig = "";
    }

    const rawKids = Array.from(logEl.children).filter((c) => c.dataset.wu !== "1");
    const hasRealContent = rawKids.some((c) => !c.classList.contains("wk-empty"));
    if (!hasRealContent) return;

    const taskText = findTaskPrompt(wkRoot);

    // Collapse duplicate raw draft final report when worker.js appends a facts-formatted end report right after it.
    const isFinished = wkRoot.classList.contains("st-done") || wkRoot.classList.contains("st-stopped")
      || wkRoot.classList.contains("st-failed") || wkRoot.classList.contains("st-unfinished");
    const nonEmptyMsgs = [];
    for (const node of rawKids) {
      if (!node.classList.contains("msg")) continue;
      if (!(node.textContent || "").trim()) {
        node.classList.add("wu-hidden");
        continue;
      }
      if (node.classList.contains("assistant")) nonEmptyMsgs.push(node);
    }
    // If the worker ended and the last two non-empty raw elements (ignoring hidden wk-end) are adjacent .msg.assistant
    // nodes, hide the superseded draft so the worker pane matches main chat's single finalized report.
    if (isFinished && nonEmptyMsgs.length >= 2) {
      const lastMsg = nonEmptyMsgs[nonEmptyMsgs.length - 1];
      const prevMsg = nonEmptyMsgs[nonEmptyMsgs.length - 2];
      const idxPrev = rawKids.indexOf(prevMsg);
      const idxLast = rawKids.indexOf(lastMsg);
      const between = rawKids.slice(idxPrev + 1, idxLast).filter((n) => !n.classList.contains("wk-end") && !n.classList.contains("wu-hidden"));
      if (between.length === 0) {
        prevMsg.classList.add("wu-hidden");
      }
    }

    const placements = []; // { before: Node|null, items: [{ kind: 'trace'|'note', ... }] }
    let pendingItems = [];
    let curGroup = null;
    let firstRunSeen = false;

    const flushGroup = () => {
      if (curGroup && (curGroup.thoughts.length || curGroup.tools.length)) {
        pendingItems.push({ kind: "trace", group: curGroup });
      }
      curGroup = null;
    };
    const ensureGroup = () => {
      if (!curGroup) curGroup = { thoughts: [], tools: [] };
      return curGroup;
    };

    for (const node of rawKids) {
      if (node.classList.contains("wk-run") || node.classList.contains("wu-raw-run")) {
        if (!firstRunSeen) {
          firstRunSeen = true;
          // Hide redundant "run 1 · New request" and remove wk-run so the turn rail counts the task bubble once.
          if (node.classList.contains("wk-run")) node.classList.remove("wk-run");
          node.classList.add("wu-raw-run", "wu-hidden");
          continue;
        }
        flushGroup();
        if (pendingItems.length) {
          placements.push({ before: node, items: pendingItems });
          pendingItems = [];
        }
        continue;
      }

      if (node.classList.contains("wk-end")) {
        node.classList.add("wu-hidden");
        continue;
      }

      if (node.classList.contains("wk-think")) {
        node.classList.add("wu-hidden");
        const pre = node.querySelector("pre");
        const txt = pre ? (pre.textContent || "").trim() : "";
        if (txt) ensureGroup().thoughts.push(txt);
        continue;
      }

      if (node.classList.contains("wk-steps")) {
        node.classList.add("wu-hidden");
        for (const child of Array.from(node.children)) {
          if (!child.classList.contains("st")) continue;
          if (child.classList.contains("note")) {
            const tg = child.querySelector(".tg");
            const txt = tg ? (tg.textContent || "").trim() : "";
            if (txt) {
              flushGroup();
              pendingItems.push({ kind: "note", text: txt });
            }
          } else {
            ensureGroup().tools.push(extractToolRow(child));
          }
        }
        continue;
      }

      if (node.classList.contains("msg")) {
        if (node.classList.contains("wu-hidden") || !(node.textContent || "").trim()) continue;
        flushGroup();
        if (pendingItems.length) {
          placements.push({ before: node, items: pendingItems });
          pendingItems = [];
        }
      }
    }

    flushGroup();
    if (pendingItems.length) {
      placements.push({ before: null, items: pendingItems });
    }

    const sig = JSON.stringify({
      taskText,
      placements: placements.map((p) => p.items),
    });
    if (sig === lastLogSig) return;
    lastLogSig = sig;

    const wasAtBottom = logEl.scrollHeight - logEl.scrollTop - logEl.clientHeight < 40;

    // Remove previous projected nodes and rebuild in exact chronological order
    for (const old of Array.from(logEl.querySelectorAll(':scope > [data-wu="1"]'))) {
      old.remove();
    }

    // 4. Task prompt bubble at top of .wk-log
    if (taskText) {
      const taskBubble = el("div", "msg user wk-task", taskText);
      taskBubble.dataset.wu = "1";
      taskBubble.dataset.turn = taskText;
      logEl.insertBefore(taskBubble, logEl.firstChild);
    }

    let traceIdx = 0;
    for (const p of placements) {
      for (const item of p.items) {
        const rendered = item.kind === "trace" ? buildTraceEl(item.group, traceIdx++) : buildModeNoteEl(item.text);
        if (p.before && p.before.parentNode === logEl) {
          logEl.insertBefore(rendered, p.before);
        } else {
          logEl.appendChild(rendered);
        }
      }
    }

    if (wasAtBottom) {
      logEl.scrollTop = logEl.scrollHeight;
    }
  }

  let observers = [];

  function runSync() {
    if (syncing) return;
    const wkRoot = workerView.querySelector(".wk");
    if (!wkRoot) return;
    syncing = true;
    try {
      syncChrome(wkRoot);
      syncLog(wkRoot);
    } finally {
      syncing = false;
    }
  }

  function scheduleSync() {
    if (syncing || rafId) return;
    rafId = requestAnimationFrame(() => {
      rafId = 0;
      runSync();
    });
  }

  function init() {
    const obsBody = new MutationObserver(scheduleSync);
    obsBody.observe(document.body, { attributes: true, attributeFilter: ["class"] });
    observers.push(obsBody);

    if (mainComposer) {
      const obsComp = new MutationObserver(scheduleSync);
      obsComp.observe(mainComposer, { attributes: true, attributeFilter: ["class"] });
      observers.push(obsComp);
    }

    const obsWv = new MutationObserver(scheduleSync);
    obsWv.observe(workerView, {
      childList: true,
      subtree: true,
      attributes: true,
      characterData: true,
    });
    observers.push(obsWv);

    runSync();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
  } else {
    init();
  }
})();
