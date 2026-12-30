// The shortcuts of ui/src/shared/keys.ts and the large size of a file, on mentat's own page with real answers from `mentat web`.
//   node scripts/uicheck/page_keys.mjs [--shots DIR]
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { address, browser, end, fakeModel, hands, ok, sleep, start, temp, until } from "./page_browser.mjs";
import { anyPort, pageHome, python } from "./page_start.mjs";

const ROOT = path.join(path.dirname(new URL(import.meta.url).pathname), "..", ".."), shots = process.argv[process.argv.indexOf("--shots") + 1 || Infinity];
const home = path.join(temp, "home"), shop = path.join(home, "shop"), ALT = 1, CTRL = 2, SHIFT = 8;

async function main() {
  fs.mkdirSync(shop, { recursive: true });
  fs.writeFileSync(path.join(shop, "cart.py"), Array.from({ length: 200 }, (_, i) => `line${i + 1} = ${i}\n`).join(""));
  const git = (...a) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", ...a], { cwd: shop });
  git("init", "-q", "-b", "main"); git("add", "."); git("commit", "-qm", "start");
  const url = await fakeModel({ model: "fake:1b", turns: [], default: Array.from({ length: 40 }, (_, i) => `Paragraph ${i + 1} is about the number ${i * i + 7}.`).join("\n\n") });
  const web = start(python(ROOT), anyPort(shop), pageHome(ROOT, home, shop, { theme: undefined, orchestrator: false, workerWorktrees: false, autoChecks: false }, url));
  const b = await browser(), page = await b.open(await address(web)), { run, cdp } = page, { click, key, write, shows, gone, spot } = hands(page);
  const size = (width) => cdp("Emulation.setDeviceMetricsOverride", { width, height: 800, deviceScaleFactor: 1, mobile: false });
  const shot = async (name) => { if (shots) { fs.mkdirSync(shots, { recursive: true }); fs.writeFileSync(path.join(shots, name + ".png"), Buffer.from((await cdp("Page.captureScreenshot")).result.data, "base64")); } };
  last = () => shot("failed");
  const at = (sel) => until(`the keyboard in ${sel}`, () => run(`Boolean(document.activeElement?.closest(${JSON.stringify(sel)}))`));
  const box = (sel) => run(`(({ left, right, top, width }) => ({ left, right, top, width }))(document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect())`);
  await size(1440);

  // ---- keys ----
  await at("#input");
  await key("e", CTRL + SHIFT); await at("#left .tree"); await spot("#left .t-rows .row", "cart.py");
  await key("e", CTRL + SHIFT); await at("#input"); await gone("#left .tree");
  await key("g", CTRL + SHIFT); await at("#left .tree"); await shows("#left .tree", "No changes.");
  await key("g", CTRL + SHIFT); await at("#input");
  ok(true, "Files and Changes open with the keyboard in them; again: back to the chats");
  await key("p", CTRL); await shows("#dialogs", "cart.py");
  await key("e", CTRL + SHIFT); ok(await spot("#dialogs", "cart.py"), "a box that is open keeps the other keys away");
  await key("Enter"); await until("the file", () => run(`Boolean(document.querySelector("#fileView .cm-content"))`)); await at("#fileView");
  const mode = () => run(`document.querySelector(".mode-seg .active").id`), was = await mode();
  await key(".", CTRL); ok(await mode() === was, "a key of the message box does nothing in the file");
  await key("F6"); await at("#left"); await key("F6"); await at("#input"); await key("F6"); await at("#fileView");
  await key("i", CTRL + ALT); await at("#input");
  ok(true, "F6 goes from part to part, Ctrl+Alt+I to the message box");
  for (const id of ["autoModeBtn", "askModeBtn", was]) { await key(".", CTRL); await until(id, async () => (await mode()) === id); await sleep(300); }  // mentat says the mode back
  ok(await mode() === was, "Ctrl+. takes the next mode, all the way round");
  await key(",", CTRL); await until("Settings", () => run(`document.body.classList.contains("set-open")`)); await key("i", CTRL + ALT); await at("#input");
  ok(await run(`!document.body.classList.contains("set-open")`), "Ctrl+, opens Settings");
  await key(",", CTRL); await key("w", CTRL);
  ok(await run(`!document.body.classList.contains("set-open") && Boolean(document.querySelector("#fileView .cm-content"))`), "Ctrl+W there closes Settings, not the file under it");

  // ---- large ----
  const now = async () => ({ left: await box("#left"), chat: await box(".composer-wrap"), line: await box("#fileView .cm-line"), file: await box("#fileView") });
  const one = await now(); await shot("half");
  await click("#fileView button", "More room for the file"); const two = await now(); await shot("large");
  ok(two.file.left === 250 + 380 && two.file.right === 1440 && two.left.width === one.left.width && two.line.top === one.line.top, "large: the chat takes 380 px, the left side and the first line stay");
  await click("#swapSides", ""); const three = await now(); await shot("large-swapped");
  ok(three.file.left === 250 && three.file.right === 1440 - 380 && three.chat.left >= 1440 - 380, "swapped, the chat goes to the other side"); await click("#swapSides", "");
  await size(1279); await sleep(100);
  ok(!(await spot("#fileView button", "More room for the file")) && Math.abs((await box("#fileView")).left - 765) <= 1, "without room for it, half and half, and no button");
  await size(1440); await page.reload(); await at("#input");
  await key("p", CTRL); await shows("#dialogs", "cart.py"); await key("Enter"); await until("the file", () => run(`Boolean(document.querySelector("#fileView .cm-content"))`));
  ok((await box("#fileView")).left === 630, "a reload keeps it");
  await key("w", CTRL); await gone("#fileView"); ok((await box("#log")).width > 1100, "Ctrl+W closes the file, and the chat has its width back");
  await key("w", CTRL);

  // ---- without a mouse, and read aloud ----
  await key("i", CTRL + ALT); await cdp("Accessibility.enable");
  const read = async (sel) => { const { result } = await cdp("Runtime.evaluate", { expression: `document.querySelector(${JSON.stringify(sel)})` });
    const n = (await cdp("Accessibility.getPartialAXTree", { objectId: result.result.objectId, fetchRelatives: false })).result.nodes[0]; return `${n.role?.value} ${n.name?.value}`; };
  ok(await read("#addCtxBtn") === "button Add context or a starter" && await read("#sendBtn") === "button Send", "+ and Send have a name for a screen reader");
  const back = (sel) => run(`document.querySelector(${JSON.stringify(sel)}).focus()`), open = (sel) => run(`document.querySelector(${JSON.stringify(sel)}).classList.contains("open")`);
  await back("#addCtxBtn"); await key("Enter"); await at("#ctxMenu"); await key("Escape"); await at("#addCtxBtn");
  ok(!(await open("#ctxMenu")), "the + menu opens with the keyboard in it, and Escape closes it");
  await back("#handsOffModeBtn"); for (let i = 0; i < 3 && !(await run(`document.activeElement.id === "ctxUsage"`)); i++) await key("Tab");
  ok(/^button Context/.test(await read("#ctxUsage")) && await run(`document.activeElement.id === "ctxUsage"`), "Tab reaches the context ring, which says how full it is");
  await key("Enter"); await until("the usage", () => run(`Boolean(document.querySelector("#usagePop.open #upCompact"))`));
  for (let i = 0; i < 3 && !(await run(`document.activeElement.id === "upCompact"`)); i++) await key("Tab");
  await at("#upCompact"); await key("Escape"); await at("#ctxUsage"); ok(!(await open("#usagePop")), "from there Tab goes on to Compact now, and Escape closes it");
  await key("i", CTRL + ALT);

  // ---- the chat ----
  await key("i", CTRL + ALT);
  for (const [i, q] of ["first thing", "second thing", "third thing"].entries()) {
    await write(q); await key("Enter");
    await until("the answer to the " + q, () => run(`(document.getElementById("log").innerText.match(/Paragraph 40 /g) || []).length === ${i + 1} && !document.querySelector("#left .work")`));
  }
  const seen = (q) => until(q + " at the top", () => run(`(() => { const m = [...document.querySelectorAll("#log .msg.user")].find((x) => x.innerText.includes("${q}")), y = m.getBoundingClientRect().top - document.getElementById("log").getBoundingClientRect().top; return y > -5 && y < 60; })()`));
  await key("ArrowUp", CTRL + ALT); await seen("third"); await key("ArrowUp", CTRL + ALT); await seen("second"); await key("ArrowUp", CTRL + ALT); await seen("first"); await key("ArrowDown", CTRL + ALT); await seen("second");
  ok(true, "Ctrl+Alt+Up and Down go through what the person wrote");
  await key("l", CTRL); await until("an empty chat", () => run(`!document.querySelector("#log .msg.user")`)); await at("#input");
  ok(true, "Ctrl+L starts a new chat");
  ok(!b.errors.length, "no script errors" + (b.errors.length ? ": " + b.errors[0] : ""));
  b.close();
}

let failed = 0, last = async () => {};  // a picture of where it failed
try { await main(); } catch (e) { failed = 1; console.error("FAIL " + e.message); await last(); } finally { await end(); }
process.exit(failed);
