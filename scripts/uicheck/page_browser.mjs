// What the checks of mentat's own page share (page.mjs, page_use.mjs): a browser, the fake model, and an end that leaves nothing.
import { spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { ADDRESS } from "./page_start.mjs";

const HERE = path.dirname(new URL(import.meta.url).pathname);
export const temp = fs.mkdtempSync(path.join(os.tmpdir(), "mentat-uicheck-page-"));
export const children = [];
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
export const start = (cmd, args, env) => {
  const p = spawn(cmd, args, { env: { ...process.env, ...env }, stdio: ["ignore", "pipe", "pipe"], cwd: temp });
  p.said = "";
  for (const s of [p.stdout, p.stderr]) s.on("data", (d) => { p.said += d; });
  children.push(p);
  return p;
};
export const until = async (what, ready, ms = 20000) => {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(50)) { const v = await ready(); if (v) return v; }
  throw new Error("waited for " + what);
};
export const ok = (yes, what) => { if (!yes) throw new Error(what); console.log("ok   " + what); };

export async function browser() {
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
    const reload = async () => {  // the old page still answers for a moment after the command
      await run("window.oldPage = true");
      await cdp("Page.reload");
      await until("the page again", () => run("!window.oldPage && document.readyState === 'complete'").catch(() => false));
    };
    return { cdp, run, reload, targetId };
  };
  return { open, errors, close: () => call("Browser.close") };
}

/** What a person does: the mouse on what is visible, and real keys. */
export function hands({ cdp, run }) {
  const str = JSON.stringify;
  const spot = (sel, text = "") => run(`(() => { const e = [...document.querySelectorAll(${str(sel)})].find((x) => x.checkVisibility({ visibilityProperty: true }) && (x.innerText + (x.ariaLabel || "")).includes(${str(text)}));
    if (!e) return null; const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2; return e.contains(document.elementFromPoint(x, y)) ? { x, y } : null; })()`);
  const mouse = (type, at, more = {}) => cdp("Input.dispatchMouseEvent", { type, ...at, ...more });
  const hover = async (sel, text) => mouse("mouseMoved", await until(`${sel} ${text || ""}`, () => spot(sel, text)));
  const click = async (sel, text) => {
    const at = await until(`${sel} ${text || ""}`, () => spot(sel, text));
    await mouse("mouseMoved", at);
    for (const type of ["mousePressed", "mouseReleased"]) await mouse(type, at, { button: "left", clickCount: 1 });
  };
  const KEYS = { Enter: 13, Escape: 27, Tab: 9, ArrowUp: 38, ArrowDown: 40, F6: 117, PageUp: 33, PageDown: 34, Backquote: 192, 1: 49, ",": 188, ".": 190, ...Object.fromEntries([..."abcdegilpstwzr"].map((c) => [c, c.toUpperCase().charCodeAt(0)])) };
  const key = async (name, modifiers = 0) => { for (const type of ["keyDown", "keyUp"]) await cdp("Input.dispatchKeyEvent", { type, key: name, code: name, modifiers, windowsVirtualKeyCode: KEYS[name], ...(name === "Enter" && type === "keyDown" ? { text: "\r" } : {}) }); };
  const write = (text) => cdp("Input.insertText", { text });
  const shows = (sel, text, ms) => until(`"${text}" in ${sel}`, () => run(`[...document.querySelectorAll(${str(sel)})].some((e) => e.checkVisibility() && e.innerText.includes(${str(text)}))`), ms);
  const gone = (sel) => until(`the end of ${sel}`, () => run(`![...document.querySelectorAll(${str(sel)})].some((e) => e.checkVisibility())`));
  const text = (sel) => run(`document.querySelector(${str(sel)})?.innerText || ""`);
  return { spot, mouse, hover, click, key, write, shows, gone, text };
}

export const address = async (p) => (await until("mentat's address", () => { if (p.exitCode) throw new Error(p.said); return p.said.match(ADDRESS); }))[0];

/** Starts the fake model and gives back its address. */
export async function fakeModel(turns) {
  fs.writeFileSync(path.join(temp, "model.json"), JSON.stringify(turns));
  const probe = http.createServer().listen(0, "127.0.0.1");
  const port = await until("a free port", () => probe.address()?.port);
  probe.close();
  const model = start("python3", [path.join(HERE, "fake_ollama.py"), path.join(temp, "model.json"), "--port", String(port)], {});
  await until("the fake model", () => model.said.includes("fake model on"));
  return `http://127.0.0.1:${port}`;
}
export async function end() {
  for (const c of children) c.kill("SIGTERM");
  await sleep(1000);
  for (const c of children) if (c.exitCode === null) c.kill("SIGKILL");
  fs.rmSync(temp, { recursive: true, force: true, maxRetries: 5 });
}
