// Proposal mockup (worker-thread.json, issue 301): redraws the open worker, from what the real one shows, as a thread
// beside the chat. window.__workerThread("running" | "needs" | "finished" | "closed" | "overview"), or null to undo before the run goes on.
(() => {
  const S = (d, w) => '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="' + (w || 1.5) + '" stroke-linecap="round" stroke-linejoin="round">' + d + "</svg>";
  const CHEV = S('<path d="m6 4 4 4-4 4"/>', 1.6);
  const MARK = { done: S('<circle cx="8" cy="8" r="6.2"/><path d="m5.4 8.2 1.8 1.8 3.4-3.7"/>'), cur: S('<path d="M8 1.8a6.2 6.2 0 1 1-6.2 6.2"/>'), todo: S('<circle cx="8" cy="8" r="6.2" stroke-dasharray="1.6 2.3"/>') };
  const WORDS = { Run: ["ran", "command"], Read: ["read", "file"], Edit: ["edited", "file"], Write: ["edited", "file"], Append: ["edited", "file"], Search: ["searched", "time"] };
  const el = (cls, html, tag) => { const e = document.createElement(tag || "div"); e.className = cls; e.innerHTML = html; return e; };
  function summary(rows) {
    const by = new Map();
    for (const r of rows) {
      const verb = r.querySelector(".v").textContent, [did, noun] = WORDS[verb] || ["used", "tool"];
      const k = by.get(did) || { noun, n: 0, bad: 0, files: new Set() };
      k.n++; k.files.add(r.querySelector(".tg").textContent);
      by.set(did, k);
      if (r.querySelector(".ic.bad")) k.bad++;
    }
    let t = Array.from(by, ([did, k]) => { const n = k.noun === "file" ? k.files.size : k.n; return did + " " + n + " " + k.noun + (n === 1 ? "" : "s") + (k.bad ? ' <span class="bad">(' + (n === 1 ? "" : k.bad + " ") + "failed)</span>" : ""); }).join(", ");
    t = t.charAt(0).toUpperCase() + t.slice(1);
    return "<span>" + t + "</span>" + CHEV;
  }
  // Issue 570: a finished worker's line says what it did and opens it; the "Done" line under the answer goes.
  function summarize() {
    for (const c of document.querySelectorAll("#log .wchip.done:not(.wt-sum)")) {
      c.classList.add("wt-sum");
      c.querySelector(".wc-meta").innerHTML = '4 edits, 4 commands · 18s';
      c.appendChild(el("wt-chev", CHEV, "span"));
      const foot = document.querySelector("#log .done-foot"); if (foot) foot.style.display = "none";
    }
  }
  let undo = null;
  window.__workerThread = (what) => {
    if (undo) { undo(); undo = null; }
    if (!what) return;
    summarize();
    if (what === "closed") return;
    if (what === "overview") { document.body.classList.add("wt-ov", "wv-open"); document.getElementById("workerView").style.display = "none"; return; }
    const wk = document.querySelector("#workerView > .wk"), log = wk.querySelector(".wk-log"), old = Array.from(log.childNodes);
    const added = [], put = (n) => { added.push(n); log.appendChild(n); return n; };
    wk.classList.add("wt"); document.body.classList.add("wt-on");
    log.replaceChildren();
    const steps = put(el("wt-steps", Array.from(wk.querySelectorAll(".ck")).map((c) => {
      const st = c.classList.contains("done") ? "done" : c.classList.contains("cur") ? "cur" : "todo";
      return '<div class="' + st + '">' + MARK[st] + "<span>" + c.lastChild.textContent + "</span></div>";
    }).join("")));
    let rows = [], line = null, says = 0;
    const total = old.filter((n) => n.matches && n.matches(".msg.assistant")).length;
    for (const n of old) {
      if (n.classList.contains("wk-steps")) {
        rows.push(...Array.from(n.querySelectorAll(".st:not(.note)")));
        if (!line) line = put(el("wt-group", "", "button"));
        line.innerHTML = summary(rows);
      } else if (n.classList.contains("msg")) {
        says++;
        if (what === "finished" && says === total - 1 && total > 1) continue;  // its draft of the answer: the final report below replaces it
        put(n.cloneNode(true)); rows = []; line = null;
      }
    }
    if (says) log.insertBefore(steps, log.children[1].nextSibling === null ? null : log.children[1]);
    const card = wk.querySelector(".composer-card"), input = card.querySelector("textarea"), ph = input.placeholder;
    let clock = 0;
    if (what === "running" || what === "needs") {
      const line = put(el("wt-live" + (what === "needs" ? " needs" : ""), '<span class="d"><i></i><i></i><i></i></span><span>' + (what === "needs" ? "Needs you" : "Editing <code>calc.py</code>") + '</span><span class="t"></span>'));
      const chip = document.querySelector("#log .turn-live .wc-meta"), t = line.querySelector(".t");
      const tick = () => { t.textContent = what === "needs" ? "Run python3 -m unittest?" : (chip ? chip.textContent.split(" · ").pop() : ""); };
      tick(); clock = setInterval(tick, 30);
      if (what === "needs") line.insertAdjacentHTML("beforeend", CHEV);
      input.placeholder = "Reply to worker";
    } else {
      put(el("done-foot", "Done · 18s"));
    }
    const ring = document.querySelector("#ctxUsage .ctx-ring");
    const model = el("wt-model", document.getElementById("modelIconEl").innerHTML + "<span>" + document.getElementById("modelBadge").textContent + "</span>");
    if (ring) model.appendChild(ring.cloneNode(true));
    wk.querySelector(".composer-wrap").appendChild(model); added.push(model);
    const live = wk.querySelector(":scope > .live-status"); live.style.display = "none";
    log.scrollTop = 0;
    undo = () => { clearInterval(clock); for (const a of added) a.remove(); log.replaceChildren(...old); wk.classList.remove("wt"); document.body.classList.remove("wt-on");
      live.style.display = ""; input.placeholder = ph; };
  };
})();
