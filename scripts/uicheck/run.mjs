// mentat UI check: run JSON recipes against the real webview + real agent + scripted fake model.
// Headless only, 127.0.0.1 only, no npm packages.
//
//   node scripts/uicheck/run.mjs scripts/uicheck/recipes/*.json [--theme dark,light] [--out DIR] [--keep]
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
//   {"sleep": ms}
//   {"attachImage": {"name": "a.png", "b64": "..."}}  attach an image via attach_image message
//   {"reload": true}            reload the webview page and wait for it to reconnect
// Built-in checks after every step: page errors, and "fixed" elements (default: the composer) must not
// move or resize (layout shift). Exit code 1 if anything failed. Report: OUT/report.json.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import net from "node:net";

const HERE = path.dirname(new URL(import.meta.url).pathname);
const argv = process.argv.slice(2);
const opt = (name, dflt) => { const i = argv.indexOf(name); if (i < 0) return dflt; const v = argv[i + 1]; argv.splice(i, 2); return v; };
const flag = (name) => { const i = argv.indexOf(name); if (i < 0) return false; argv.splice(i, 1); return true; };
const themes = opt("--theme", "dark,light").split(",");
const outDir = path.resolve(opt("--out", path.join(os.tmpdir(), "mentat-uicheck")));
const keep = flag("--keep");
const recipes = argv;
if (!recipes.length) { console.error("usage: run.mjs RECIPE.json... [--theme dark,light] [--out DIR]"); process.exit(2); }
fs.mkdirSync(outDir, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const freePort = () => new Promise((r) => { const s = net.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => r(p)); }); });
const children = [];
const start = (cmd, args, opts = {}) => { const p = spawn(cmd, args, { stdio: ["ignore", "pipe", "pipe"], ...opts }); children.push(p); return p; };
const waitHttp = async (url, ms = 15000) => { const t = Date.now() + ms; while (Date.now() < t) { try { const r = await fetch(url); if (r.ok) return r; } catch {} await sleep(150); } throw new Error("no answer from " + url); };

// ---------- a tiny CDP client ----------
function findChrome() {
  for (const c of [process.env.MENTAT_UICHECK_CHROME, "/snap/bin/chromium", "/usr/bin/chromium", "/usr/bin/chromium-browser",
    "/usr/bin/google-chrome", "/usr/bin/microsoft-edge", "C:/Program Files/Google/Chrome/Application/chrome.exe"]) {
    if (c && fs.existsSync(c)) return c;
  }
  throw new Error("no Chromium/Chrome found; set MENTAT_UICHECK_CHROME");
}
async function openBrowser() {
  const port = await freePort();
  const prof = fs.mkdtempSync(path.join("/tmp", "mentat-uicheck-prof-")); // snap Chromium can only write /tmp
  start(findChrome(), ["--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${prof}`,
    "--no-first-run", "--no-default-browser-check", "--hide-scrollbars", "about:blank"]);
  await waitHttp(`http://127.0.0.1:${port}/json/version`);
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
  const close = async () => { try { await cdp("Browser.close"); } catch {} try { ws.close(); } catch {} fs.rmSync(prof, { recursive: true, force: true }); };
  return { cdp, evaluate, events, close };
}

function pageErrors(events) {
  const out = [];
  for (const e of events.splice(0)) {
    if (e.method === "Runtime.exceptionThrown") out.push("exception: " + (e.params.exceptionDetails.exception?.description || e.params.exceptionDetails.text).split("\n")[0]);
    if (e.method === "Runtime.consoleAPICalled" && e.params.type === "error") out.push("console.error: " + e.params.args.map((a) => a.value ?? a.description).join(" "));
  }
  return out;
}

