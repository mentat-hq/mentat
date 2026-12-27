// mentat UI check: run JSON recipes against the real webview + real agent + scripted fake model.
// Headless only, 127.0.0.1 only, no npm packages.
//
//   node scripts/uicheck/run.mjs scripts/uicheck/recipes/*.json [--theme dark,light] [--out DIR] [--keep]
// --page runs the recipes on mentat's own page (`mentat web`, page_start.mjs) and not on serve.py's stand-in for VS Code.
//   node scripts/uicheck/run.mjs --page scripts/uicheck/recipes/*.json [--jobs N]
// --rest-in-panel (with --page) runs the recipes with "pageSkip" on serve.py instead of leaving them out, as CI does.
// Recipe "page": true runs on the page also without --page, and may not {"sleep"}: it waits for a state the page reports.
// On the page the theme is the browser's light or dark, motion is reduced (recipe "motion": true keeps it), {"host"}
// messages (also window.postMessage) reach the page as mentat's do (host.js) and {"reload"} reloads the tab. "pageSkip": "why" leaves a recipe out.
// Recipe "mute": ["hosts"] keeps these messages of the panel from mentat on the page (serve.py drops them), for a recipe
// that plays the answer itself with {"host"}: mentat's own answer would replace it.
// Recipe "sizes": ["1440x900", "700x800"] runs it in a window of each size.
//
// Recipe: { "name", "model": {fake_ollama script}, "steps": [...], "fixed": ["#composerCard"] }
// Steps (one key each, plus optional "timeout" ms):
//   {"send": "text"}            type into the composer and send (queues if a run is going)
//   {"stop": true}              press Stop
//   {"clickCard": "Run"}        press the newest enabled card button starting with that label
//   {"click": "css selector"}   click an element
//   {"press": "Send next"}      click the first visible enabled button whose text starts with that
//   {"wait": "expr"}            wait until expr is true (default 10 s). expr sees s = __mentat.state()
//   {"assert": "expr", "msg"}   fail the recipe if expr is false
//   {"shot": "name"}            screenshot -> OUT/<recipe>-<theme>-<name>.png
//   {"settle": true}            wait until what is under way has run: two frames drawn, no animation or transition left to end
//   {"sleep": ms}                only to check that nothing changes meanwhile, or for a time rule of mentat's own; not in a page recipe
//   {"release": "name"}         let a fake model reply go on that waits at {"hold": "name"} (fake_ollama.py)
//   {"attachImage": {"name": "a.png", "b64": "..."}}  attach an image via attach_image message
//   {"reload": true}            reload the webview page and wait for it to reconnect
//   {"host": {...}}             deliver a message to the webview as if the extension host sent it
//   {"key": "ArrowUp"}          a real key press on the focused element (ArrowUp, ArrowDown; "shift": true holds Shift)
//   {"mouse": "#sel"}           a real mouse click; "times": 2 double-clicks, "to": "#b" drags there
//   {"type": ["#sel", "text"]}  set an input's value (then use click/press to submit)
// Recipe "width": 900 makes the panel that wide (a maximized sidebar); the default is a 300 px sidebar.
// Recipe "widths": [300, 640] runs it at each of these widths, unless --width says otherwise.
// Recipe "orchestrator": true runs the agent in conductor + worker mode (both roles use the fake model).
// Recipe "files": {"path": "text"} are written into the test workspace first (e.g. .mentat/starters/x.md).
// Recipe "inject": ["x.css", "x.js"] (paths next to the recipe) are added to the panel once it loads: a
// proposal mockup drawn on top of the real panel (scripts/mockups/proposals/, docs/mockups.md).
// Mockup options: --width 300,420,640 runs each recipe at each panel width (a recipe "width" wins), tagged
// -wNNN when there are several; --height N; --regions saves the named regions at every shot (OUT/<tag>-<shot>.regions.json, for
// scripts/mockups/fidelity.py); --root DIR serves the panel and agent from another checkout.
// Built-in checks after every step: page errors, and "fixed" elements (default: the composer) must not
// move or resize (layout shift). Exit code 1 if anything failed. Report: OUT/report.json.
import { spawn, execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { engineEnv, homeEnv, writePrefill, REAL_MODEL } from "./engine_env.mjs";
import { mouseStep } from "./mouse.mjs";
import net from "node:net";
import { ADDRESS, anyPort, pageHome, python } from "./page_start.mjs";

const HERE = path.dirname(new URL(import.meta.url).pathname);
const argv = process.argv.slice(2);
const opt = (name, dflt) => { const i = argv.indexOf(name); if (i < 0) return dflt; const v = argv[i + 1]; argv.splice(i, 2); return v; };
const flag = (name) => { const i = argv.indexOf(name); if (i < 0) return false; argv.splice(i, 1); return true; };
const themes = opt("--theme", "dark,light").split(",");
const outDir = path.resolve(opt("--out", path.join(os.tmpdir(), "mentat-uicheck")));
const baselineDir = opt("--baseline", "");
const updateBaselines = flag("--update-baselines");
const diffThreshold = Number(opt("--threshold", "1.5"));
const keep = flag("--keep");
const pageFlag = flag("--page");
const restInPanel = flag("--rest-in-panel");
const widthOpt = opt("--width", "");
const widths = widthOpt ? widthOpt.split(",").map(Number) : [0];
const pageHeight = Number(opt("--height", "720"));
const dumpRegions = flag("--regions");
const jobsOpt = opt("--jobs", "");
const shardOpt = opt("--shard", "");
const rootOpt = opt("--root", "");
if (rootOpt) process.env.MENTAT_UICHECK_ROOT = path.resolve(rootOpt);
const { regionsJS } = await import(path.join(HERE, "..", "mockups", "regions.mjs"));
const recipes = argv;
if (!recipes.length) { console.error("usage: run.mjs RECIPE.json... [--theme dark,light] [--out DIR]"); process.exit(2); }
fs.mkdirSync(outDir, { recursive: true });
// The Solid views run in Solid's development build here, once its tools are installed. CI insists on it.
const UI = path.join(HERE, "..", "..", "ui");
if (!rootOpt && fs.existsSync(path.join(UI, "node_modules"))) {
  process.env.MENTAT_UICHECK_VIEWS = path.join(outDir, "solid-dev");
  execFileSync(process.execPath, [path.join(UI, "build.mjs"), "--dev", process.env.MENTAT_UICHECK_VIEWS], { stdio: "inherit" });
} else if (!rootOpt && process.env.MENTAT_UICHECK_SOLID_DEV) {
  console.error("ui/node_modules is missing: npm ci --ignore-scripts --prefix ui"); process.exit(2);
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const pickPort = () => new Promise((r) => { const s = net.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => r(p)); }); });
// A picked port is free again until its server starts, so the system can hand it out twice. The second server
// then fails to start and its recipe loads the first one's panel. Ports stay in the set for the whole run.
const usedPorts = new Set();
async function freePort() {
  let p;
  do { p = await pickPort(); } while (usedPorts.has(p));
  usedPorts.add(p);
  return p;
}
const children = [];
const activeTemps = new Set();
function rmTemp(p) {
  try {
    fs.rmSync(p, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
    activeTemps.delete(p);
  } catch {}
}
function cleanupTemps() {
  for (const p of [...activeTemps]) rmTemp(p);
}
process.on("exit", cleanupTemps);
let stopping = false;
for (const [sig, code] of [["SIGINT", 130], ["SIGTERM", 143], ["SIGHUP", 129]]) {
  process.on(sig, async () => {
    if (stopping) return;  // closing takes a second, 14 s at most; a second Ctrl+C must not cut it short
    stopping = true;
    await Promise.all([...openBrowsers].map(closeBrowser));
    for (const c of children) { try { c.kill("SIGKILL"); } catch {} }
    cleanupTemps();
    process.exit(code);
  });
}
// said: what it printed, read so that a full pipe never stops it
const start = (cmd, args, opts = {}) => {
  const p = spawn(cmd, args, { stdio: ["ignore", "pipe", "pipe"], ...opts });
  p.said = "";
  for (const s of [p.stdout, p.stderr]) s.on("data", (d) => { p.said = (p.said + d).slice(-4000); });
  children.push(p);
  return p;
};
const waitHttp = async (url, ms = 15000) => { const t = Date.now() + ms; while (Date.now() < t) { try { const r = await fetch(url); await r.arrayBuffer().catch(() => {}); if (r.ok) return r; } catch {} await sleep(150); } throw new Error("no answer from " + url); };

// ---------- a tiny CDP client ----------
function findChrome() {
  for (const c of [process.env.MENTAT_UICHECK_CHROME, "/snap/bin/chromium", "/usr/bin/chromium", "/usr/bin/chromium-browser",
    "/usr/bin/google-chrome", "/usr/bin/microsoft-edge", "C:/Program Files/Google/Chrome/Application/chrome.exe"]) {
    if (c && fs.existsSync(c)) return c;
  }
  throw new Error("no Chromium/Chrome found; set MENTAT_UICHECK_CHROME");
}
function profileBaseDir(chromePath) {
  let isSnap = chromePath.startsWith("/snap/");
  if (!isSnap) {
    try { isSnap = path.basename(fs.realpathSync(chromePath)) === "snap"; } catch {}
  }
  if (!isSnap) {
    try {
      if (fs.statSync(chromePath).size < 16384) {
        isSnap = /\/snap\/bin\/|\bsnap\s+run\b/.test(fs.readFileSync(chromePath, "utf8"));
      }
    } catch {}
  }
  if (isSnap) {
    // Snap Chromium runs in a private /tmp mount namespace, so /tmp profiles leak inside
    // /tmp/snap-private-tmp/snap.chromium/tmp where host rmSync cannot see them; ~/snap/<name>/common is shared.
    const snapName = chromePath.startsWith("/snap/bin/") ? path.basename(chromePath) : "chromium";
    const snapCommon = path.join(os.homedir(), "snap", snapName, "common");
    try { fs.mkdirSync(snapCommon, { recursive: true }); return snapCommon; } catch {}
  }
  return os.tmpdir();
}
// Every browser that was started and not closed yet, as { port, chromeProc, prof }.
const openBrowsers = new Set();
const hasExited = (p) => p.exitCode !== null || p.signalCode !== null || p.pid === undefined;
// Asks the browser to close over its own debug port and kills it only if that fails: Chromium can be a snap, and
// a kill from a Claude session was refused there, which left 18 browsers open (#797).
async function closeBrowser(b) {
  const { port, chromeProc, prof } = b;
  const exited = hasExited(chromeProc) ? Promise.resolve() : new Promise((r) => chromeProc.once("exit", r));
  let ws, step = "http";  // how far asking got, for the message below
  const t0 = Date.now();
  const ask = async () => {
    await waitHttp(`http://127.0.0.1:${port}/json/version`, 2500);  // it may still be starting
    const v = await (await fetch(`http://127.0.0.1:${port}/json/version`)).json();
    step = "ws";
    ws = new WebSocket(v.webSocketDebuggerUrl);
    await new Promise((r, j) => { ws.onopen = r; ws.onerror = () => j(new Error("websocket error")); });
    ws.onmessage = (e) => { step = "answered " + e.data; };
    ws.send(JSON.stringify({ id: 1, method: "Browser.close" }));
    step = "sent";
    await exited;
  };
  if (!hasExited(chromeProc)) await Promise.race([ask().catch((e) => { step += " failed: " + e.message; }), sleep(12000)]);  // a busy CI machine needed over 3 s
  try { ws?.close(); } catch {}
  if (!hasExited(chromeProc)) {
    console.error(`browser not closed by asking: ${step} after ${Date.now() - t0} ms`);
    try { chromeProc.kill("SIGKILL"); } catch {}
    await Promise.race([exited, sleep(1000)]);
    if (!hasExited(chromeProc)) console.error(`WARNING: a headless browser is still running (pid ${chromeProc.pid}, debug port ${port})`);
  }
  openBrowsers.delete(b);
  rmTemp(prof);
}
async function launchChrome() {
  if (stopping) await new Promise(() => {});  // Ctrl+C is closing the others: start no new one
  const port = await freePort();
  const chromePath = findChrome();
  const prof = fs.mkdtempSync(path.join(profileBaseDir(chromePath), "mentat-uicheck-prof-"));
  activeTemps.add(prof);
  const chromeProc = start(chromePath, ["--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
    `--remote-debugging-port=${port}`, `--user-data-dir=${prof}`,
    "--no-first-run", "--no-default-browser-check", "--hide-scrollbars", "about:blank"]);
  const browser = { port, chromeProc, prof };
  openBrowsers.add(browser);
  let chromeErr = "";
  chromeProc.stderr.on("data", (d) => { chromeErr = (chromeErr + d.toString()).slice(-800); });
  try {
    // A cold Chrome on a GitHub runner has taken 30+ s to open its debug port (CI failed twice on Dec 17 with
    // "no answer from .../json/version" while Chrome was still starting), so wait 60 s.
    await waitHttp(`http://127.0.0.1:${port}/json/version`, 60000);
    return browser;
  } catch (e) {
    await closeBrowser(browser);
    throw new Error(`${e.message}${chromeErr ? "\nchrome stderr: " + chromeErr.trim() : ""}`);
  }
}
async function openBrowser() {
  let launched;
  try {
    launched = await launchChrome();
  } catch (e) {
    console.error(`Chrome did not start (${e.message.split("\n")[0]}); trying once more on a new port`);
    launched = await launchChrome();
  }
  const { port } = launched;
  try {
    const targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
    const page = targets.find((t) => t.type === "page");
    const ws = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
    let id = 0; const pend = new Map(); const events = [];
    ws.onmessage = (e) => {
      const d = JSON.parse(e.data);
      if (d.id && pend.has(d.id)) { pend.get(d.id)(d); pend.delete(d.id); }
      else if (d.method) events.push(d);
    };
    const cdp = (method, params = {}) => new Promise((r) => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
    const evaluate = async (expr) => {
      const r = await cdp("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true });
      if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || "evaluate failed");
      return r.result?.result?.value;
    };
    await cdp("Runtime.enable"); await cdp("Page.enable"); await cdp("Log.enable");
    await cdp("Emulation.setDeviceMetricsOverride", { width: 300, height: 720, deviceScaleFactor: 1, mobile: false });
    const close = async () => {
      try { ws.close(); } catch {}
      await closeBrowser(launched);
    };
    return { cdp, evaluate, events, close };
  } catch (e) {
    await closeBrowser(launched);
    throw e;
  }
}

function pageErrors(events) {
  const out = [];
  for (const e of events.splice(0)) {
    if (e.method === "Runtime.exceptionThrown") out.push("exception: " + (e.params.exceptionDetails.exception?.description || e.params.exceptionDetails.text).split("\n")[0]);
    if (e.method === "Runtime.consoleAPICalled" && e.params.type === "error") out.push("console.error: " + e.params.args.map((a) => a.value ?? a.description).join(" "));
    // Solid's development build names a value that would never update on the page (the shipped build is silent).
    if (e.method === "Runtime.consoleAPICalled" && e.params.type === "warning") out.push("console.warn: " + e.params.args.map((a) => a.value ?? a.description).join(" "));
  }
  return out;
}

// Phase 2 computed UI checks: viewport overflow, control overlap, and WCAG contrast.
const COMPUTED_CHECK_JS = `(() => {
  const issues = [];
  const vw = window.innerWidth;
  const vis = (el) => {
    if (!el) return false;
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== "hidden" && cs.display !== "none" && Number(cs.opacity) > 0.05;
  };
  // 1. Viewport horizontal overflow on composer and cards
  for (const q of ["#composerCard", ".mode-strip", ".card"]) {
    for (const el of document.querySelectorAll(q)) {
      if (!vis(el)) continue;
      const r = el.getBoundingClientRect();
      if (r.right > vw + 2 || r.left < -2) {
        issues.push("overflow: " + q + " [" + Math.round(r.left) + ".." + Math.round(r.right) + "] > vw " + vw);
      }
    }
  }
  // 2. Overlap between sibling controls in .composer-bar and .mode-seg
  for (const q of [".composer-bar", ".mode-seg"]) {
    const box = document.querySelector(q);
    if (!vis(box)) continue;
    const kids = Array.from(box.children).filter(vis).map((el) => ({ el, r: el.getBoundingClientRect() }));
    for (let i = 0; i < kids.length; i++) {
      for (let j = i + 1; j < kids.length; j++) {
        const a = kids[i].r, b = kids[j].r;
        const ox = Math.min(a.right, b.right) - Math.max(a.left, b.left);
        const oy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
        if (ox > 2 && oy > 2) issues.push("overlap in " + q + " (" + Math.round(ox) + "x" + Math.round(oy) + "px)");
      }
    }
  }
  // 3. Contrast check on key readable text (WCAG >= 3.0)
  const parseRgba = (s) => {
    const m = /rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)(?:,\\s*([\\d.]+))?\\)/.exec(s || "");
    return m ? [+m[1], +m[2], +m[3], m[4] === undefined ? 1 : +m[4]] : null;
  };
  const lum = ([r, g, b]) => {
    const f = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const effBg = (el) => {
    let cur = el;
    while (cur && cur.nodeType === 1) {
      const c = parseRgba(getComputedStyle(cur).backgroundColor);
      if (c && c[3] > 0.6) return c;
      cur = cur.parentElement;
    }
    return document.body.classList.contains("vscode-light") ? [255, 255, 255, 1] : [30, 30, 30, 1];
  };
  for (const q of [".msg.user", ".msg.assistant", ".mode-seg button.active"]) {
    const el = document.querySelector(q);
    if (!vis(el) || !el.textContent.trim()) continue;
    const fg = parseRgba(getComputedStyle(el).color);
    const bg = effBg(el);
    if (fg && bg) {
      const l1 = lum(fg), l2 = lum(bg);
      const ratio = (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
      if (ratio < 3.0) issues.push("low contrast on " + q + ": " + ratio.toFixed(2));
    }
  }
  return issues;
})()`;

function checkBaseline(shotFile, tag, shotName, failures) {
  const bDir = baselineDir ? path.resolve(baselineDir) : path.join(HERE, "baselines");
  if (updateBaselines) {
    fs.mkdirSync(bDir, { recursive: true });
    fs.copyFileSync(shotFile, path.join(bDir, `${tag}-${shotName}.png`));
    return;
  }
  const baseFile = path.join(bDir, `${tag}-${shotName}.png`);
  if (!fs.existsSync(baseFile)) return;
  try {
    execFileSync("python3", [path.join(HERE, "pngdiff.py"), baseFile, shotFile, "--threshold", String(diffThreshold)], { encoding: "utf8" });
  } catch (e) {
    const out = (e.stdout || "").trim();
    failures.push(`pixel diff > ${diffThreshold}% for ${tag}-${shotName}: ${out || e.message}`);
  }
}

// What the page has in a check and not in use, added by the browser before any of the page's scripts (its own policy
// refuses inline ones). __sent: what the panel sent, as serve.py's shim keeps it, by wrapping what host.js gives the panel.
// window.postMessage: host.js drops the browser's own messages, so a recipe's arrive as host.js hands on mentat's.
const sentScript = (mute) => `(() => {
  const mute = ${JSON.stringify(mute)};
  let make;
  window.__sent = [];
  window.__mentatTest = { console: [] };
  addEventListener("error", (e) => window.__mentatTest.console.push("error: " + e.message));
  window.postMessage = (data) => { const copy = structuredClone(data); setTimeout(() => dispatchEvent(new MessageEvent("message", { data: copy }))); };
  Object.defineProperty(window, "acquireVsCodeApi", { configurable: true, get: () => make, set: (f) => {
    make = () => { const api = f(); return { ...api, postMessage(msg) {
      const m = JSON.parse(JSON.stringify(msg));
      if (m.type !== "chats") window.__sent.push(m);
      if (!mute.includes(m.type)) api.postMessage(msg);
    } }; };
  } });
})()`;

// What a step started has run: messages the page posted to itself, two drawn frames (scroll, resize observers), and every
// animation or transition that has an end.
const SETTLED = `new Promise((r) => setTimeout(() => requestAnimationFrame(() => requestAnimationFrame(() =>
  r(document.getAnimations().every((a) => a.playState !== "running" || a.effect.getComputedTiming().endTime === Infinity))))))`;

// ---------- one recipe in one theme ----------
async function runOne(recipe, theme, browser, { w: width, h }) {
  const page = (pageFlag && !recipe.pageSkip) || !!recipe.page;
  const panelW = width || recipe.width || 300, panelH = h || pageHeight;
  const tag = `${recipe.name}-${theme}` + (recipe.sizes?.length > 1 ? `-${panelW}x${panelH}` : widths.length > 1 ? `-w${panelW}` : "");
  const work = fs.mkdtempSync(path.join(os.tmpdir(), "mentat-uicheck-ws-"));
  const workData = path.resolve(work) + "-data";
  if (!keep) {
    activeTemps.add(work);
    activeTemps.add(workData);
  }
  fs.writeFileSync(path.join(work, "README.md"), "# uicheck workspace\n");
  fs.writeFileSync(path.join(work, ".fake-model.json"), JSON.stringify(recipe.model || { turns: [] }));
  // Recipe "files": { "relative/path": "content" } written into the workspace before the panel starts.
  for (const [rel, content] of Object.entries(recipe.files || {})) {
    const dest = path.join(work, rel);
    if (!dest.startsWith(work + path.sep)) continue;
    fs.mkdirSync(path.dirname(dest), { recursive: true });
    fs.writeFileSync(dest, content);
  }
  // Recipe "git": true makes the workspace a git repo with one commit (worktrees, checkpoints).
  if (recipe.git) {
    const g = (...a) => execFileSync("git", a, { cwd: work, stdio: "ignore" });
    g("init", "-q", "-b", "main");
    g("config", "user.name", "uicheck");
    g("config", "user.email", "uicheck@localhost");
    fs.writeFileSync(path.join(work, ".gitignore"), ".fake-model.json\n.fake-requests.jsonl\n.uicheck-agent.log\n__pycache__/\n");
    g("add", "-A");
    g("commit", "-q", "-m", "init");
  }
  const oport = await freePort(), wport = page ? 0 : await freePort();
  // Recipe "real": true talks to this machine's real llama.cpp (127.0.0.1:11435) with recipe.model.model, e.g. gemma4:12b.
  // Only for manual runs on a machine with the model (scripts/uicheck/real/); CI has no model.
  const model = recipe.real ? { kill() {} } : start("python3", [path.join(HERE, "fake_ollama.py"), path.join(work, ".fake-model.json"), "--port", String(oport),
    "--log", path.join(work, ".fake-requests.jsonl")]);
  const modelUrl = recipe.real ? REAL_MODEL : `http://127.0.0.1:${oport}`;
  await waitHttp(`${modelUrl}/health`);
  const root = process.env.MENTAT_UICHECK_ROOT || path.join(HERE, "..", ".."), home = path.join(workData, "home");
  if (recipe.prefill) writePrefill(home, work, recipe.prefill);
  const name = (recipe.model && recipe.model.model) || "fake:1b";
  let panel, pageUrl;
  if (page) {
    fs.mkdirSync(workData, { recursive: true });
    const env = pageHome(root, home, work, { model: name, orchestrator: !!recipe.orchestrator, workerWorktrees: !!recipe.worktrees }, modelUrl, recipe.real);
    // not started in the workspace: a recipe's files must not be read as Python modules
    // serve.py's Hands-off menu offers the workspace alone, and recipes count on that
    fs.rmSync(path.join(home, "Downloads"), { recursive: true, force: true });
    panel = start(python(root), anyPort(work), { cwd: workData, env: { ...process.env, ...env, ...(recipe.env || {}) } });
  } else {
    panel = start("python3", [path.join(HERE, "serve.py"), "--port", String(wport), "--dir", work, "--model", name]
      .concat(recipe.orchestrator ? ["--orchestrator"] : []).concat(recipe.worktrees ? ["--worktrees"] : []),
      { env: { ...process.env, ...homeEnv(home, recipe.real), ...engineEnv(root, modelUrl, recipe.real), ...(recipe.real ? {} : { MENTAT_NO_GPU_PROBE: "1" }), ...(recipe.env || {}) } });  // recipe "env": e.g. MENTAT_HW=cpu to show a hardware tier
    pageUrl = `http://127.0.0.1:${wport}/?theme=${theme}` + (panelW !== 300 ? "&wide=1" : "");
    await waitHttp(pageUrl);
  }
  const { cdp, evaluate, events } = browser;
  events.splice(0);
  let added;
  await cdp("Emulation.setDeviceMetricsOverride", { width: panelW, height: panelH, deviceScaleFactor: 1, mobile: false });
  const failures = [], shots = [];
  let label = "start";
  const fixed = recipe.fixed || ["#composerCard"];
  const QS = "((x) => document.querySelector(x))";
  // The box is in the middle of the new chat screen and at the bottom of a chat. That one move is by design (issue 721): the
  // first message's slide is waited out, and their height on screen is only compared while the panel stays on the same one of the two.
  // Both are read in one go, so a chat that opens in between cannot mix them up.
  const rects = () => evaluate(`(async () => { const w = ${QS}("body > .composer-wrap"); await Promise.all((w ? w.getAnimations() : []).map((a) => a.finished.catch(() => 0)));
    return JSON.stringify({ start: !!${QS}("#log > .welcome"), boxes: ${JSON.stringify(fixed)}.map((q) => { const e = ${QS}(q); if (!e) return null; const r = e.getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)]; }) }); })()`).then(JSON.parse);
  const state = (expr) => `(() => { const s = window.__mentat.state(); return (${expr}); })()`;
  let thrown = "";  // what the last try of a wait threw, for its failure
  const waitFor = async (expr, ms) => {
    const t = Date.now() + ms;
    thrown = "";
    while (Date.now() < t) { try { if (await evaluate(state(expr))) return true; thrown = ""; } catch (e) { thrown = String(e.message || e).split("\n")[0]; } await sleep(100); }
    return false;
  };
  // The panel is there, knows mentat's model and, on the page, stands still.
  const loaded = async (ms) => {
    if (!(await waitFor(page ? "!window.__old && !document.body.classList.contains('boot') && s.messages !== undefined" : "s.messages !== undefined", ms))) return false;
    await waitFor(`${QS}('#modelBadge').textContent.length > 0`, 8000);
    await evaluate("window.__mentat.pin && window.__mentat.pin()");
    if (page) await waitFor("window.__mentat.quiet(300)", 8000);
    return true;
  };
  try {
    if (page) {
      await cdp("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: theme }, { name: "prefers-reduced-motion", value: recipe.motion ? "no-preference" : "reduce" }] });
      added = (await cdp("Page.addScriptToEvaluateOnNewDocument", { source: sentScript(recipe.mute || []) })).result.identifier;
      pageUrl = (await (async () => {
        for (const end = Date.now() + 30000; Date.now() < end && !hasExited(panel); await sleep(50)) { const m = panel.said.match(ADDRESS); if (m) return m; }
        throw new Error("mentat gave no address: " + panel.said.slice(-800));
      })())[0];
    }
    await cdp("Page.navigate", { url: pageUrl });
    if (!(await loaded(15000))) throw new Error("panel did not load (no window.__mentat)");
    for (const f of recipe.inject || []) {
      const src = fs.readFileSync(path.resolve(recipe.__dir || ".", f), "utf8");
      const tagName = f.endsWith(".css") ? "style" : "script";
      // The page's policy refuses a script element, so there the browser runs the text itself.
      await evaluate(page && tagName === "script" ? src : `(() => { const e = document.createElement(${JSON.stringify(tagName)}); e.textContent = ${JSON.stringify(src)}; document.head.appendChild(e); })()`);
    }
    let base = await rects();
    for (const [i, step] of (recipe.steps || []).entries()) {
      label = `step ${i + 1} ${JSON.stringify(step).slice(0, 80)}`;
      const ms = step.timeout || 10000;
      if ("send" in step) await evaluate(`window.__mentat.send(${JSON.stringify(step.send)})`);
      else if ("stop" in step) await evaluate("window.__mentat.stop()");
      else if ("clickCard" in step) { if (!(await waitFor(`window.__mentat.clickCard(${JSON.stringify(step.clickCard)})`, ms))) failures.push(`${label}: no card button "${step.clickCard}"`); }
      else if ("release" in step) await fetch(`${modelUrl}/release/${step.release}`, { method: "POST" });
      else if ("host" in step) await evaluate(`window.postMessage(${JSON.stringify(step.host)}, "*")`);
      else if ("type" in step) await evaluate(`(() => { const e = ${QS}(${JSON.stringify(step.type[0])}); e.value = ${JSON.stringify(step.type[1])}; e.dispatchEvent(new Event("input")); })()`);
      else if ("key" in step) {
        const k = step.key, modifiers = step.shift ? 8 : 0;
        for (const type of ["keyDown", "keyUp"]) await cdp("Input.dispatchKeyEvent", { type, key: k, code: k, modifiers, windowsVirtualKeyCode: { ArrowUp: 38, ArrowDown: 40 }[k] || 0 });
      }
      // A real mouse press hides mentat's tooltip and leaves no keyboard focus ring; .click() does neither, so focus
      // moved by the click (e.g. Overview's back button) armed its tip, which the settle wait then caught on screen.
      else if ("click" in step) await evaluate(`${QS}(${JSON.stringify(step.click)}).click(); window.__mTip && window.__mTip.hide()`);
      else if ("mouse" in step) {
        const [from, to] = await evaluate(`${JSON.stringify([step.mouse, step.to || step.mouse])}.map((q) => { const r = ${QS}(q)?.getBoundingClientRect(); return r && { left: r.left, top: r.top, width: r.width, height: r.height }; })`);
        if (!from || !to) failures.push(`${label}: nothing matches`); else await mouseStep(cdp, from, step.to ? to : from, step.times);
      }
      else if ("hover" in step) {
        // A real mouse move (no click), so :hover styles apply. {"hover": null} moves the mouse away.
        const r = step.hover ? await evaluate(`(() => { const e = ${QS}(${JSON.stringify(step.hover)}); if (!e) return null; const b = e.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; })()`) : [1, 1];
        if (!r) failures.push(`${label}: nothing matches`);
        else await cdp("Input.dispatchMouseEvent", { type: "mouseMoved", x: r[0], y: r[1] });
      }
      else if ("js" in step) await evaluate(step.js);
      else if ("press" in step) {
        const js = `(() => { const b = Array.from(document.querySelectorAll("button")).find((x) => !x.disabled && x.getClientRects().length && x.textContent.trim().startsWith(${JSON.stringify(step.press)})); if (b) b.click(); return !!b; })()`;
        if (!(await waitFor(js, ms))) failures.push(`${label}: no visible button "${step.press}"`);
      }
      else if ("settle" in step) { if (!(await waitFor(SETTLED, ms))) failures.push(`${label}: the panel did not come to rest in ${ms} ms`); }
      else if ("wait" in step) { if (!(await waitFor(step.wait, ms))) failures.push(`${label}: ${step.msg ? step.msg + "; " : ""}${thrown ? thrown + "; " : ""}timed out after ${ms} ms; state ${JSON.stringify(await evaluate("window.__mentat.state()")).slice(0, 400)}`); }
      else if ("assert" in step) { if (!(await evaluate(state(step.assert)))) failures.push(`${label}: ${step.msg || "assert failed"}; state ${JSON.stringify(await evaluate("window.__mentat.state()")).slice(0, 400)}`); }
      else if ("sleep" in step) {
        if (recipe.page) failures.push(`${label}: a page recipe waits for a state the page reports, never for a fixed time`);
        else await sleep(step.sleep);
      }
      else if ("attachImage" in step) {
        const img = step.attachImage;
        await evaluate(`window.postMessage({ type: "attach_image", b64: ${JSON.stringify(img.b64)}, name: ${JSON.stringify(img.name || "image.png")} }, "*")`);
      }
      else if ("reload" in step) {
        // the stand-in restarts its agent to send the chat again; `mentat web` sends it to a reloaded tab as it is
        if (page) await evaluate("window.__old = 1");
        else await fetch(`http://127.0.0.1:${wport}/restart`, { method: "POST" });
        await cdp("Page.reload");
        if (!(await loaded(ms))) failures.push(`${label}: panel did not reload`);
      }
      else if ("shot" in step) {
        // Same settle as the real-VS-Code driver: still panel, Overview badge in step with the cards.
        // An older panel (a mockup drawn from an approved commit) has no quiet(); its Overview badge catches up
        // on a 1 s timer, so give it one full period.
        if (await evaluate("!!window.__mentat && typeof window.__mentat.quiet === 'function'")) await waitFor("window.__mentat.quiet(300)", 1500);
        else await sleep(1100);
        const r = await cdp("Page.captureScreenshot", { format: "png" });
        const f = path.join(outDir, `${tag}-${step.shot}.png`);
        fs.writeFileSync(f, Buffer.from(r.result.data, "base64")); shots.push(f);
        if (dumpRegions) fs.writeFileSync(f.replace(/\.png$/, ".regions.json"), JSON.stringify(await evaluate(regionsJS())));
        checkBaseline(f, tag, step.shot, failures);
      }
      for (const err of pageErrors(events)) failures.push(`${label}: ${err}`);
      const domIssues = await evaluate(COMPUTED_CHECK_JS);
      for (const iss of domIssues || []) failures.push(`${label}: ${iss}`);
      const now = await rects();
      if (!step.allowShift)
        now.boxes.forEach((r, k) => { const b = base.boxes[k]; if (r && b && r.some((v, j) => Math.abs(v - b[j]) > 1 && (now.start === base.start || j !== 1))) failures.push(`${label}: layout shift of ${fixed[k]} from [${b}] to [${r}]`); });
      base = now;
    }
  } catch (e) {
    failures.push(`${label}: ${String(e.message || e)}`);
  } finally {
    model.kill(); panel.kill();
    if (page) {
      // mentat writes into its home while it closes, so wait for its end before the folders go
      if (!hasExited(panel)) await Promise.race([new Promise((r) => panel.once("exit", r)), sleep(10000)]);
      if (!hasExited(panel)) panel.kill("SIGKILL");
      if (added) await cdp("Page.removeScriptToEvaluateOnNewDocument", { identifier: added });
      await cdp("Page.navigate", { url: "about:blank" });
      await cdp("Emulation.setEmulatedMedia", { features: [] });
    }
    if (!keep) {
      rmTemp(work);
      rmTemp(workData);
    }
  }
  return { recipe: recipe.name, theme, width: panelW, height: panelH, ok: failures.length === 0, failures, shots, workspace: keep ? work : undefined };
}

// Whether mentat's write sandbox can run here (src/mentat/approvals.py, _bwrap_works).
const sandboxWorks = () => {
  try { execFileSync("bwrap", ["--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--", "/bin/true"], { stdio: "ignore" }); return true; }
  catch { return false; }
};

// ---------- main ----------
const queue = [];
for (const file of recipes) {
  const recipe = JSON.parse(fs.readFileSync(file, "utf8"));
  recipe.name = recipe.name || path.basename(file, ".json");
  recipe.__dir = path.dirname(path.resolve(file));
  if (recipe.sandbox && !process.env.CI && !sandboxWorks()) {  // recipe "sandbox": its allowed inline code asks without bwrap
    console.log(`SKIP ${recipe.name}: needs a working bwrap (apt install bubblewrap)`);
    continue;
  }
  if (pageFlag && recipe.pageSkip) {
    console.log(`${restInPanel ? "PANEL" : "SKIP"} ${recipe.name}, not on the page: ${recipe.pageSkip}`);
    if (!restInPanel) continue;
  }
  const sizes = recipe.sizes ? recipe.sizes.map((t) => { const [w, h] = t.split("x").map(Number); return { w, h }; })
    : (recipe.width ? [recipe.width] : !widthOpt && recipe.widths || widths).map((w) => ({ w, h: recipe.height || 0 }));
  for (const theme of recipe.themes || themes) for (const size of sizes) queue.push({ recipe, theme, size, idx: queue.length });
}
// Start slow recipes first (longest-job-first) so they overlap with fast ones instead of tail-dragging.
queue.sort((a, b) => (b.recipe.slowSeconds || 0) - (a.recipe.slowSeconds || 0) || a.idx - b.idx);
let runQueue = queue;
if (shardOpt) {
  const m = /^(\d+)\/(\d+)$/.exec(shardOpt);
  if (!m || Number(m[1]) < 1 || Number(m[1]) > Number(m[2])) {
    console.error(`invalid --shard ${shardOpt} (expected K/N with 1 <= K <= N)`);
    process.exit(2);
  }
  const [k, n] = [Number(m[1]), Number(m[2])];
  runQueue = queue.filter((_, pos) => pos % n === k - 1).map((item, pos) => ({ ...item, idx: pos }));
}
const defaultJobs = Math.max(1, Math.min(os.cpus().length, 6));
const requestedJobs = Number.parseInt(jobsOpt, 10);
const workers = Math.min(runQueue.length, Math.max(1, requestedJobs > 0 ? requestedJobs : defaultJobs));
const results = new Array(runQueue.length);
const browsers = [];
let nextIdx = 0;
try {
  for (let i = 0; i < workers; i++) browsers.push(await openBrowser());
  await Promise.all(browsers.map(async (browser) => {
    while (true) {
      const q = runQueue[nextIdx++];
      if (!q) break;
      const { recipe, theme, size, idx } = q;
      const r = await runOne(recipe, theme, browser, size);
      results[idx] = r;
      console.log(`${r.ok ? "PASS" : "FAIL"} ${r.recipe} (${theme}${widthOpt || q.recipe.sizes ? `, ${r.width}x${r.height}` : ""})`);
      for (const f of r.failures) console.log("   - " + f);
    }
  }));
} finally {
  await Promise.all(browsers.map((b) => b.close()));
  for (const c of children) { try { c.kill(); } catch {} }
}
fs.writeFileSync(path.join(outDir, "report.json"), JSON.stringify(results, null, 1));
const bad = results.filter((r) => !r.ok).length;
console.log(`${results.length - bad}/${results.length} passed. Screenshots and report.json in ${outDir}`);
process.exit(bad ? 1 : 0);
