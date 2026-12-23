// Proposal: files inside full screen (full-screen-files.json): see the .css. The left list is example data; the waiting
// diff and the file are read from the page (the card in the chat) and from __files, set by the recipe.
(() => {
  const el = (id) => document.getElementById(id), body = document.body.classList;
  const svg = (d, c = "") => '<svg class="' + c + '" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">' + d + "</svg>";
  const FILE = '<path d="M9 1.8H4.2a1 1 0 0 0-1 1v10.4a1 1 0 0 0 1 1h7.6a1 1 0 0 0 1-1V5.6z"/><path d="M9 1.8v3.8h3.8"/>';
  const FOLDER = '<path d="M2 4.5V12.5a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1H8L6.5 3H3a1 1 0 0 0-1 1.5z"/>';
  const OUT = '<path d="M9.5 2.8h3.7v3.7M13.2 2.8 7.8 8.2M11.5 9.8v3.4H2.8V4.5h3.4"/>';
  const YES = '<path d="M3 8.5 6.3 11.8 13 4.6"/>', NO = '<path d="M4 4l8 8M12 4l-8 8"/>';
  const btn = el("fsFiles");
  btn.innerHTML = svg(FOLDER);
  const list = document.createElement("div"); list.id = "fvList"; list.setAttribute("aria-label", "Files");
  el("fsList").after(list);
  const view = document.createElement("div"); view.className = "ov"; view.id = "fileView"; view.setAttribute("role", "region");
  el("cxPage").after(view);
  const card = () => [...document.querySelectorAll("#log .card")].find((c) => c.querySelector("pre .diff-add, pre .diff-del") && c.querySelector(".card-actions button"));
  const row = (name, o = {}) => '<button class="fs-row' + (o.cls || "") + '" data-file="' + (o.dir ? "" : name) + '"' + (o.wait ? " data-wait" : "") + ">"
    + (o.dir ? svg('<path d="' + (o.open ? "M3.5 6 8 10.5 12.5 6" : "M6 3.5 10.5 8 6 12.5") + '"/>', "chev") : "") + svg(o.dir ? FOLDER : FILE) + "<span>" + name + "</span>"
    + (o.wait ? '<span class="dot"></span>' : o.done ? '<span class="dot done"></span>' : "") + "</button>";
  const head = (t) => '<div class="fs-h">' + t + "</div>";
  let now = "";
  function draw() {
    const w = card(), name = w && w.querySelector("strong").textContent;
    btn.innerHTML = svg(FOLDER) + (w ? '<span class="fv-n"></span>' : "");
    btn.dataset.tip = "Files"; btn.setAttribute("aria-label", "Files");
    btn.setAttribute("aria-pressed", String(body.contains("fv-files")));
    const on = (n, wait) => (now === n + (wait ? "?" : "") ? " on" : "");
    list.innerHTML = (w ? head("Waiting for you") + row(name, { wait: true, cls: on(name, true) }) : "")
      + head("Changed") + row("test_calc.py", { done: true, cls: on("test_calc.py") })
      + head("Project") + row("docs", { dir: true }) + row("shop", { dir: true, open: true }) + ["cart.py", "prices.py"].map((n) => row(n, { cls: " in" + on(n) })).join("")
      + ["calc.py", "README.md"].map((n) => row(n, { cls: on(n) })).join("");
  }
  function open(name, wait) {
    now = name + (wait ? "?" : "");
    const w = wait && card();
    view.innerHTML = '<div class="ov-head"><button class="back" data-tip="Back" aria-label="Back">' + svg('<path d="M10 3.5 5.5 8l4.5 4.5"/>') + '</button><span class="ov-title"></span>'
      + (w ? '<span class="card-actions">' : "")
      + (w ? '<button class="yes primary ic" data-tip="Accept" aria-label="Accept">' + svg(YES) + '</button><button class="no outline ic" data-tip="Reject" aria-label="Reject">' + svg(NO) + "</button></span>" : "")
      + '<button class="out" data-tip="Open in editor" aria-label="Open in editor">' + svg(OUT) + '</button></div><div class="ov-body"><pre></pre></div>';
    view.querySelector(".ov-title").textContent = name;
    if (w) view.querySelector(".ov-title").insertAdjacentHTML("beforeend", "<small>" + w.querySelector(".stats").textContent + "</small>");
    const pre = view.querySelector("pre");
    if (w) pre.innerHTML = w.querySelector("pre").innerHTML;
    else ((window.__files || {})[name] || "").replace(/\n$/, "").split("\n").forEach((t, i) => {
      const l = document.createElement("div"); l.className = "ln"; l.innerHTML = "<i>" + (i + 1) + "</i><span></span>"; l.lastChild.textContent = t || " "; pre.appendChild(l);
    });
    body.remove("ov-open", "wv-open"); body.add("fv-open", "cx-open");  // the right side's own place, so its two buttons work
    if (!body.contains("side-open")) { el("fsRight").click(); if (!body.contains("side-open")) el("fsRight").click(); }  // the panel notices it
    draw();
  }
  function close() { now = ""; body.remove("fv-open", "cx-open"); el("fsRight").click(); draw(); el("input").focus(); }
  view.addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    const w = card();
    if (b.matches(".yes, .no") && w) w.querySelector(b.matches(".yes") ? ".primary" : ".outline").click();
    if (!b.matches(".out")) close();
  });
  list.addEventListener("click", (e) => { const r = e.target.closest("[data-file]"); if (r && r.dataset.file) open(r.dataset.file, "wait" in r.dataset); });
  btn.addEventListener("click", (e) => { e.stopImmediatePropagation(); if (body.contains("fs-noleft")) { el("fsLeft").click(); body.add("fv-files"); } else body.toggle("fv-files"); draw(); }, true);
  new MutationObserver(draw).observe(el("log"), { childList: true, subtree: true });
  draw();
  window.__fileView = { open, close };
})();