// ---------- one recipe in one theme ----------
async function runOne(recipe, theme, browser) {
  const tag = `${recipe.name}-${theme}`;
  const work = fs.mkdtempSync(path.join(os.tmpdir(), "mentat-uicheck-ws-"));
  fs.writeFileSync(path.join(work, "README.md"), "# uicheck workspace\n");
  fs.writeFileSync(path.join(work, ".fake-model.json"), JSON.stringify(recipe.model || { turns: [] }));
  const oport = await freePort(), wport = await freePort();
  const model = start("python3", [path.join(HERE, "fake_ollama.py"), path.join(work, ".fake-model.json"), "--port", String(oport),
    "--log", path.join(work, ".fake-requests.jsonl")]);
  await waitHttp(`http://127.0.0.1:${oport}/api/version`);
  const panel = start("python3", [path.join(HERE, "serve.py"), "--port", String(wport), "--dir", work,
    "--model", (recipe.model && recipe.model.model) || "fake:1b", "--ollama", `http://127.0.0.1:${oport}`]);
  await waitHttp(`http://127.0.0.1:${wport}/?theme=${theme}`);
  const { cdp, evaluate, events } = browser;
  events.splice(0);
  await cdp("Page.navigate", { url: `http://127.0.0.1:${wport}/?theme=${theme}` });
  const failures = [], shots = [];
  const fixed = recipe.fixed || ["#composerCard"];
  const rects = () => evaluate(`JSON.stringify(${JSON.stringify(fixed)}.map((q) => { const e = document.querySelector(q); if (!e) return null; const r = e.getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)]; }))`).then(JSON.parse);
  const state = (expr) => `(() => { const s = window.__mentat.state(); return (${expr}); })()`;
  const waitFor = async (expr, ms) => {
    const t = Date.now() + ms;
    while (Date.now() < t) { try { if (await evaluate(state(expr))) return true; } catch {} await sleep(100); }
    return false;
  };
  try {
    if (!(await waitFor("s.messages !== undefined", 15000))) throw new Error("panel did not load (no window.__mentat)");
    await waitFor("document.getElementById('modelBadge').textContent.length > 0", 8000);
    let base = await rects();
    for (const [i, step] of (recipe.steps || []).entries()) {
      const label = `step ${i + 1} ${JSON.stringify(step).slice(0, 80)}`;
      const ms = step.timeout || 10000;
      if ("send" in step) await evaluate(`window.__mentat.send(${JSON.stringify(step.send)})`);
      else if ("stop" in step) await evaluate("window.__mentat.stop()");
      else if ("clickCard" in step) { if (!(await waitFor(`window.__mentat.clickCard(${JSON.stringify(step.clickCard)})`, ms))) failures.push(`${label}: no card button "${step.clickCard}"`); }
      else if ("click" in step) await evaluate(`document.querySelector(${JSON.stringify(step.click)}).click()`);
      else if ("press" in step) {
        const js = `(() => { const b = Array.from(document.querySelectorAll("button")).find((x) => !x.disabled && x.getClientRects().length && x.textContent.trim().startsWith(${JSON.stringify(step.press)})); if (b) b.click(); return !!b; })()`;
        if (!(await waitFor(js, ms))) failures.push(`${label}: no visible button "${step.press}"`);
      }
      else if ("wait" in step) { if (!(await waitFor(step.wait, ms))) failures.push(`${label}: timed out after ${ms} ms; state ${JSON.stringify(await evaluate("window.__mentat.state()")).slice(0, 400)}`); }
      else if ("assert" in step) { if (!(await evaluate(state(step.assert)))) failures.push(`${label}: ${step.msg || "assert failed"}; state ${JSON.stringify(await evaluate("window.__mentat.state()")).slice(0, 400)}`); }
      else if ("sleep" in step) await sleep(step.sleep);
      else if ("attachImage" in step) {
        const img = step.attachImage;
        await evaluate(`window.postMessage({ type: "attach_image", b64: ${JSON.stringify(img.b64)}, name: ${JSON.stringify(img.name || "image.png")} }, "*")`);
      }
      else if ("reload" in step) {
        await fetch(`http://127.0.0.1:${wport}/restart`, { method: "POST" });
        await cdp("Page.reload");
        if (!(await waitFor("s.messages !== undefined", ms))) failures.push(`${label}: panel did not reload`);
        await waitFor("document.getElementById('modelBadge').textContent.length > 0", 8000);
      }
      else if ("shot" in step) {
        const r = await cdp("Page.captureScreenshot", { format: "png" });
        const f = path.join(outDir, `${tag}-${step.shot}.png`);
        fs.writeFileSync(f, Buffer.from(r.result.data, "base64")); shots.push(f);
      }
      for (const err of pageErrors(events)) failures.push(`${label}: ${err}`);
      if (!step.allowShift) {
        const now = await rects();
        now.forEach((r, k) => { if (r && base[k] && r.some((v, j) => Math.abs(v - base[k][j]) > 1)) failures.push(`${label}: layout shift of ${fixed[k]} from [${base[k]}] to [${r}]`); });
        base = now;
      } else base = await rects();
    }
  } catch (e) {
    failures.push(String(e.message || e));
  } finally {
    model.kill(); panel.kill();
    if (!keep) fs.rmSync(work, { recursive: true, force: true });
  }
  return { recipe: recipe.name, theme, ok: failures.length === 0, failures, shots, workspace: keep ? work : undefined };
}

// ---------- main ----------
const results = [];
const browser = await openBrowser();
try {
  for (const file of recipes) {
    const recipe = JSON.parse(fs.readFileSync(file, "utf8"));
    recipe.name = recipe.name || path.basename(file, ".json");
    for (const theme of recipe.themes || themes) {
      const r = await runOne(recipe, theme, browser);
      results.push(r);
      console.log(`${r.ok ? "PASS" : "FAIL"} ${r.recipe} (${theme})`);
      for (const f of r.failures) console.log("   - " + f);
    }
  }
} finally {
  await browser.close();
  for (const c of children) { try { c.kill(); } catch {} }
}
fs.writeFileSync(path.join(outDir, "report.json"), JSON.stringify(results, null, 1));
const bad = results.filter((r) => !r.ok).length;
console.log(`${results.length - bad}/${results.length} passed. Screenshots and report.json in ${outDir}`);
process.exit(bad ? 1 : 0);
