// mentat's own page (`mentat web`) in a real browser, with the fake model: a chat works from the first message to the
// answer, and other websites, other programs and text from the model get nowhere.
//   node scripts/uicheck/page.mjs [--shot FILE.png]
// From Windows into WSL (.github/workflows/wsl-page.yml): --serve in WSL starts mentat and prints its address, and
// --open ADDRESS runs the browser's part against it.
import fs from "node:fs";
import http from "node:http";
import net from "node:net";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { address, browser, children, end, fakeModel, ok, sleep, start, temp, until } from "./page_browser.mjs";
import { MENTAT_WEB, pageHome, python } from "./page_start.mjs";

const HERE = path.dirname(new URL(import.meta.url).pathname), ROOT = path.join(HERE, "..", "..");
const word = (name) => process.argv[process.argv.indexOf(name) + 1 || Infinity];
const shot = word("--shot"), given = word("--open"), serve = process.argv.includes("--serve");
let ring, look = async () => "", failed = 0;  // look: what the chat says, for a failure
const evil = "<img src=x onerror='window.pwned=1'><script>window.pwned=1</script>", project = path.join(temp, "project");

// Starts the fake model. Gives back what starts `mentat web`.
async function setup() {
  fs.mkdirSync(project);
  const modelUrl = await fakeModel({ model: "fake:1b", turns: [
    { when: "make it", steps: [{ tool: { name: "run_command", arguments: { command: "python3 -c \"open('made.txt','w').write('yes')\"" } } }] },
    { when: "say it", steps: [{ say: "Here you are: " + evil + " [link](javascript:window.pwned=1) and `code`" }] }], default: "All done." });
  const env = pageHome(ROOT, path.join(temp, "home"), project, { orchestrator: false, workerWorktrees: false }, modelUrl);
  ring = (code) => { const r = spawnSync(python(ROOT), ["-c", "from mentat import starter; " + code], { env, cwd: temp, encoding: "utf8" }); return (r.stdout + r.stderr).trim(); };
  return (serve) => start(python(ROOT), [...MENTAT_WEB, ...(serve ? ["--serve"] : ["--no-open", "--dir", project])], env);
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
  const press = (label) => until(`a button "${label}"`, () => page.run(`(() => { const x = [...document.querySelectorAll(".card button")].find((e) => !e.disabled && (e.ariaLabel || e.innerText.trim()).startsWith(${JSON.stringify(label)})); x?.click(); return !!x; })()`));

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

  await page.reload();
  await until("the chat after a reload", async () => (await log()).includes("Here you are"));
  ok(true, "a reload shows the same chat");
  // Esc while a window opens is the browser's Stop, which cuts every connection.
  await page.run(`(() => { window.old = 1; const i = document.getElementById("input"); i.value = "half a thought"; i.dispatchEvent(new Event("input", { bubbles: true })); stop(); })()`);
  await until("the chat again", () => page.run("!window.old && document.getElementById('input').value === 'half a thought'").catch(() => false));
  await until("the chat's words", async () => (await log()).includes("Here you are"));
  await page.cdp("Network.enable"); await page.cdp("Network.setBlockedURLs", { urls: ["*/media/host.js"] });  // Stop before it came
  await page.cdp("Page.reload"); await until("a page without its scripts", () => page.run("!window.acquireVsCodeApi && document.readyState === 'complete'").catch(() => false));
  await page.cdp("Network.setBlockedURLs", { urls: [] });
  await until("the chat once more", async () => (await log()).includes("Here you are"), 30000);
  b.errors.splice(0, Infinity, ...b.errors.filter((e) => !e.includes("acquireVsCodeApi is not defined")));  // from the page without host.js
  ok(true, "a page whose connection or loading was cut comes back by itself");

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
  await until("the first tab", async () => (await text()).includes("mentat is open in another window"));
  ok(true, "a second `mentat web` opens the running chat, and the first tab says so");
  await page.run(`(() => { window.posted = []; window.fetch = async (at) => { posted.push(at); return new Response("{}"); };
    for (const kind of ["focus", "blur"]) dispatchEvent(new Event(kind)); })()`);
  await sleep(300);
  ok(await page.run("posted.length === 0"), "a tab that is over sends nothing more");

  await next.run("dispatchEvent(new Event('beforeunload'))");  // Firefox: a reload breaks the stream between this and "pagehide"
  mentat.kill("SIGTERM");
  await until("mentat's end", () => mentat.exitCode !== null);
  await sleep(300);
  ok(await next.run("!!sessionStorage.getItem('mentat-key') && !document.querySelector('.page-over')"), "a page that is being left keeps its key for the reload");
  await until("the page's end", async () => (await next.run("document.body?.innerText || ''")).includes("mentat stopped"));
  ok(!(await next.run("sessionStorage.getItem('mentat-key')")), "when mentat stops, the page forgets its key and doesn't come back by itself");
  await until("mentat's end", () => mentat.exitCode !== null);

  // An update: the page in the background becomes the new version below the open window (starter.renew).
  const third = web(true), fresh = await until("the third address", () => ring("print((starter.ask() or '').split(chr(10))[0])"));
  ok(new URL(fresh).origin !== site && new URL(fresh).port === new URL(site).port, "the next start has the same port under a new name");
  const last = await b.open(fresh), port = new URL(site).port;
  const ready = () => last.run("!!document.getElementById('input') && !document.body.classList.contains('boot')").catch(() => false);
  await until("the chat in the third tab", ready);
  await last.run(`(() => { window.old = 1; const i = document.getElementById("input"); i.value = "half a mess"; i.dispatchEvent(new Event("input", { bubbles: true })); })()`);
  await sleep(1500);
  const had = await last.run("sessionStorage.getItem('mentat-key')");
  let free = 0, over = false;
  const thief = (async () => { while (!over) await new Promise((r) => { const s = net.createServer().once("error", () => setTimeout(r, 5)).listen(port, "127.0.0.1", () => { free++; s.close(() => setTimeout(r, 5)); }); }); })();
  ok(ring("starter._agents = lambda page: False; starter.renew()").includes("comes back in a moment"), "an update says that the window comes back");
  await until("the same window with the new version", async () => await last.run("!window.old").catch(() => false) && await ready(), 30000);
  over = true;
  await thief;
  await until("the half message", () => last.run("document.getElementById('input').value === 'half a mess'"));
  ok(third.exitCode === null && await last.run("location.origin") === new URL(fresh).origin && await last.run("sessionStorage.getItem('mentat-key')") === had, "the same window goes on with the new version and your half message");
  ok(!free, "and nobody could take the port meanwhile");

  // The new version isn't there, and another program stands at its port: it never gets the key.
  await last.run(`(() => { window.told = []; const real = window.fetch; window.fetch = async (at, how) => { told.push(at + " " + JSON.stringify(how.headers));
    return at === "/proof" ? new Response(JSON.stringify({ proof: "ab".repeat(32) })) : real(at, how); }; })()`);
  ring("starter._agents = lambda page: False; starter.renew()");
  await until("the refusal", async () => (await last.run("document.body?.innerText || ''")).includes("mentat is updated"));
  ok(await last.run("told.length === 1 && told[0] === '/proof {}' && !sessionStorage.getItem('mentat-key') && !document.body.inert"), "a window sends its key to nobody who can't prove to be mentat");
  third.kill("SIGTERM");
  ok(!b.errors.length, "no script errors" + (b.errors.length ? ": " + b.errors[0] : ""));
  server.close(); server.closeAllConnections();
  b.close();
}

try { await main(); } catch (e) {
  failed = 1;
  console.error("FAIL " + e.message + "\nThe chat: " + (await Promise.race([look().catch(() => ""), sleep(2000)])));
  for (const c of children) if (c.exitCode) console.error(c.said.slice(-1500));
} finally { await end(); }
process.exit(failed);
