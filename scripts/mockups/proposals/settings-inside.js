// Proposal: Settings inside mentat (settings-inside.json, settings-inside-narrow.json). Draws the real Settings page
// (vscode-extension/settings, injected just before this file) over the chat instead of in an editor tab.
(() => {
  const own = (tag, start) => [...document.head.querySelectorAll(tag)].reverse().find((e) => e.textContent.startsWith(start));
  const css = own("style", "/* mentat Settings panel"), js = own("script", "// mentat Settings panel");
  const sheet = css.textContent, code = js.textContent;
  css.remove();  // the page's own styles belong in the page, not in the chat
  // What the extension sends the page, with example values (SettingsPanel.state()).
  const STATE = {"type":"state","sections":[{"id":"agent","title":"Agent","rows":[{"card":"Who works","key":"model","label":"Model","control":"text","placeholder":"mentat's default","suggest":"models","fixed":[""],"description":"Blank uses mentat's default","value":"","defaultValue":"","userSet":false,"workspaceSet":false},{"card":"Who works","key":"reviewer","label":"Reviewer","control":"text","placeholder":"auto","suggest":"models","fixed":["auto","off"],"description":"A second model checks each diff","value":"auto","defaultValue":"auto","userSet":false,"workspaceSet":false},{"card":"Who works","key":"orchestrator","label":"Orchestrator","control":"toggle","description":"A conductor plans, workers do steps","value":true,"defaultValue":true,"userSet":true,"workspaceSet":false},{"card":"Who works","key":"workerWorktrees","label":"Worker worktrees","control":"toggle","description":"Each worker on its own branch","value":true,"defaultValue":true,"userSet":false,"workspaceSet":false},{"card":"How it edits","key":"autoEdit","label":"Apply edits without asking","control":"toggle","description":"Skip the diff card","value":false,"defaultValue":false,"userSet":false,"workspaceSet":false},{"card":"How it edits","key":"autoChecks","label":"Check after edits","control":"toggle","description":"Run tests after edits, fix failures","value":true,"defaultValue":true,"userSet":false,"workspaceSet":false},{"card":"How it edits","key":"attribution","label":"Sign commits","control":"toggle","description":"Add mentat as co-author","value":true,"defaultValue":true,"userSet":false,"workspaceSet":false}]},{"id":"access","title":"Access","rows":[{"card":"Commands","key":"allowCommands","label":"Allowed commands","control":"chips","placeholder":"e.g. docker compose ps","description":"Run without asking","value":["git","ls","cat","grep","find","sed","python3","pytest","node","npm test","make","docker compose ps","curl","echo","cp","mkdir","touch","env"],"defaultValue":[],"userSet":true,"workspaceSet":false},{"control":"action","card":"Commands","action":"rules","label":"Approved commands","description":"What you allowed from a card","button":"Manage","icon":"list","key":"action:rules","model":""},{"control":"action","card":"Reach","action":"add_folder","label":"Readable folders","description":"Folders outside the project to read","button":"Add","icon":"folder","key":"action:add_folder","model":""},{"control":"action","card":"Reach","action":"trust_env","label":".env values","description":"Values mentat may see unmasked","button":"Choose","icon":"key","key":"action:trust_env","model":""},{"control":"action","card":"Reach","action":"auto_presets","label":"Auto presets","description":"Your own Auto modes","button":"Edit","icon":"edit","key":"action:auto_presets","model":""}]},{"id":"project","title":"Project","rows":[{"control":"action","card":"Rules","action":"profile","label":"Profile","description":"A specialist role for this project","button":"Choose","icon":"person","key":"action:profile","model":""},{"control":"action","card":"Rules","action":"agent_rules","label":"Agent rules","description":"Rules mentat always follows","button":"Edit","icon":"edit","key":"action:agent_rules","model":""},{"control":"action","card":"Rules","action":"init","label":"Project rules","description":"Write .mentat/rules.md from the code","button":"Generate","icon":"spark","key":"action:init","model":""},{"control":"action","card":"Chat","action":"starters","label":"Starters","description":"Quick prompts in the + menu","button":"Edit","icon":"edit","key":"action:starters","model":""},{"card":"Chat","key":"historyKeep","label":"Keep chats","control":"segmented","description":"","options":[{"value":"forever","about":"Never delete"},{"value":"90 days","about":"Older deleted"},{"value":"30 days","about":"Older deleted"},{"value":"7 days","about":"Older deleted"}],"value":"forever","defaultValue":"forever","userSet":false,"workspaceSet":false},{"card":"Look","key":"railStyle","label":"Turn rail","control":"segmented","preview":"rail","description":"","options":[{"value":"line","about":"Thin line"},{"value":"sandworm","about":"Pulsing worm"},{"value":"dots","about":"Minimal dots"}],"value":"line","defaultValue":"line","userSet":false,"workspaceSet":false}]},{"id":"models","title":"Models","rows":[{"control":"service","card":"llama.cpp","action":"start","label":"llama.cpp","description":"","key":"action:start","ollama":{"known":true,"running":true,"loaded":["qwen3.8:27b-q3"]},"model":""},{"control":"unload","card":"llama.cpp","action":"unload","label":"Unload model","description":"Free GPU memory until next prompt","button":"Unload","icon":"eject","key":"action:unload","ollama":{"known":true,"running":true,"loaded":["qwen3.8:27b-q3"]},"model":""},{"control":"action","card":"llama.cpp","action":"remove_model","label":"Remove model","description":"Delete a model to free disk","button":"Remove","icon":"trash","danger":true,"key":"action:remove_model","model":""},{"card":"Sources","info":"sources","label":"Model sources","description":"Tried left to right","control":"sources","key":"info:sources","options":[{"value":"docker","label":"Docker Hub"},{"value":"ollama","label":"Ollama"},{"value":"hf","label":"Hugging Face"}],"value":["docker","ollama","hf"],"locked":false}]},{"id":"build","title":"Build","rows":[{"control":"prs","card":"Try a PR","action":"try_pr","label":"Try a PR","description":"Installs into a separate mentat dev window. Contacts GitHub.","key":"action:try_pr","model":""},{"control":"action","card":"mentat","action":"update","label":"Update mentat","description":"","button":"Update","icon":"download","key":"action:update","model":""},{"card":"mentat","key":"command","label":"mentat CLI","control":"text","placeholder":"mentat","mono":true,"description":"","value":"mentat","defaultValue":"mentat","userSet":false,"workspaceSet":false},{"card":"mentat","info":"version","label":"Version","control":"version","key":"info:version","value":"0.2.736","agentVersion":"0.2.736","description":"Agent and extension"}]}],"hasWorkspace":true,"models":["qwen3.8:27b-q3","gemma4:12b"]};
  const PRS = { type: "prs", prs: [[482, "Install git in WSL when missing", "claude/wsl-git", 2], [479, "Show workers as one compact line", "claude/worker-line", 5], [470, "Schema calls for small workers", "claude/schema-calls", 26]]
    .map(([number, title, branch, hours]) => ({ number, title, branch, sha: "b", ci: "pass", updated: new Date(Date.now() - hours * 36e5).toISOString() })), current: { label: "main" } };
  const BACK = '<button id="setBack" class="bar-btn" data-tip="Back to chat" aria-label="Back to chat"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M10 3.5 5.5 8l4.5 4.5"/></svg></button>';
  // Only what changes against the shipped page: one 36 px bar in the strip the other pages use, Back first, and rows
  // that keep their control beside the label when narrow, so no tab scrolls.
  const CHANGES = `
    html, body { height: 100%; } body { background: var(--vscode-sideBar-background); }
    .wrap { max-width: none; } #sections { max-width: 1240px; margin: 0; }
    .bar { height: 36px; gap: 6px; padding: 0 10px 0 8px; background: var(--vscode-sideBar-background); margin-bottom: 14px; }
    #setBack { position: relative; width: 22px; height: 22px; border-radius: 4px; } #setBack svg { width: 14px; height: 14px; }
    body.needs #setBack { color: var(--mode-ink); }
    body.needs #setBack::after { content: ""; position: absolute; top: 1px; right: 0; width: 6px; height: 6px; border-radius: 50%; background: var(--mode-accent); }
    .tab { height: 26px; } .tab[aria-selected="true"]::after { bottom: -5px; }
    .bar-btn { width: 26px; height: 26px; } .bar-btn.strong { border-color: transparent; }
    body.wide .bar { padding-right: 74px; } body.wide.noleft .bar { padding-left: 68px; }
    @media (max-width: 560px) {
      .wrap { padding: 0 10px 10px; } .bar { margin: 0 -10px 10px; padding: 0 8px 0 6px; gap: 4px; }
      .tabs { gap: 2px; } .tab { padding: 0 6px; } .tab[aria-selected="true"]::after { left: 4px; right: 4px; }
      .bar-end { gap: 0; } .bar-btn { width: 24px; }
      .status { position: absolute; right: 8px; height: 26px; line-height: 26px; background: var(--vscode-sideBar-background); width: 74px; pointer-events: none; }
      .section { gap: 8px; } .card h2 { padding: 7px 10px 2px; }
      .row { grid-template-columns: minmax(0, 1fr) auto; min-height: 36px; padding: 4px 10px; column-gap: 8px; }
      .row.wide { grid-template-columns: minmax(0, 1fr); padding-bottom: 8px; }
      .label { flex-wrap: nowrap; } .combo, .combo .text, .text { width: 140px; } #sec-build .text { width: 110px; }
      .row.wide .seg, .pills, .chips-add { margin-top: 4px; } .chips { padding: 6px; gap: 4px; } .act { min-width: 84px; padding: 0 8px; }
      .seg-wrap { flex-wrap: nowrap; gap: 0 8px; } .seg-wrap .seg { flex-direction: column; align-items: stretch; } .preview { width: 110px; margin: 4px 0 0 auto; }
      .pr-branch, .pr-age { display: none; } .pr-opt { gap: 6px; } .pr-num { width: 30px; }
    }`;
  const page = document.createElement("iframe");
  page.id = "settingsPage"; page.title = "Settings";
  document.body.appendChild(page);
  const doc = page.contentDocument, win = page.contentWindow;
  const input = document.getElementById("input"), body = document.body;
  const shared = [...document.querySelectorAll("style")].filter((s) => s.id !== "settingsInside").map((s) => s.textContent).filter((t) => /--vscode-sideBar-background\s*:|--m-spice\s*:|\.turn-dot\b/.test(t) && !/\.composer-card/.test(t)).join("\n");
  win.acquireVsCodeApi = () => { let kept = {}; return { getState: () => kept, setState: (s) => (kept = s), postMessage: (m) => {
    if (m.type === "ready") win.postMessage(STATE, "*");
    if (m.type === "pr_list") win.postMessage(PRS, "*");
    if (m.type === "set") win.postMessage({ type: "saved" }, "*");
  } }; };
  doc.documentElement.className = document.documentElement.className;
  doc.head.innerHTML = "<style></style><style></style><style></style>";
  [shared.replace(/width: (300px|100%);/g, ""), sheet, CHANGES].forEach((t, i) => { doc.head.children[i].textContent = t; });
  doc.body.innerHTML = '<main class="wrap"><header class="bar">' + BACK + '<nav class="tabs" id="secNav" role="tablist"></nav><span class="status" id="status"></span><span class="bar-end" id="barEnd"></span></header><div id="sections"></div></main>';
  const run = doc.createElement("script"); run.textContent = code; doc.body.appendChild(run);
  // The few controls that need the editor (a file to edit by hand) say so with one icon.
  const OUT = '<svg class="leaves" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9.5 2.8h3.7v3.7M13.2 2.8 7.8 8.2M11.5 9.8v3.4H2.8V4.5h3.4"/></svg>';
  const mark = () => {
    const ws = doc.getElementById("openWsJson"), json = doc.getElementById("openUserJson");
    if (ws) { ws.remove(); json.dataset.tip = "settings.json in the editor"; json.setAttribute("aria-label", json.dataset.tip); }  // one button; it asks user or workspace
    for (const k of ["agent_rules", "auto_presets", "starters"]) {
    const b = doc.querySelector(`[id="set-action:${k}"] .act`);
    if (b && !b.querySelector(".leaves")) { b.querySelector("svg").remove(); b.insertAdjacentHTML("afterbegin", OUT); b.dataset.tip = "Opens in the editor"; }
  } };
  const look = () => {
    mark();
    doc.body.className = [...body.classList].filter((c) => /^(vscode-|m-)/.test(c)).join(" ");
    doc.body.classList.toggle("wide", innerWidth >= 1200);
    doc.body.classList.toggle("noleft", body.classList.contains("fs-noleft"));
    const needs = Boolean(document.querySelector("#log .card-actions button:not(:disabled)")), back = doc.getElementById("setBack");
    doc.body.classList.toggle("needs", needs);
    back.dataset.tip = needs ? "Back: mentat needs you" : "Back to chat"; back.setAttribute("aria-label", back.dataset.tip);
  };
  new MutationObserver(look).observe(body, { attributes: true });
  new MutationObserver(look).observe(document.getElementById("log"), { childList: true, subtree: true });
  const show = (on) => { body.classList.toggle("set-open", on); look(); if (on) doc.querySelector('.tab[aria-selected="true"]').focus(); else input.focus(); };
  const isOpen = () => body.classList.contains("set-open");
  doc.getElementById("setBack").onclick = () => show(false);
  doc.addEventListener("keydown", (e) => { if (e.key === "Escape" && !doc.querySelector(".combo.open")) show(false); }, true);
  // On the left: Settings opens it and closes it, everything else there leaves it. The open chat's row only goes back.
  document.getElementById("fsPane").addEventListener("click", (e) => {
    const row = e.target.closest(".fs-row"); if (!row) return;
    if (row.id === "fsSet") { e.stopPropagation(); show(!isOpen()); }
    else if (isOpen() && !(body.classList.contains("busy") && row.dataset.sid)) { if (row.classList.contains("on")) e.stopPropagation(); show(false); }
  }, true);
  window.__settings = { show, tab: (n) => doc.querySelectorAll("#secNav .tab")[n].click(), doc,
    over: () => doc.scrollingElement.scrollHeight - win.innerHeight, wider: () => doc.scrollingElement.scrollWidth - win.innerWidth };
})();
