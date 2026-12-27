// Typing into a file on mentat's own page, with real answers from `mentat web`: it is saved by itself, mentat's next message
// waits for that, and nothing typed is lost when something else changes the file, a card asks about it or the disk says no.
//   node scripts/uicheck/page_edit.mjs [--shots DIR]
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { address, browser, end, fakeModel, hands, ok, sleep, start, temp, until } from "./page_browser.mjs";
import { anyPort, pageHome, python } from "./page_start.mjs";

const ROOT = path.join(path.dirname(new URL(import.meta.url).pathname), "..", ".."), shots = process.argv[process.argv.indexOf("--shots") + 1 || Infinity];
const home = path.join(temp, "home"), shop = path.join(home, "shop"), CTRL = 2;
const file = (name) => path.join(shop, name), read = (name) => fs.readFileSync(file(name), "utf8");

async function main() {
  fs.mkdirSync(shop, { recursive: true });
  fs.writeFileSync(file("cart.py"), "items = []\r\ntotal = 0\r\n");
  fs.writeFileSync(file("ship.py"), "FREE = 5000\n");
  fs.writeFileSync(file(".env"), "KEY=secret\n");
  const git = (...a) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", ...a], { cwd: shop });
  git("init", "-q", "-b", "main"); git("add", "."); git("commit", "-qm", "start");
  const url = await fakeModel({ model: "fake:1b", turns: [
    { when: "what is in ship", steps: [{ tool: { name: "read_file", arguments: { path: "ship.py" } } }] },
    { when: "lower it", steps: [{ tool: { name: "replace_in_file", arguments: { path: "ship.py", old: "FREE = 1", new: "FREE = 2" } } }] }], default: "Hello there." });
  const env = pageHome(ROOT, home, shop, { theme: undefined, orchestrator: false, workerWorktrees: false, autoChecks: false }, url);
  const web = start(python(ROOT), anyPort(shop), env), b = await browser(), page = await b.open(await address(web));
  const { run, cdp } = page, { click, key, write, shows, gone, text, spot } = hands(page);
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
  const shot = async (name) => { if (shots) { fs.mkdirSync(shots, { recursive: true }); fs.writeFileSync(path.join(shots, name + ".png"), Buffer.from((await cdp("Page.captureScreenshot")).result.data, "base64")); } };
  last = () => shot("failed");
  const dot = () => run(`!!document.querySelector(".ed-dot.on")`), code = () => run(`document.querySelector("#fileView .cm-content")?.innerText || ""`);
  const open = async (name, has) => { await click("#left .t-rows .row", name); await until(name, async () => (await text("#fileView .fv-title b")) === name && (await code()).includes(has)); };
  const typing = () => until("the keyboard in the file", () => run(`!!document.activeElement?.closest(".cm-content")`));

  await click("#left button", "Files");
  await open("cart.py", "items = []");
  await typing();
  ok(!(await spot("#fileView button", "Open in my editor")), "a file opens with the keyboard in it");
  await write("# mine\n");
  ok(await dot() && !read("cart.py").includes("mine"), "a dot shows that it isn't saved yet");
  await shot("typed");
  await until("the save", async () => read("cart.py").includes("mine") && !(await dot()));
  ok(read("cart.py") === "# mine\r\nitems = []\r\ntotal = 0\r\n", "a second later it is saved, with the file's own line ends");
  await until("the mark", () => run(`document.querySelectorAll("#fileView .ed-mark.new").length === 1`));
  await until("the tree's mark", () => run(`!!document.querySelector("#left .t-rows .edited")`));
  ok(true, "the new line and the file in the tree are marked as changed");

  await write("a"); await key("s", CTRL);
  await until("the save", () => read("cart.py").includes("\r\naitems"));
  await write("b"); await open("ship.py", "FREE"); await until("the save", () => read("cart.py").includes("\r\nabitems"));
  ok(true, "Ctrl+S saves at once, and so does opening another file");
  await open("cart.py", "abitems"); await typing();
  await key("z", CTRL); await key("z", CTRL);
  await until("the undo", () => !read("cart.py").includes("abitems"));
  ok(true, "undo still knows the steps from before");

  fs.writeFileSync(file("cart.py"), read("cart.py") + "print(total)\r\n");
  await run(`dispatchEvent(new Event("focus"))`);
  await until("the new line", async () => (await code()).includes("print(total)"));
  ok(!(await dot()) && !(await spot(".fv-clash")), "what something else writes shows by itself");
  await write("mine_too = 1\n"); fs.writeFileSync(file("cart.py"), "theirs = 1\n");
  await until("the question", () => spot(".fv-clash button", "Keep mine"));
  await shot("clash");
  ok(read("cart.py") === "theirs = 1\n" && (await code()).includes("mine_too") && await dot(), "a file that changed while the person typed is left alone, and so is their text");
  await open("ship.py", "FREE"); await open("cart.py", "mine_too");
  await until("the question again", () => spot(".fv-clash button", "Take theirs"));
  await click(".fv-clash button", "Take theirs");
  await until("their text", async () => (await code()).trim() === "theirs = 1" && !(await dot()));
  await key("z", CTRL);
  await until("mine again", () => read("cart.py").includes("mine_too"));
  ok(true, "the question is there again after another file; undo takes back Take theirs");
  await write("z"); fs.writeFileSync(file("cart.py"), "theirs = 2\n");
  await click(".fv-clash button", "Keep mine");
  await until("my text on the disk", async () => read("cart.py").includes("mine_too") && !(await dot()));
  ok(!(await spot(".fv-clash")), "Keep mine saves mine");

  await open("ship.py", "FREE"); await typing();
  await key("a", CTRL); await write("FREE = 1\n");
  await run(`document.getElementById("input").focus()`);
  await write("what is in ship"); await key("Enter");
  await shows("#log", "Hello there.");
  ok(read("ship.py") === "FREE = 1\n", "a message goes out after the save, so mentat reads what was typed");
  await until("the change's mark after a message", () => run(`Boolean(document.querySelector("#fileView .cm-gutters .ed-mark.new, #fileView .cm-gutters .new"))`));
  await until("mentat at rest", () => run(`!document.querySelector("#left .work")`));
  await write("lower it"); await key("Enter");
  await until("the card", () => spot(".card button", "Accept"));
  await until("the lock", () => run(`document.querySelector("#fileView .cm-content").getAttribute("aria-readonly") === "true"`));
  await shot("card");
  await page.reload();
  await until("the card again", () => spot(".card button", "Accept"));
  await open("ship.py", "FREE = 1");
  await until("the lock again", () => run(`document.querySelector("#fileView .cm-content").getAttribute("aria-readonly") === "true"`));
  await click(".card button", "Accept");
  await until("the change", async () => read("ship.py") === "FREE = 2\n" && (await code()).trim() === "FREE = 2");
  await until("the lock's end", () => run(`document.querySelector("#fileView .cm-content").getAttribute("aria-readonly") !== "true"`));
  ok(true, "while a change to the file waits for a yes nobody types in it, also after a reload");

  await open(".env", "KEY=");
  ok(!(await code()).includes("secret") && (await text(".fv-foot")).includes("hidden"), "a file that can't be changed says why");
  await shot("env");
  await click("#fileView .fv-btn", "Close"); await gone("#fileView");

  // What can't be saved is never given up in silence.
  await open("cart.py", "items"); await typing(); await key("a", CTRL); await write("lost = 1\n");
  fs.writeFileSync(file("cart.py"), "theirs = 1\n");
  await click("#fileView .fv-btn", "Close"); await gone("#fileView");
  await shows("#notices", "cart.py isn't saved. It changed while you typed."); await shot("notice");
  await click("#notices button", "Open it"); await shows(".fv-clash", "This file changed while you typed.");
  ok((await code()).trim() === "lost = 1", "a closed file that couldn't be saved says so and opens again with what was typed");
  await click("#left button", "shop"); await click(".l-pop .row", "Open a folder"); await shows("#dialogs", "Open a folder");
  await click("#dialogs button:not(:disabled)", "Open"); await shows("#dialogs", "cart.py can't be saved."); await shot("leave");
  await key("Escape"); await gone("#dialogs .dl-over");
  ok((await code()).trim() === "lost = 1", "another project doesn't open over it without a yes");
  await click(".fv-clash button", "Keep mine"); await until("mine on the disk", () => read("cart.py") === "lost = 1\n"); await gone("#notices .dn > *");
  ok(true, "once it is saved, the notice is gone");
  await click(".cm-line", ""); await key("a", CTRL); await write("lost = 2\n"); fs.writeFileSync(file("cart.py"), "theirs = 3\n"); await spot(".fv-clash button", "Keep mine");
  web.kill();
  await until("the last words", () => run(`document.querySelector(".page-typed")?.value === "lost = 2\\n"`)); await shot("over");
  ok(true, "when mentat stops, what isn't saved stays on the page to copy");
  ok(!b.errors.length, "no script errors" + (b.errors.length ? ": " + b.errors[0] : ""));
  b.close();
}

let failed = 0, last = async () => {};  // a picture of where it failed
try { await main(); } catch (e) { failed = 1; console.error("FAIL " + e.message); await last(); } finally { await end(); }
process.exit(failed);
