// The terminal beside the chat (ui/src/app/Terminal.tsx), on mentat's own page with a real shell in the sandbox: its key, hiding
// and ending, pasting, programs that fill the screen, a lot of output, a reload.
//   node scripts/uicheck/page_terminal.mjs [--shots DIR]
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { address, browser, end, fakeModel, hands, ok, sleep, start, temp, until } from "./page_browser.mjs";
import { anyPort, pageHome, python } from "./page_start.mjs";

const ROOT = path.join(path.dirname(new URL(import.meta.url).pathname), "..", ".."), shots = process.argv[process.argv.indexOf("--shots") + 1 || Infinity];
const home = path.join(temp, "home"), shop = path.join(home, "shop"), CTRL = 2;
let last = async () => {};

async function main() {
  fs.mkdirSync(shop, { recursive: true });
  fs.writeFileSync(path.join(home, ".bashrc"), "PS1='sam@laptop:\\w$ '\n");
  fs.writeFileSync(path.join(shop, "cart.py"), Array.from({ length: 200 }, (_, i) => `line${i + 1} = ${i}\n`).join(""));
  const git = (...a) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", ...a], { cwd: shop });
  git("init", "-q", "-b", "main"); git("add", "cart.py"); git("commit", "-qm", "start");
  const url = await fakeModel({ model: "fake:1b", turns: [], default: "Done." });
  const web = start(python(ROOT), anyPort(shop), { ...pageHome(ROOT, home, shop, { orchestrator: false, workerWorktrees: false, autoChecks: false }, url), SHELL: "/bin/bash" });
  const b = await browser(), page = await b.open(await address(web)), { run, cdp } = page, { click, key, write, shows, gone } = hands(page);
  const size = (width, height = 800) => cdp("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  const shot = async (name) => { if (shots) { fs.mkdirSync(shots, { recursive: true }); fs.writeFileSync(path.join(shots, name + ".png"), Buffer.from((await cdp("Page.captureScreenshot")).result.data, "base64")); } };
  last = () => shot("failed");
  const at = (sel) => until(`the keyboard in ${sel}`, () => run(`Boolean(document.activeElement?.closest(${JSON.stringify(sel)}))`));
  const box = (sel) => run(`(({ left, top, width, height }) => ({ left, top, width, height }))(document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect())`);
  const lines = () => run(`[...document.querySelectorAll("#term .xterm-rows > div")].map((d) => d.textContent.replace(/\\u00a0/g, " ").trimEnd())`);
  const has = (what, ms) => until(what, async () => (await lines()).some((l) => (typeof what === "string" ? l === what : what.test(l))), ms);
  const turn = async () => { for (const type of ["keyDown", "keyUp"]) await cdp("Input.dispatchKeyEvent", { type, key: "Dead", code: "Backquote", modifiers: CTRL, windowsVirtualKeyCode: 192 }); };
  const says = async (command, what, ms) => { await write(command); await key("Enter"); await has(what, ms); };
  const paste = (text) => run(`(() => { const d = new DataTransfer(); d.setData("text/plain", ${JSON.stringify(text)}); document.activeElement.dispatchEvent(new ClipboardEvent("paste", { clipboardData: d, bubbles: true, cancelable: true })); })()`);
  const dot = () => run(`Boolean(document.querySelector("#left .calm"))`);
  await size(1440);

  await at("#input"); await turn(); await at("#term"); await has(/^sam@laptop:~\/shop\$/);
  ok(await dot() && (await box("#term")).height === 800, "Ctrl+` opens the shell in the project, as all of the column, with the keyboard in it");
  await says("echo $((6*7)); pwd; ls ~/.ssh 2>&1 | wc -l", "42");
  await key("p", CTRL); await key("Escape"); await sleep(150);
  ok(!(await run(`document.querySelector("#dialogs .dl-over") !== null`)) && await run(`Boolean(document.activeElement?.closest("#term"))`), "Ctrl+P and Escape are the shell's");
  await key("c", CTRL);
  await turn(); await at("#input"); await gone("#term"); ok(await dot(), "the key again hides it, and the dot beside its row says that it goes on");
  await key("p", CTRL); await shows("#dialogs", "cart.py"); await key("Enter"); await until("the file", () => run(`Boolean(document.querySelector("#fileView .cm-content"))`));
  const was = [await box("#fileView .cm-line"), await box(".composer-wrap")];
  await turn(); await at("#term"); await has("42"); await shot("file");
  ok(JSON.stringify([await box("#fileView .cm-line"), await box(".composer-wrap")]) === JSON.stringify(was) && (await box("#term")).height === 336, "under a file it comes back as it was, and nothing else moves");
  await key("F6"); await at("#left"); await key("F6"); await at("#input"); await key("F6"); await at("#fileView"); await key("F6"); await at("#term"); ok(true, "F6 goes there too");

  // ---- pasting ----
  await says("clear; bind -v | grep bracketed", /bracketed-paste on/);
  await paste("echo pa$((1+1))ste\necho pa$((1+2))ste\n"); await has(/echo pa\$\(\(1\+2\)\)ste/); await sleep(400);
  ok(!(await lines()).some((l) => /^pa\dste/.test(l)), "two pasted lines wait for Enter");
  await key("Enter"); await has("pa3ste");
  await paste("echo e$((1+1))nd\u001b[201~\n"); await sleep(400);
  ok(!(await lines()).some((l) => /^e2nd/.test(l)), "a sign in the pasted text that ends pasting early is taken out"); await key("c", CTRL);
  await says("PS1='$ ' ENV= sh", /^\$$/);
  await paste("echo a$((1+1))a\necho b$((1+1))b\n"); await shows("#dialogs", "Paste 2 lines?"); await key("Escape"); await gone("#dialogs .dl-over"); await at("#term"); await sleep(300);
  ok(!(await lines()).some((l) => /a2a$/.test(l)), "where the shell would run them at once it asks first, and no is no");
  await paste("echo a$((1+1))a\necho b$((1+1))b\n"); await shows("#dialogs", "Paste 2 lines?"); await sleep(700); await key("Enter", CTRL); await has(/b2b$/); await says("exit", /^sam@/);

  // ---- programs that fill the screen, and what a program may not do ----
  await says("vi -u NONE cart.py", /^line1 = 0/); await key("Escape"); await write(":set nu"); await key("Enter"); await has(/^\s+1 line1 = 0/); await size(1600); await has(/^\s+1 line1 = 0/); await write(":q!"); await key("Enter"); await has(/^sam@/);
  await size(1440);
  await says("printf '\\033]8;;https://a.example/\\033\\\\here\\033]8;;\\033\\\\ \\033]0;evil\\007\\033]11;#ff0000\\007 https://b.example/x.'; echo", /here/);
  ok(!(await run("document.title")).includes("evil"), "a program names no window");
  await run("window.clip = ''; for (const n of ['writeText', 'write', 'readText', 'read']) navigator.clipboard[n] = () => { window.clip += n; return Promise.resolve(''); }; window.Notification = class { constructor() { window.clip += 'note'; } }; window.open = () => { window.clip += 'open'; }");
  await says("clear; printf '\\005\\033]2;evil\\a\\033[21t\\033[20t\\033]52;c;ZXZpbA==\\a\\033]52;c;?\\a\\033]9;evil\\a\\033]777;notify;evil;evil\\a\\033]7;file:///evil\\a\\033]1337;File=evil\\a\\033P+q6576696c\\033\\\\\\033P$qevil\\033\\\\'; sleep 0.5; echo; echo fin", "fin"); await sleep(600);
  ok(!(await run("window.clip")) && !(await lines()).slice((await lines()).indexOf("fin") + 1).some((l) => /evil|ZXZ/.test(l)) && !(await run(`document.querySelector("#term .tm-head").textContent`)).includes("evil"), "nor reaches the clipboard, a notice, the folder's name or the shell's own line"); await key("c", CTRL);
  await says("clear", /^sam@/); await says("printf '\\033]8;;https://a.example/\\033\\\\here\\033]8;;\\033\\\\ https://b.example/x.'; echo", /here/);
  await run("window.went = []; window.mentatLink = (u) => went.push(u)");
  const word = async (text, by) => { const r = await run(`(() => { const row = [...document.querySelectorAll("#term .xterm-rows > div")].find((d) => d.textContent.startsWith("here")), r = row.getBoundingClientRect(), w = document.querySelector("#term .xterm-screen").getBoundingClientRect().width; return { x: r.left, y: r.top + r.height / 2, w }; })()`), n = (await lines()).find((l) => l.startsWith("here")).indexOf(text) + by; return { x: r.x + n * 7.53, y: r.y }; };
  for (const [text, by, modifiers] of [["here", 1.5, CTRL], ["https", 4.5, 0], ["https", 4.5, CTRL]]) { const p = await word(text, by); await cdp("Input.dispatchMouseEvent", { type: "mouseMoved", ...p }); if (text === "https") await until("the address under the mouse", () => run(`Boolean(document.querySelector("#term .xterm-cursor-pointer"))`)); for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", { type, ...p, modifiers, button: "left", clickCount: 1 }); await sleep(200); }
  ok(JSON.stringify(await run("went")) === '["https://b.example/x"]', "with Ctrl an address that can be read opens, one behind other words never"); await shows("#term", "Ctrl+click opens the address.");

  // ---- much output, and a reload ----
  const from = Date.now(); await says(`clear; yes ${"x".repeat(79)} | head -100000; echo THE" "END`, "THE END", 30000); const took = Date.now() - from;
  ok(took < 15000, `8 MB of output are drawn in ${took} ms`);
  await says("echo be''fore", "before"); await run("window.old = 1"); await page.reload(); await has("before");
  ok(await run("!window.old"), "a reload finds the shell with its last output"); await until("the file again", () => run(`Boolean(document.querySelector("#fileView .cm-content"))`)); await click("#term", ""); await at("#term");
  await says("echo $((40+4))", "44");

  await click("#left button", "Overview"); await gone("#term"); ok(await dot(), "the Overview takes its place, and the shell goes on"); await turn(); await has("44"); await at("#term");
  await run(`window.dispatchEvent(new MessageEvent("message", { data: { type: "insert_input", text: "x" } }))`); await at("#term"); ok(true, "a text for the message box takes no keys away");
  await turn(); await key("p", CTRL); await shows("#dialogs", "cart.py"); await key("Enter"); await until("the file", () => run(`Boolean(document.querySelector("#fileView .cm-content"))`)); await turn(); await at("#term");

  // ---- narrow, and the end ----
  await size(500); await until("no file beside it", () => run(`!document.querySelector("#fileView .fv-body")?.checkVisibility()`)); ok((await box("#term")).height === 800, "without room for both it is alone"); await size(1440);
  await says("sleep 4242 &", /^\[1\]/); await click("#term button", "End shell"); await shows("#dialogs", "sleep still runs in the terminal."); await shot("end"); await key("Escape"); await gone("#dialogs .dl-over"); await at("#term"); await says("echo $((40+5))", "45");
  await click("#term button", "End shell"); await shows("#dialogs", "sleep still runs"); await sleep(700); await key("Enter", CTRL); await gone("#term"); ok(!(await dot()), "the x asks when something runs, and ends it");
  await turn(); await has(/^sam@/); await at("#term"); await write("exit"); await key("Enter"); await gone("#term"); ok(!(await dot()) && await run(`Boolean(document.querySelector("#fileView .cm-content"))`), "exit closes it, the file stays");
  ok(!b.errors.length, "no script errors" + (b.errors.length ? ": " + b.errors[0] : ""));
}
try { await main(); } catch (e) { console.error("FAILED: " + (e?.stack || e)); await last().catch(() => {}); process.exitCode = 1; } finally { await end(); }
process.exit();
