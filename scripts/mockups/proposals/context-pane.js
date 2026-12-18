// Proposal mockup (scripts/mockups/proposals/context-pane.json): draws a Context button and popover over
// the real panel. Not part of the extension.
(() => {
  const ico = (d) => `<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
  const I = {
    stack: '<path d="M8 2 2 5l6 3 6-3-6-3Z"/><path d="m2 8 6 3 6-3"/><path d="m2 11 6 3 6-3"/>',
    rules: '<path d="M4 2h6l2 2v10H4z"/><path d="M6 7h4M6 10h4"/>',
    pin: '<path d="M6 2h4l-1 4 3 3H4l3-3z"/><path d="M8 9v5"/>',
    folder: '<path d="M2 4h4l1.5 1.5H14v7.5H2z"/>',
    note: '<path d="M3 3h10v7l-3 3H3z"/><path d="M10 13v-3h3"/>',
    chev: '<path d="m6 4 4 4-4 4"/>',
  };
  const strip = document.querySelector(".mode-strip");
  const usage = document.getElementById("ctxUsage");
  if (!strip || !usage) return;
  const btn = document.createElement("span");
  btn.id = "pxCtxBtn"; btn.className = "px-ctx-btn"; btn.dataset.tip = "Context"; btn.innerHTML = ico(I.stack) + "<span>4</span>";
  usage.parentElement.insertBefore(btn, usage);
  const rows = [
    ["rules", "Rules", ".mentat/rules.md", "12"],
    ["pin", "Pinned files", "panel.js, rail.css", "2"],
    ["folder", "Folders", "mentat (Shai-Hulud)", "1", "worm"],
    ["note", "Notes", "Keep the composer still", "3"],
  ];
  const pop = document.createElement("div");
  pop.id = "pxCtxPop"; pop.className = "usage-pop px-ctx-pop";
  pop.innerHTML = `<div class="px-h">${ico(I.stack)}Context</div>` + rows.map(([i, t, sub, n, cls]) =>
    `<div class="px-row ${cls || ""}">${ico(I[i])}<div><div>${t}</div><div class="px-sub">${sub}</div></div><span class="px-n">${n}</span>${ico(I.chev)}</div>`).join("");
  const host = document.getElementById("usagePop").parentElement;
  host.appendChild(pop);
  btn.addEventListener("click", (e) => { e.stopPropagation(); pop.classList.toggle("open"); btn.classList.toggle("on", pop.classList.contains("open")); });
})();
