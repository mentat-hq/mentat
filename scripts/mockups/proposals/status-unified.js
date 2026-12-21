"use strict";
// Proposal mockup: Single Status Icon + Unified Overview Page (issue 293).
// Drawn over the real panel by uicheck inject. Not part of the extension.
(() => {
  const ovBtn = document.getElementById("ovBtn");
  const ovBtnN = document.getElementById("ovBtnN");
  const ovEl = document.getElementById("overview");
  const ovBody = document.getElementById("ovBody");
  const ovBack = document.getElementById("ovBack");
  const cxBack = document.getElementById("cxBack");
  const log = document.getElementById("log");
  if (!ovBtn || !ovBtnN || !ovEl || !ovBody || !log) return;

  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  const svg = (paths, sw) =>
    '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="' +
    (sw || 1.5) +
    '" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    paths +
    "</svg>";

  const ICON = {
    chev: '<path d="m4 6 4 4 4-4"/>',
    chevRight: '<path d="m6 3.5 4.5 4.5L6 12.5"/>',
    stack:
      '<path d="M8 2.2 2.2 5.2 8 8.2l5.8-3z"/><path d="m2.2 8 5.8 3 5.8-3"/><path d="m2.2 10.8 5.8 3 5.8-3"/>',
    chip:
      '<rect x="4.5" y="4.5" width="7" height="7" rx="1.2"/><rect x="6.5" y="6.5" width="3" height="3" rx="0.4" fill="currentColor" stroke="none"/>' +
      '<path d="M6.5 2v2.5M9.5 2v2.5M6.5 11.5V14M9.5 11.5V14M2 6.5h2.5M2 9.5h2.5M11.5 6.5H14M11.5 9.5H14"/>',
    term: '<rect x="1.5" y="2.5" width="13" height="11" rx="1.6"/><path d="M4.3 6.2 6.4 8l-2.1 1.8M8 10.2h3.6"/>',
    tmux: '<rect x="2" y="2.5" width="12" height="11" rx="1.5"/><path d="M8 2.5v11M8 8h6"/>',
    stop: '<rect x="4.5" y="4.5" width="7" height="7" rx="1.2" fill="currentColor" stroke="none"/>',
    x: '<path d="M4.5 4.5l7 7M11.5 4.5l-7 7"/>',
    inbox:
      '<path d="M2.5 9.5 4.2 3.5h7.6l1.7 6"/><path d="M2.5 9.5h3.2l.9 1.6h2.8l.9-1.6h3.2v3.5h-11z"/>',
  };

  const HOST_MODES = [
    ["normal", "Looks run, changes ask", '<circle cx="8" cy="8" r="6.3"/><path d="M5.3 8.2 7.2 10l3.5-3.8"/>'],
    [
      "read-only",
      "Read-only: changes refused",
      '<path d="M1.5 8s2.4-4.5 6.5-4.5S14.5 8 14.5 8s-2.4 4.5-6.5 4.5S1.5 8 1.5 8z"/><circle cx="8" cy="8" r="1.8"/>',
    ],
    ["ask", "Asks for everything", '<path d="M6 6.2a2 2 0 1 1 2.6 1.9c-.4.2-.6.6-.6 1V10M8 12.4h.01"/><circle cx="8" cy="8" r="6.3"/>'],
  ];

  const HW_TIERS = {
    cpu: { title: "CPU only", sub: "Slow, keep tasks short", tag: "local" },
    small: { title: "Small GPU", sub: "No second reviewer", tag: "local" },
  };

  const state = {
    hosts: [],
    sshActive: [],
    gpuOn: false,
    gpuSnap: null,
    context: null,
    hw: null,
    buildPill: "",
    waitOverride: null,
    cxFromOverview: false,
    shut: new Set(),
  };

  let syncingBtn = false;
  let syncingOv = false;
  let lastOvSig = "";
  let ovBtnObs = null;
  let ovBtnNObs = null;
  let ovBodyObs = null;

  const formatBadge = (n) => (n > 9 ? "9+" : n > 0 ? String(n) : "");

  const fmtK = (n) => (n >= 1000 ? (n / 1000).toFixed(1).replace(/\.0$/, "") + "k" : String(n || 0));

  function pendingCardsCount() {
    if (typeof state.waitOverride === "number") return state.waitOverride;
    return Array.from(log.querySelectorAll(".card[data-ov-kind]")).filter((c) =>
      c.querySelector(".card-actions button, .card-actions input")
    ).length;
  }

  function hasActiveWorker() {
    try {
      const s = window.__mentat && window.__mentat.state ? window.__mentat.state() : null;
      if (!s) return false;
      if (Array.isArray(s.jobs) && s.jobs.some((j) => j.status === "working")) return true;
      return !!s.busy;
    } catch {
      return false;
    }
  }

  function activeSshHosts() {
    return [...new Set(state.sshActive.map((a) => a.host).filter(Boolean))];
  }

  function computeTip(waits, sshHosts, workerRunning) {
    if (waits > 0) return waits + " waiting on you";
    if (sshHosts.length === 1) return "Running on " + sshHosts[0];
    if (sshHosts.length > 1) return "Running on " + sshHosts.length + " hosts";
    if (workerRunning) return "Working in background";
    const run = state.gpuOn && state.gpuSnap && state.gpuSnap.running && state.gpuSnap.running[0];
    if (run && run.name) {
      const shortName = String(run.name).split(/\s+/).slice(0, 3).join(" ");
      return "GPU: " + shortName;
    }
    if (state.hw && state.hw.title) return "Overview · " + state.hw.title;
    return "Overview";
  }

  function syncStatusBtn() {
    if (syncingBtn) return;
    syncingBtn = true;
    try {
      const waits = pendingCardsCount();
      const sshHosts = activeSshHosts();
      const workerRunning = hasActiveWorker();
      const working = workerRunning || sshHosts.length > 0;
      const badge = formatBadge(waits);
      const tip = computeTip(waits, sshHosts, workerRunning);

      if (!ovBtn.classList.contains("on")) ovBtn.classList.add("on");
      if (ovBtn.classList.contains("needs") !== (waits > 0)) ovBtn.classList.toggle("needs", waits > 0);
      if (ovBtn.classList.contains("working") !== working) ovBtn.classList.toggle("working", working);
      if (ovBtnN.textContent !== badge) ovBtnN.textContent = badge;
      if (ovBtn.dataset.tip !== tip) {
        ovBtn.dataset.tip = tip;
        ovBtn.setAttribute("aria-label", tip);
      }
    } finally {
      if (ovBtnObs) ovBtnObs.takeRecords();
      if (ovBtnNObs) ovBtnNObs.takeRecords();
      syncingBtn = false;
    }
  }

  function syncBuildPill() {
    const head = ovEl.querySelector(".ov-head");
    if (!head) return;
    let pill = document.getElementById("ovBuildPill");
    if (!state.buildPill) {
      if (pill) pill.remove();
      return;
    }
    if (!pill) {
      pill = document.createElement("span");
      pill.id = "ovBuildPill";
      pill.className = "ov-build-pill";
      pill.dataset.tip = "Dev build from pull request";
      head.appendChild(pill);
    }
    if (pill.textContent !== state.buildPill) pill.textContent = state.buildPill;
  }

  function buildHostsSection() {
    if (!state.hosts.length) return null;
    const shut = state.shut.has("ovHosts");
    const sec = document.createElement("section");
    sec.className = "ov-sec ov-hosts" + (shut ? " shut" : "");
    sec.id = "ovHosts";

    const rowsHtml = state.hosts
      .map((h) => {
        const runs = state.sshActive.filter((a) => a.host === h.alias);
        const r = runs[0];
        const addr = (h.user ? h.user + "@" : "") + h.hostname + (h.port && h.port !== 22 ? ":" + h.port : "");
        const subHtml = r
          ? '<div class="ov-host-sub run" data-tip="' +
            esc(r.kind === "job" ? "Running tmux job" : "Running SSH command") +
            '">' +
            (r.kind === "job" ? svg(ICON.tmux) : "") +
            "<span>" +
            esc("$ " + r.what + (runs.length > 1 ? " +" + (runs.length - 1) : "")) +
            "</span></div>"
          : '<div class="ov-host-sub">' + esc(addr) + "</div>";

        const modesHtml = HOST_MODES.map(
          ([m, tip, p]) =>
            '<button type="button" role="radio" aria-checked="' +
            (h.mode === m) +
            '" class="' +
            (h.mode === m ? "on " : "") +
            (m === "ask" ? "ask" : "") +
            '" data-mode="' +
            m +
            '" data-tip="' +
            tip +
            '" aria-label="' +
            tip +
            '">' +
            svg(p) +
            "</button>"
        ).join("");

        const actionBtn = r
          ? '<button type="button" class="ov-hx hs" data-tip="Stop SSH command" aria-label="Stop SSH command">' +
            svg(ICON.stop) +
            "</button>"
          : '<button type="button" class="ov-hx" data-tip="Disconnect host" aria-label="Disconnect host">' +
            svg(ICON.x) +
            "</button>";

        const dotTip = r ? "Running now" : h.connected ? "Connected" : "Not connected";
        return (
          '<li class="ov-row ov-host-row' +
          (h.connected ? " live" : "") +
          (r ? " busy" : "") +
          '" data-alias="' +
          esc(h.alias) +
          '">' +
          '<span class="ov-hd-slot" data-tip="' +
          dotTip +
          '"><span class="ov-hd"></span></span>' +
          '<div class="ov-host-info"><div class="ov-host-name">' +
          esc(h.alias) +
          "</div>" +
          subHtml +
          "</div>" +
          '<div class="ov-host-ctl">' +
          '<span class="ov-hm" role="radiogroup" aria-label="Rule for ' +
          esc(h.alias) +
          '">' +
          modesHtml +
          "</span>" +
          '<button type="button" class="ov-ht" data-tip="Open SSH terminal" aria-label="Open SSH terminal">' +
          svg(ICON.term) +
          "</button>" +
          actionBtn +
          "</div></li>"
        );
      })
      .join("");

    sec.innerHTML =
      '<button type="button" class="ov-sh" data-u-sec="ovHosts" aria-expanded="' +
      !shut +
      '">' +
      svg(ICON.chev, 1.6) +
      '<span>SSH hosts</span><span class="ov-n">· ' +
      state.hosts.length +
      "</span></button>" +
      '<ul class="ov-rows">' +
      rowsHtml +
      "</ul>";
    return sec;
  }

  function buildContextSection() {
    const d = state.context;
    if (!d) return null;
    const shut = state.shut.has("ovContext");
    const pins = Array.isArray(d.pins) ? d.pins.length : 0;
    const notes = Array.isArray(d.notes) ? d.notes.length : 0;
    const rulesTok = Array.isArray(d.rules) ? d.rules.reduce((a, r) => a + (r.tokens || 0), 0) : 0;
    const totalCount = pins + notes;
    const win = d.window || 32768;
    const tokens = Number(d.tokens) || 0;
    const pct = Math.min(100, (tokens / win) * 100).toFixed(1);
    const over = tokens > (d.budget || 3000) + rulesTok;

    const parts = [];
    parts.push(pins + " pinned");
    parts.push(notes + (notes === 1 ? " note" : " notes"));
    const title = parts.join(" · ");
    const sub = fmtK(tokens) + " / " + Math.round(win / 1024) + "k tokens";

    const sec = document.createElement("section");
    sec.className = "ov-sec ov-ctx" + (shut ? " shut" : "");
    sec.id = "ovContext";
    sec.innerHTML =
      '<button type="button" class="ov-sh" data-u-sec="ovContext" aria-expanded="' +
      !shut +
      '">' +
      svg(ICON.chev, 1.6) +
      '<span>Context</span><span class="ov-n">· ' +
      totalCount +
      "</span></button>" +
      '<ul class="ov-rows">' +
      '<li class="ov-row ov-ctx-row' +
      (over ? " over" : "") +
      '" tabindex="0" data-u-act="context" data-tip="Inspect pinned context">' +
      '<span class="ov-ico">' +
      svg(ICON.stack, 1.4) +
      "</span>" +
      '<span class="ov-txt"><div class="ov-t">' +
      esc(title) +
      '</div><div class="ov-s">' +
      esc(sub) +
      "</div></span>" +
      '<span class="ov-ctx-right">' +
      '<span class="ov-ctx-bar" data-tip="Context budget usage"><i style="width:' +
      pct +
      '%"></i></span>' +
      '<span class="ov-ctx-chev">' +
      svg(ICON.chevRight, 1.8) +
      "</span></span></li></ul>";
    return sec;
  }

  function buildHardwareSection() {
    if (!state.hw) return null;
    const shut = state.shut.has("ovHw");
    const sec = document.createElement("section");
    sec.className = "ov-sec ov-hw" + (shut ? " shut" : "");
    sec.id = "ovHw";
    sec.innerHTML =
      '<button type="button" class="ov-sh" data-u-sec="ovHw" aria-expanded="' +
      !shut +
      '">' +
      svg(ICON.chev, 1.6) +
      '<span>Hardware</span><span class="ov-n">· ' +
      esc(state.hw.tag || "local") +
      "</span></button>" +
      '<ul class="ov-rows">' +
      '<li class="ov-row ov-hw-row inert">' +
      '<span class="ov-ico">' +
      svg(ICON.chip, 1.4) +
      "</span>" +
      '<span class="ov-txt"><div class="ov-t">' +
      esc(state.hw.title) +
      '</div><div class="ov-s">' +
      esc(state.hw.sub) +
      "</div></span>" +
      '<span class="ov-tm"></span></li></ul>';
    return sec;
  }

  function enhanceOverview(force) {
    if (syncingOv || !document.body.classList.contains("ov-open")) return;
    const gpuSec = document.getElementById("ovGpu");
    const hasAllExpected =
      (!state.hosts.length || !!document.getElementById("ovHosts")) &&
      (!state.context || !!document.getElementById("ovContext")) &&
      (!state.hw || !!document.getElementById("ovHw"));
    const sig = JSON.stringify({
      hosts: state.hosts,
      ssh: state.sshActive,
      ctx: state.context
        ? [
            state.context.tokens,
            state.context.window,
            state.context.budget,
            (state.context.pins || []).length,
            (state.context.notes || []).length,
          ]
        : null,
      hw: state.hw,
      shut: [...state.shut],
      hasGpu: !!gpuSec,
      hasEmpty: !!ovBody.querySelector(".ov-empty"),
    });
    if (!force && hasAllExpected && sig === lastOvSig) return;

    syncingOv = true;
    try {
      syncBuildPill();

      // Remove stale unified nodes before re-inserting in canonical order.
      for (const id of ["ovHosts", "ovContext", "ovHw", "ovQuiet"]) {
        const old = document.getElementById(id);
        if (old) old.remove();
      }

      const hasLower = !!(state.hosts.length || state.context || gpuSec || state.hw);
      const emptyEl = ovBody.querySelector(".ov-empty");
      if (emptyEl && hasLower) {
        const quiet = document.createElement("div");
        quiet.id = "ovQuiet";
        quiet.className = "ov-quiet-row";
        quiet.innerHTML = svg(ICON.inbox, 1.4) + "<span>Nothing waiting or running</span>";
        emptyEl.replaceWith(quiet);
      }

      const hostsSec = buildHostsSection();
      const ctxSec = buildContextSection();
      const hwSec = buildHardwareSection();

      // Order: Work sections -> SSH hosts -> Context -> GPU -> Hardware
      if (gpuSec) {
        if (hostsSec) ovBody.insertBefore(hostsSec, gpuSec);
        if (ctxSec) ovBody.insertBefore(ctxSec, gpuSec);
      } else {
        if (hostsSec) ovBody.appendChild(hostsSec);
        if (ctxSec) ovBody.appendChild(ctxSec);
      }
      if (hwSec) ovBody.appendChild(hwSec);
      lastOvSig = sig;
    } finally {
      if (ovBodyObs) ovBodyObs.takeRecords();
      syncingOv = false;
    }
  }

  function openContextFromOverview() {
    state.cxFromOverview = true;
    document.body.classList.remove("ov-open");
    document.body.classList.add("cx-open");
    if (cxBack) {
      cxBack.dataset.tip = "Back to Overview";
      cxBack.setAttribute("aria-label", "Back to Overview");
    }
    if (state.context) {
      // Trigger panel.js's real cxRender() without fetching empty workspace data.
      window.postMessage({ type: "context", context: state.context }, "*");
    }
    if (cxBack) cxBack.focus();
  }

  function returnToOverview() {
    state.cxFromOverview = false;
    document.body.classList.remove("cx-open");
    if (cxBack) {
      cxBack.dataset.tip = "Back to chat";
      cxBack.setAttribute("aria-label", "Back to chat");
    }
    // Re-open Overview via ovBtn if closed.
    if (!document.body.classList.contains("ov-open")) {
      ovBtn.click();
    }
    enhanceOverview();
    if (ovBack) ovBack.focus();
  }

  // Capture clicks inside #ovBody for unified sections (SSH hosts, Context, Hardware).
  ovBody.addEventListener(
    "click",
    (e) => {
      const sh = e.target.closest(".ov-sh[data-u-sec]");
      if (sh) {
        e.stopPropagation();
        const id = sh.dataset.uSec;
        if (state.shut.has(id)) state.shut.delete(id);
        else state.shut.add(id);
        enhanceOverview();
        return;
      }

      const ctxRow = e.target.closest('[data-u-act="context"]');
      if (ctxRow) {
        e.stopPropagation();
        openContextFromOverview();
        return;
      }

      const hostRow = e.target.closest(".ov-host-row[data-alias]");
      if (hostRow) {
        e.stopPropagation();
        const alias = hostRow.dataset.alias;
        const modeBtn = e.target.closest("button[data-mode]");
        if (modeBtn) {
          const h = state.hosts.find((x) => x.alias === alias);
          if (h) {
            h.mode = modeBtn.dataset.mode;
            enhanceOverview();
          }
          return;
        }
        const stopBtn = e.target.closest(".ov-hx.hs");
        if (stopBtn) {
          state.sshActive = state.sshActive.filter((a) => a.host !== alias);
          syncStatusBtn();
          enhanceOverview();
          return;
        }
        const discBtn = e.target.closest(".ov-hx");
        if (discBtn) {
          const h = state.hosts.find((x) => x.alias === alias);
          if (h) h.connected = false;
          enhanceOverview();
          return;
        }
      }
    },
    true
  );

  ovBody.addEventListener("keydown", (e) => {
    if ((e.key === "Enter" || e.key === " ") && e.target.closest('[data-u-act="context"]')) {
      e.preventDefault();
      openContextFromOverview();
    }
  });

  if (cxBack) {
    const origCxBack = cxBack.onclick;
    cxBack.onclick = (e) => {
      if (state.cxFromOverview) {
        e.preventDefault();
        e.stopPropagation();
        returnToOverview();
        return;
      }
      if (origCxBack) origCxBack.call(cxBack, e);
    };
  }

  document.addEventListener(
    "keydown",
    (e) => {
      if (e.key === "Escape" && state.cxFromOverview && document.body.classList.contains("cx-open")) {
        e.preventDefault();
        e.stopPropagation();
        returnToOverview();
      }
    },
    true
  );

  // Track host events sent to the panel.
  window.addEventListener("message", (event) => {
    const ev = event.data;
    if (!ev || typeof ev !== "object") return;
    if (ev.type === "hosts") {
      state.hosts = Array.isArray(ev.hosts) ? ev.hosts.map((h) => ({ ...h })) : [];
      if (Array.isArray(ev.hosts)) {
        const inlineActive = state.hosts.flatMap((h) => (h.active || []).map((a) => ({ ...a, host: h.alias })));
        if (inlineActive.length) state.sshActive = inlineActive;
      }
      syncStatusBtn();
      enhanceOverview();
    } else if (ev.type === "ssh_activity") {
      state.sshActive = Array.isArray(ev.active) ? ev.active.slice() : [];
      syncStatusBtn();
      enhanceOverview();
    } else if (ev.type === "gpu_queue") {
      state.gpuOn = !!ev.available;
      if (ev.snap) state.gpuSnap = ev.snap;
      syncStatusBtn();
      enhanceOverview();
    } else if (ev.type === "context" && ev.context) {
      state.context = ev.context;
      enhanceOverview();
    } else if (ev.type === "status_unified_meta") {
      if ("hw" in ev) state.hw = typeof ev.hw === "string" ? HW_TIERS[ev.hw] || null : ev.hw || null;
      if ("buildPill" in ev) state.buildPill = String(ev.buildPill || "");
      syncStatusBtn();
      enhanceOverview();
    }
  });

  // Reconcile immediately when panel.js updates #ovBtn, #ovBody, body.ov-open, or #log.
  ovBtnObs = new MutationObserver(() => syncStatusBtn());
  ovBtnObs.observe(ovBtn, {
    attributes: true,
    attributeFilter: ["class", "data-tip"],
  });
  ovBtnNObs = new MutationObserver(() => syncStatusBtn());
  ovBtnNObs.observe(ovBtnN, {
    childList: true,
    characterData: true,
    subtree: true,
  });
  new MutationObserver(() => syncStatusBtn()).observe(log, {
    childList: true,
    subtree: true,
  });
  new MutationObserver(() => enhanceOverview(false)).observe(document.body, {
    attributes: true,
    attributeFilter: ["class"],
  });
  ovBodyObs = new MutationObserver(() => {
    if (!syncingOv) enhanceOverview(false);
  });
  ovBodyObs.observe(ovBody, { childList: true });

  // Expose minimal verification helper for recipe assertions (e.g., 9+ formatting).
  window.__statusUnified = {
    formatBadge,
    setWaitOverride(n) {
      state.waitOverride = typeof n === "number" ? n : null;
      syncStatusBtn();
    },
    setHardware(keyOrObj) {
      state.hw = typeof keyOrObj === "string" ? HW_TIERS[keyOrObj] || null : keyOrObj || null;
      syncStatusBtn();
      enhanceOverview();
    },
    setBuildPill(label) {
      state.buildPill = String(label || "");
      syncBuildPill();
    },
    getState() {
      return {
        hosts: state.hosts.length,
        sshActive: state.sshActive.length,
        hasContext: !!state.context,
        hw: state.hw ? state.hw.title : null,
        cxFromOverview: state.cxFromOverview,
      };
    },
  };

  syncStatusBtn();
  syncBuildPill();
})();
