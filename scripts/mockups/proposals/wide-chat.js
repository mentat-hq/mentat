"use strict";
// Proposal: Wide-Screen Chat Redesign (issue 526)
// Docks #turnRail 18px left of the 720px reading column when viewport >= 640px,
// while preserving the existing 5px left docking below 640px.
(() => {
  const WIDE_MIN = 640;
  const RAIL_GAP = 18;
  let raf = 0;

  function dockRail() {
    const log = document.getElementById("log");
    const rail = document.getElementById("turnRail");
    if (!log || !rail) return;
    const lr = log.getBoundingClientRect();
    if (!rail.classList.contains("on") || lr.height <= 0) return;

    let targetLeft;
    if (window.innerWidth >= WIDE_MIN && lr.width >= WIDE_MIN) {
      const padLeft = parseFloat(getComputedStyle(log).paddingLeft) || 0;
      const colLeft = lr.left + padLeft;
      targetLeft = Math.max(6, Math.round(colLeft - RAIL_GAP)) + "px";
    } else {
      targetLeft = Math.round(lr.left + 5) + "px";
    }

    if (rail.style.left !== targetLeft) {
      rail.style.left = targetLeft;
    }
  }

  function scheduleDock() {
    if (raf) return;
    raf = requestAnimationFrame(() => {
      raf = 0;
      dockRail();
    });
  }

  function init() {
    const log = document.getElementById("log");
    const rail = document.getElementById("turnRail");
    if (!log || !rail) return;

    // Intercept chatview.js sync() setting rail.style.left = "5px" before paint.
    new MutationObserver(dockRail).observe(rail, {
      attributes: true,
      attributeFilter: ["style", "class"],
    });

    new MutationObserver(scheduleDock).observe(log, { childList: true });

    if (typeof ResizeObserver !== "undefined") {
      new ResizeObserver(scheduleDock).observe(log);
    }

    window.addEventListener("resize", scheduleDock);
    log.addEventListener("scroll", scheduleDock, { passive: true });
    dockRail();
    scheduleDock();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
  } else {
    init();
  }
})();
