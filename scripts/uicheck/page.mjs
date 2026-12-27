// mentat's own page (`mentat web`) in a real browser, with the fake model: a chat works from the first message to the
// answer, and other websites, other programs and text from the model get nowhere.
//   node scripts/uicheck/page.mjs [--shot FILE.png]
// From Windows into WSL (.github/workflows/wsl-page.yml): --serve in WSL starts mentat and prints its address, and
// --open ADDRESS runs the browser's part against it.
import { spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { engineEnv, homeEnv } from "./engine_env.mjs";

const HERE = path.dirname(new URL(import.meta.url).pathname), ROOT = path.join(HERE, "..", "..");
const word = (name) => process.argv[process.argv.indexOf(name) + 1 || Infinity];
const shot = word("--shot"), given = word("--open"), serve = process.argv.includes("--serve");
const temp = fs.mkdtempSync(path.join(os.tmpdir(), "mentat-uicheck-page-"));
const children = [];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const start = (cmd, args, env) => {
  const p = spawn(cmd, args, { env: { ...process.env, ...env }, stdio: ["ignore", "pipe", "pipe"], cwd: temp });
  p.said = "";
  for (const s of [p.stdout, p.stderr]) s.on("data", (d) => { p.said += d; });
  children.push(p);
  return p;
};
const until = async (what, ready, ms = 20000) => {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(50)) { const v = await ready(); if (v) return v; }
  throw new Error("waited for " + what);
};
const ok = (yes, what) => { if (!yes) throw new Error(what); console.log("ok   " + what); };

