// Proposal mockup (scripts/mockups/proposals/overview.json): an inbox icon in the mode strip opens an Overview
// page over the panel with this chat's work grouped like Claude's Overview. Sample data. Not part of the extension.
(() => {
  const sv = (d, w) => `<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="${w || 1.4}" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
  const I = {
    inbox: '<path d="M2.5 9.5 4.2 3.5h7.6l1.7 6"/><path d="M2.5 9.5h3.2l.9 1.6h2.8l.9-1.6h3.2v3.5h-11z"/>',
    back: '<path d="M10 3.5 5.5 8l4.5 4.5"/>',
    chev: '<path d="m4 6 4 4 4-4"/>',
    wait: '<circle cx="8" cy="8" r="5.6"/><path d="M8 2.4a5.6 5.6 0 0 1 0 11.2z" fill="currentColor"/>',
    work: '<path d="M8 2.4a5.6 5.6 0 1 1-5.6 5.6"/>',
    queue: '<circle cx="8" cy="8" r="5.6"/><path d="M8 5v3.2l2 1.3"/>',
    done: '<circle cx="8" cy="8" r="5.6"/><path d="m5.6 8.2 1.7 1.7 3.2-3.4"/>',
    stop: '<rect x="4.5" y="4.5" width="7" height="7" rx="1.2" fill="currentColor"/>',
    hold: '<circle cx="8" cy="8" r="3.6" fill="currentColor" stroke="none"/>',
    idle: '<circle cx="8" cy="8" r="3.3"/>',
    ram: '<rect x="2.5" y="5" width="11" height="5.5" rx="1"/><path d="M5.5 10.5v2M8 10.5v2M10.5 10.5v2"/>',
    lock: '<circle cx="8" cy="8" r="3.3"/><circle cx="8" cy="8" r="1" fill="currentColor" stroke="none"/>',
  };
  const strip = document.querySelector(".mode-strip");
  const hosts = document.getElementById("hostsQ");
  if (!strip || !hosts) return;
  const btn = document.createElement("span");
  btn.id = "ovBtn"; btn.className = "ov-q needs"; btn.setAttribute("role", "button"); btn.tabIndex = 0;
  btn.dataset.tip = "Overview"; btn.setAttribute("aria-label", "Overview");
  btn.innerHTML = sv(I.inbox) + '<span id="ovBtnN">1</span>';
  hosts.parentElement.insertBefore(btn, hosts);
  const row = (k, ico, t, s, tm) => `<li class="ov-row k-${k}" tabindex="0"><span class="ov-ico">${sv(I[ico], 1.5)}</span>`
    + `<span class="ov-txt"><div class="ov-t">${t}</div>${s ? `<div class="ov-s">${s}</div>` : ""}</span><span class="ov-tm">${tm}</span></li>`;
  const sec = (id, name, n, rows, cls) => `<section class="ov-sec ${cls || ""}" id="${id}"><button class="ov-sh" aria-expanded="true">${sv(I.chev, 1.6)}<span>${name}</span><span class="ov-n">· ${n}</span>${cls === "ov-gpu" ? '<span class="ov-vram" data-tip="VRAM 10.4 / 16 GB"><i style="width:65%"></i></span>' : ""}</button><ul class="ov-rows">${rows}</ul></section>`;
  const ov = document.createElement("div");
  ov.id = "overview"; ov.className = "ov"; ov.setAttribute("role", "region"); ov.setAttribute("aria-label", "Overview");
  ov.innerHTML = `<div class="ov-head"><button id="ovBack" data-tip="Back to chat" aria-label="Back to chat">${sv(I.back, 1.8)}</button><span class="ov-title">Overview</span></div>`
    + '<div class="ov-body">'
    + sec("ovWait", "Waiting on you", 1, row("wait", "wait", "src/mentat/agent.py", "Edit · Fix the dots rail colour", "0s"))
    + sec("ovWork", "Working", 1, row("wait", "wait", "Fix the dots rail colour", "Needs you · 1/3", "0s"))
    + sec("ovQueue", "Queued", 2, row("queue", "queue", "add a test for the rail colour", "Steers this run", "") + row("queue", "queue", "then tidy the docs", "Steers this run", ""))
    + sec("ovDone", "Done", 1, row("done", "done", "Fix the command hang", "Done · 1 step", "0s"))
    + sec("ovGpu", "GPU", 5, row("hold", "hold", "bench git-fix-push +2", "", "35m") + row("idle", "idle", "run i10", "", "1h03") + row("idle", "idle", "vram qwen3.5:4b", "", "41m")
      + row("lock", "lock", "react trial gemma4:12b", "", "10m") + row("ram", "ram", "selffix-i10", "", "2m"), "ov-gpu")
    + "</div>";
  document.body.appendChild(ov);
  ov.querySelectorAll(".ov-sh").forEach((h) => { h.onclick = () => { const s = h.parentElement; s.classList.toggle("shut"); h.setAttribute("aria-expanded", String(!s.classList.contains("shut"))); }; });
  btn.addEventListener("click", (e) => { e.stopPropagation(); document.body.classList.add("ov-open"); });
  document.getElementById("ovBack").onclick = () => document.body.classList.remove("ov-open");
})();