async function browser() {
  const exe = [process.env.MENTAT_UICHECK_CHROME, "/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/google-chrome", "/opt/pw-browsers/chromium"]
    .find((c) => c && fs.existsSync(c));
  if (!exe) throw new Error("no Chromium/Chrome found; set MENTAT_UICHECK_CHROME");
  const p = start(exe, ["--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--remote-debugging-port=0",
    "--user-data-dir=" + path.join(temp, "profile"), "--no-first-run", "about:blank"], {});
  const url = (await until("Chrome", () => p.said.match(/listening on (ws:\S+)/), 60000))[1];
  const ws = new WebSocket(url);
  await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
  let n = 0;
  const waiting = new Map(), errors = [];
  ws.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.id) { waiting.get(m.id)(m); waiting.delete(m.id); }
    else if (m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
  };
  const call = (method, params = {}, sessionId) => new Promise((r) => { waiting.set(++n, r); ws.send(JSON.stringify({ id: n, method, params, sessionId })); });
  const open = async (address) => {
    const { targetId } = (await call("Target.createTarget", { url: "about:blank" })).result;
    const { sessionId } = (await call("Target.attachToTarget", { targetId, flatten: true })).result;
    const cdp = (method, params) => call(method, params, sessionId);
    const run = async (expression) => {
      const r = (await cdp("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true, allowUnsafeEvalBlockedByCSP: false })).result;
      if (r?.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || "evaluate failed");
      return r?.result?.value;
    };
    await cdp("Page.enable"); await cdp("Runtime.enable");
    await cdp("Page.navigate", { url: address });
    return { cdp, run, targetId };
  };
  return { open, errors, close: () => call("Browser.close") };
}

let look = async () => "", failed = 0;  // look: what the chat says, for a failure
const evil = "<img src=x onerror='window.pwned=1'><script>window.pwned=1</script>", project = path.join(temp, "project");
const address = async (p) => (await until("mentat's address", () => { if (p.exitCode) throw new Error(p.said); return p.said.match(/http:\S+#\S+/); }))[0];

// Starts the fake model. Gives back what starts `mentat web`.
async function setup() {
  const home = path.join(temp, "home");
  fs.mkdirSync(project);
  const env = { ...homeEnv(home, false), PYTHONPATH: path.join(ROOT, "src"), MENTAT_NO_GPU_PROBE: "1", MENTAT_HW: "full" };
  fs.mkdirSync(path.join(home, ".config", "mentat"), { recursive: true });
  fs.writeFileSync(path.join(home, ".config", "mentat", "access.json"), JSON.stringify({ trusted_folders: [fs.realpathSync(project)] }));
  fs.writeFileSync(path.join(home, ".config", "mentat", "settings.json"), JSON.stringify({ orchestrator: false, workerWorktrees: false }));
  fs.writeFileSync(path.join(temp, "model.json"), JSON.stringify({ model: "fake:1b", turns: [
    { when: "make it", steps: [{ tool: { name: "run_command", arguments: { command: "python3 -c \"open('made.txt','w').write('yes')\"" } } }] },
    { when: "say it", steps: [{ say: "Here you are: " + evil + " [link](javascript:window.pwned=1) and `code`" }] }], default: "All done." }));
  const probe = http.createServer().listen(0, "127.0.0.1");
  const modelPort = await until("a free port", () => probe.address()?.port);
  probe.close();
  const model = start("python3", [path.join(HERE, "fake_ollama.py"), path.join(temp, "model.json"), "--port", String(modelPort)], {});
  await until("the fake model", () => model.said.includes("fake model on"));
  Object.assign(env, engineEnv(ROOT, `http://127.0.0.1:${modelPort}`, false));
  const python = fs.existsSync(path.join(ROOT, ".venv", "bin", "python")) ? path.join(ROOT, ".venv", "bin", "python") : "python3";
  return () => start(python, ["-m", "mentat", "web", "--no-open", "--dir", project], env);
}

async function main() {
  const web = given ? null : await setup(), mentat = web?.(), first = given || await address(mentat), site = new URL(first).origin;
  if (serve) { console.log(first); await new Promise((r) => mentat.on("exit", r)); return; }

  const b = await browser(), page = await b.open(first);
  const text = () => page.run("document.body?.innerText || ''"), log = () => page.run("document.getElementById('log')?.innerText || ''");
  await until("the chat", () => page.run("!!document.getElementById('input') && !document.body.classList.contains('boot')"));
  const past = (await page.cdp("Page.getNavigationHistory")).result.entries.map((e) => e.url);
  ok(!(await page.run("location.href")).includes("#") && !past.some((u) => u.includes("#")), "the one-time code is gone from the address and from history");
  look = log;
  const type = (t) => page.run(`(() => { const i = document.getElementById("input"); i.value = ${JSON.stringify(t)}; i.dispatchEvent(new Event("input", { bubbles: true })); document.getElementById("sendBtn").click(); })()`);
  const press = (label) => until(`a button "${label}"`, () => page.run(`(() => { const x = [...document.querySelectorAll(".card button")].find((e) => !e.disabled && e.innerText.trim().startsWith(${JSON.stringify(label)})); x?.click(); return !!x; })()`));

  await type("make it");
  await press("Once");
  await until("the answer", async () => (await log()).includes("All done."));
  ok(given || fs.readFileSync(path.join(project, "made.txt"), "utf8") === "yes", "a message, a yes on the command's card, and the answer");
  await page.run(`(() => { const real = fetch; window.posted = []; window.fetch = (at, o) => { posted.push(o.body); return real(at, o); };
    Object.defineProperty(document, "hasFocus", { value: () => false, configurable: true }); dispatchEvent(new Event("blur")); delete document.hasFocus; })()`);
  await until("word that you left", () => page.run(`posted.some((b) => b === '{"type":"seen","on":false}')`));
  ok(true, "mentat hears when you leave the page, so it can notify you");
  if (shot) {
    await page.cdp("Emulation.setDeviceMetricsOverride", { width: 1100, height: 760, deviceScaleFactor: 1, mobile: false });
    fs.writeFileSync(shot, Buffer.from((await page.cdp("Page.captureScreenshot")).result.data, "base64"));
  }

  await type("say it");
  await until("the second answer", async () => (await log()).includes("Here you are"));
  await page.run(`document.getElementById("log").insertAdjacentHTML("beforeend", ${JSON.stringify(evil)})`);  // as if the panel had let it through
  await page.run(`document.head.append(Object.assign(document.createElement("script"), { textContent: "window.pwned=1" }))`);
  ok(await page.run("(() => { try { Function('window.pwned=1')(); } catch {} return true; })()") && !(await sleep(300)) && !(await page.run("window.pwned")), "text from the model doesn't run as code");

  await page.cdp("Page.reload");
  await until("the chat after a reload", async () => (await log()).includes("Here you are"));
  ok(true, "a reload shows the same chat");

  // Another website, which even knows the key and the address. Under its own name, and as a neighbour on this computer.
  const key = await page.run("sessionStorage.getItem('mentat-key')");
  const seen = await until("the chat at rest", async () => { const a = await log(); await sleep(300); return a === await log() && a; });
  const server = http.createServer((_q, r) => r.setHeader("Content-Type", "text/html").end("<!doctype html><title>other</title>")).listen(0, "127.0.0.1");
  await until("the other site", () => server.address());
  const here = `http://127.0.0.1:${new URL(site).port}`;
  for (const host of ["127.0.0.1", "evil.localhost"]) {
    const other = await b.open(`http://${host}:${server.address().port}/`);
    await until("the other site", () => other.run("document.title === 'other'"));
    const got = await other.run(`(async () => {
      const got = [], body = JSON.stringify({ type: "task", text: "from a stranger" });
      for (const at of ${JSON.stringify([site, here])}) for (const path of ["/", "/media/host.js", "/key", "/send", "/events"])
        for (const o of [{}, { mode: "no-cors" }, { method: "POST", body }, { method: "POST", body, mode: "no-cors" }, { method: "POST", body, headers: { "X-Mentat-Key": ${JSON.stringify(key)} } }])
          try { const r = await fetch(at + path, o); if (r.type !== "opaque") got.push(path + " " + r.status); } catch {}
      for (const path of ["/send", "/key", "/events"]) navigator.sendBeacon(${JSON.stringify(site)} + path, body);
      const load = (tag, props) => new Promise((r) => { const e = Object.assign(document.createElement(tag), props); e.onload = () => { got.push(tag); r(); }; e.onerror = r; document.body.append(e); setTimeout(r, 1500); });
      await load("script", { src: ${JSON.stringify(site)} + "/media/host.js" });
      const f = document.createElement("iframe"); f.src = ${JSON.stringify(site)} + "/"; f.name = "in"; document.body.append(f);
      const form = Object.assign(document.createElement("form"), { method: "post", action: ${JSON.stringify(site)} + "/send", target: "in", enctype: "text/plain" });
      form.append(Object.assign(document.createElement("input"), { name: body })); document.body.append(form); form.submit();
      await new Promise((r) => setTimeout(r, 500));
      return got; })()`);
    ok(!got.length, `another website at ${host} reads nothing${got.length ? ": " + got : ""}`);
  }
  const link = await b.open("about:blank");
  await link.cdp("Page.navigate", { url: `http://127.0.0.1:${server.address().port}/` });
  await until("the other site", () => link.run("document.title === 'other'"));
  await link.run(`location.href = ${JSON.stringify(site)} + "/"`);
  await until("the refused link", () => link.run("location.href !== 'about:blank' && !document.getElementById('input') && document.title !== 'other'").catch(() => true));
  ok(await log() === seen, "nothing from another website reached the chat");

  const again = await b.open(first);
  await until("the used address", async () => (await again.run("document.body?.innerText || ''")).includes("mentat stopped"));
  ok(!(await again.run("!!sessionStorage.getItem('mentat-key')")), "the same address doesn't work a second time");

  if (given) { ok(!b.errors.length, "no script errors" + (b.errors.length ? ": " + b.errors[0] : "")); server.closeAllConnections(); return b.close(); }

  const second = web();
  const next = await b.open(await address(second));
  await until("the chat in the next tab", () => next.run("(document.getElementById('log')?.innerText || '').includes('Here you are')"));
  await until("the first tab", async () => (await text()).includes("mentat stopped or went on in another tab"));
  ok(true, "a second `mentat web` opens the running chat, and the first tab says so");
  await page.run(`(() => { window.posted = []; window.fetch = async (at) => { posted.push(at); return new Response("{}"); };
    for (const kind of ["focus", "blur"]) dispatchEvent(new Event(kind)); })()`);
  await sleep(300);
  ok(await page.run("posted.length === 0"), "a tab that is over sends nothing more");

  mentat.kill("SIGTERM");
  await until("the page's end", async () => (await next.run("document.body?.innerText || ''")).includes("mentat stopped"));
  ok(!(await next.run("sessionStorage.getItem('mentat-key')")), "when mentat stops, the page forgets its key and doesn't come back by itself");
  await until("mentat's end", () => mentat.exitCode !== null);
  const third = await address(web());
  ok(new URL(third).origin !== site && new URL(third).port === new URL(site).port, "the next start has the same port under a new name");
  ok(!b.errors.length, "no script errors" + (b.errors.length ? ": " + b.errors[0] : ""));
  server.close(); server.closeAllConnections();
  b.close();
}

try { await main(); } catch (e) {
  failed = 1;
  console.error("FAIL " + e.message + "\nThe chat: " + (await Promise.race([look().catch(() => ""), sleep(2000)])));
  for (const c of children) if (c.exitCode) console.error(c.said.slice(-1500));
} finally {
  for (const c of children) c.kill("SIGTERM");
  await sleep(1000);
  for (const c of children) if (c.exitCode === null) c.kill("SIGKILL");
  fs.rmSync(temp, { recursive: true, force: true, maxRetries: 5 });
}
process.exit(failed);
