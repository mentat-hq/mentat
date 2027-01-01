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
  env.HTTPS_PROXY = env.https_proxy = "http://127.0.0.1:9";  // so that Update finds no internet, and doesn't install one here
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
  const update = async () => { await click("#left button", "Settings"); await click("#navUpdate"); await key("Escape"); };
  const closeAll = async () => { await run(`document.querySelectorAll('#notices [aria-label="Close"]').forEach((x) => x.click())`); await gone("#notices .dn > *"); };
  await run(`{ window.__sent = []; const take = mentatPage.take; mentatPage.take = (m) => { if (/^(update|file_save)$/.test(m.type)) __sent.push(m.type); return take(m); }; }`);
  await update(); await shows("#notices", "cart.py can't be saved, so mentat stays as it is.");
  ok(!(await text("#notices")).includes("could not reach"), "Update waits while a file can't be saved"); await shot("update-waits"); await closeAll();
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
  await typing(); await write("saved_first = 1\n"); await run("__sent = []"); await update();
  await shows("#notices", "could not reach the releases", 20000);
  ok(await run("__sent.join()") === "update,file_save,update" && read("cart.py").includes("saved_first"), "Update first saves what is typed"); await closeAll(); await click("#fileView .cm-content"); await typing();
  const mine = read("cart.py"), question = () => until("the question", () => spot(".fv-clash button", "Take theirs"));
  await write("y"); fs.writeFileSync(file("cart.py"), "theirs = 5\n"); await question();
  fs.writeFileSync(file("cart.py"), mine); await run(`dispatchEvent(new Event("focus"))`);
  await until("the save", async () => read("cart.py") !== mine && !(await dot()));
  ok(read("cart.py").includes("mine_too") && !(await spot(".fv-clash")), "once the file is back to what it was, the question goes and the typing is saved");
  await write("w"); fs.writeFileSync(file("cart.py"), "theirs = 6\n"); await question(); fs.writeFileSync(file("cart.py"), "theirs = 7\n");
  await click(".fv-clash button", "Take theirs"); await until("the newest text", async () => (await code()).trim() === "theirs = 7");
  ok(read("cart.py") === "theirs = 7\n", "Take theirs takes what is on the disk now");
  await key("z", CTRL); await until("mine again", () => read("cart.py").includes("mine_too"));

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
  await open("ship.py", "FREE"); ok(await spot("#fileView [role=tab]", "cart.py"), "and its tab stays when another file opens"); await open("cart.py", "lost = 1");
  await click("#left button", "shop"); await click(".l-pop .row", "Open a folder"); await shows("#dialogs", "Open a folder");
  await click("#dialogs .yn.yes:not(:disabled)", ""); await shows("#dialogs", "cart.py can't be saved."); await shot("leave");
  await key("Escape"); await gone("#dialogs .dl-over");
  ok((await code()).trim() === "lost = 1", "another project doesn't open over it without a yes");
  await click(".fv-clash button", "Keep mine"); await until("mine on the disk", () => read("cart.py") === "lost = 1\n"); await gone("#notices .dn > *");
  ok(true, "once it is saved, the notice is gone");

  // Answers of mentat that come late or not at all (hold them back, or let them go).
  await run(`{ const real = window.dispatchEvent.bind(window); let held = []; window.__hold = "";
    window.dispatchEvent = (e) => { if (__hold && e.data?.type === __hold) { held.push(e); return true; } return real(e); };
    window.__go = () => { __hold = ""; const all = held; held = []; all.forEach(real); }; window.__held = () => held.length; }`);
  const ime = (text) => cdp("Input.imeSetComposition", { text, selectionStart: text.length, selectionEnd: text.length }), look = () => run(`dispatchEvent(new Event("focus"))`);
  await click(".cm-line", ""); await key("a", CTRL); await ime("\u304b"); await until("the save of half a word", () => read("cart.py").trim() === "\u304b"); await until("its end", async () => !(await dot()));
  fs.writeFileSync(file("cart.py"), "\u304b\nagent = 1\n"); await run(`__hold = "file"`); await look(); await until("the newer file", () => run("__held()")); await run("__go()");
  await ime("\u304b\u306a"); await sleep(1500);
  ok(read("cart.py") === "\u304b\nagent = 1\n", "while letters are put together, a save writes nothing over a newer file");
  await cdp("Input.insertText", { text: "\u4eee\u540d" }); await until("the question", () => spot(".fv-clash button", "Take theirs"));
  ok((await code()).trim() === "\u4eee\u540d", "and what was typed is still there, with the question");
  await run(`__hold = "file"`); await click(".fv-clash button", "Take theirs"); await until("the answer", () => run("__held()"));
  await click("#fileView .fv-btn", "Close"); await gone("#fileView"); await run("__go()"); await gone("#notices .dn > *");
  await open("cart.py", "agent = 1"); await sleep(1500);
  ok(read("cart.py") === "\u304b\nagent = 1\n" && !(await dot()), "Take theirs stays theirs when the tab is closed right after it");
  await click(".cm-line", ""); await key("a", CTRL); await run(`__hold = "file_save"`); await write("slow = 1\n");
  await shows(".fv-foot", "mentat hasn't answered, so this waits to be saved."); await until("the save", () => read("cart.py") === "slow = 1\n"); await shot("no-answer");
  await look(); await sleep(1000); await write("slower = 1\n"); await sleep(300); ok(!(await spot(".fv-clash button", "Keep mine")) && (await text(".fv-foot")).includes("hasn't answered"), "a save without an answer says so, also after more typing and another look at the file");
  await click("#fileView .fv-btn", "Close"); await gone("#fileView"); await shows("#notices", "cart.py isn't saved. mentat hasn't answered"); await shot("no-answer-closed");
  await click("#notices button", "Open it"); await until("the text", async () => (await code()).includes("slower = 1"));
  ok(!(await spot(".fv-clash button", "Keep mine")) && (await text(".fv-foot")).includes("hasn't answered"), "opened again it says the same, and doesn't take its own save for a change by something else");
  await run("__go()"); await until("the save", () => read("cart.py") === "slow = 1\nslower = 1\n"); await until("the dot's end", async () => !(await dot())); await gone("#notices .dn > *");
  ok(!(await spot(".fv-foot", "answered")), "once it answers, everything typed is saved and the words go");

  // `mentat web --dir` in a terminal asks the page first, and opens at once what loses nothing.
  const other = path.join(home, "other"); fs.mkdirSync(other); fs.writeFileSync(path.join(other, "cart.py"), "other = 1\n");
  const access = path.join(home, ".config", "mentat", "access.json");
  fs.writeFileSync(access, JSON.stringify({ ...JSON.parse(fs.readFileSync(access, "utf8")), trusted_folders: [fs.realpathSync(shop), fs.realpathSync(other)] }));
  const terminal = async (dir) => { const p = start(python(ROOT), anyPort(dir), env); await until("the terminal", () => p.exitCode !== null); return p.said; };
  const inProject = (name) => until("the project " + name, () => spot("#left button", name));
  await click(".cm-line", ""); await key("a", CTRL); await write("lost = 3\n"); fs.writeFileSync(file("cart.py"), "theirs = 4\n"); await until("the question", () => spot(".fv-clash button", "Keep mine"));
  ok(/asks you first/.test(await terminal(other)), "a terminal that wants another project says that the page asks first");
  await shows("#dialogs", "cart.py can't be saved."); await shot("terminal");
  await key("Escape"); await gone("#dialogs .dl-over"); await sleep(300);
  ok((await code()).trim() === "lost = 3" && await spot("#left button", "shop"), "after a no the text and the project stay");
  await click(".fv-clash button", "Keep mine"); await until("mine on the disk", () => read("cart.py") === "lost = 3\n");
  await click(".cm-line", ""); await key("a", CTRL); await write("kept = 1\n");
  ok(!/asks you first|didn't answer/.test(await terminal(other)) && read("cart.py") === "kept = 1\n", "what can be saved is saved before the other project opens");
  await inProject("other"); await terminal(shop); await inProject("shop");
  await open("cart.py", "kept = 1");

  await click(".cm-line", ""); await key("a", CTRL); await write("lost = 2\n"); fs.writeFileSync(file("cart.py"), "theirs = 3\n"); await spot(".fv-clash button", "Keep mine");
  web.kill();
  await until("the last words", () => run(`document.querySelector(".page-typed")?.value === "lost = 2\\n"`)); await shot("over");
  ok(true, "when mentat stops, what isn't saved stays on the page to copy");
  ok(!b.errors.length, "no script errors" + (b.errors.length ? ": " + b.errors[0] : ""));
  b.close();
}

/** A worker's copy of the project: what is typed there is saved there before another chat, whose files are others, opens. */
async function copies() {
  const home = path.join(temp, "home2"), shop = path.join(home, "shop"), copy = () => path.join(shop, ".mentat", "worktrees", fs.readdirSync(path.join(shop, ".mentat", "worktrees"))[0], "cart.py");
  fs.mkdirSync(shop, { recursive: true }); fs.writeFileSync(path.join(shop, "cart.py"), "items = []\n");
  const git = (...a) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", ...a], { cwd: shop });
  git("init", "-q", "-b", "main"); git("add", "."); git("commit", "-qm", "start");
  const url = await fakeModel({ model: "fake:1b", turns: [
    { when: "^raise it", steps: [{ tool: { name: "dispatch_worker", arguments: { notes: "cart-notes", title: "Raise it" } } }] },
    { when: "cart-notes", steps: [{ tool: { name: "read_file", arguments: { path: "cart.py" } } }] },
    { when: "cart-notes", steps: [{ tool: { name: "replace_in_file", arguments: { path: "cart.py", old: "[]", new: "[1]" } } }] }], default: "All done." });
  const web = start(python(ROOT), anyPort(shop), pageHome(ROOT, home, shop, { theme: undefined, orchestrator: true, workerWorktrees: true, autoEdit: true, autoChecks: false }, url));
  const b = await browser(), page = await b.open(await address(web)), { run, cdp } = page, { click, key, write, shows, spot } = hands(page);
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
  last = async (name = "failed") => { if (shots) fs.writeFileSync(path.join(shots, name + ".png"), Buffer.from((await cdp("Page.captureScreenshot")).result.data, "base64")); };
  const code = () => run(`document.querySelector("#fileView .cm-content")?.innerText.trim() || ""`), rest = () => until("mentat at rest", () => run(`!document.querySelector("#left .work")`));
  const say = async (text) => { await run(`document.getElementById("input").focus()`); await write(text); await key("Enter"); await shows("#log", "All done."); await rest(); };
  await until("the page", () => spot("#left button", "New chat"));  // the box is in the page before its keys work
  await say("hello there");
  await click("#left button", "New chat"); await until("the empty chat", () => run(`!document.querySelector("#log")?.innerText.includes("All done.")`));
  await say("raise it");
  await until("the worker's change", () => fs.existsSync(path.join(shop, ".mentat", "worktrees")) && fs.readFileSync(copy(), "utf8") === "items = [1]\n");
  await click("#left button", "Files"); await click("#left .t-rows .row", "cart.py"); await until("the copy", async () => (await code()) === "items = [1]");
  await click(".cm-line", ""); await key("a", CTRL);
  // Before it saves by itself, and with the text that the project's own file has: that looked saved.
  await write("items = []\n");
  await click("#left button", "Files"); await click("#left .row", "hello there");
  await until("the older chat", () => run(`document.querySelector("#log")?.innerText.includes("hello there")`));
  await until("the save", () => fs.readFileSync(copy(), "utf8") === "items = []\n"); await sleep(1500);
  ok(!(await spot(".fv-clash")) && fs.readFileSync(path.join(shop, "cart.py"), "utf8") === "items = []\n", "what is typed in a worker's copy is saved there before another chat opens");
  // What can't be saved there says so in the other chat, and waits for its own file.
  const own = () => fs.readFileSync(path.join(shop, "cart.py"), "utf8"), chat = async (name) => { await click("#left .row", name); await until(name, () => run(`document.querySelector("#log")?.innerText.includes(${JSON.stringify(name)})`)); };
  await chat("raise it"); await until("the copy again", async () => (await code()) === "items = []" && await run(`!document.querySelector(".fv-clash")`));
  await sleep(500); await click(".cm-line", ""); await key("a", CTRL); await write("mine = 1\n"); fs.writeFileSync(copy(), "theirs = 1\n");
  await until("the question", () => spot(".fv-clash button", "Keep mine"));
  await chat("hello there");
  await until("the word about the copy", () => spot(".fv-clash button", "Save mine here")); await last("copy");
  ok(!(await spot(".fv-clash button", "Keep mine")) && own() === "items = []\n" && (await code()) === "mine = 1", "after a chat change the question says that the file is another copy");
  await chat("raise it"); await until("the first question", () => spot(".fv-clash button", "Keep mine")); await click(".fv-clash button", "Keep mine");
  await until("mine in the copy", () => fs.readFileSync(copy(), "utf8") === "mine = 1\n");
  ok(own() === "items = []\n", "back in its chat it is saved where it was typed, and the other file stays as it is");
  ok(!b.errors.length, "no script errors" + (b.errors.length ? ": " + b.errors[0] : ""));
  b.close(); web.kill();
}

let failed = 0, last = async () => {};  // a picture of where it failed
try { await main(); await copies(); } catch (e) { failed = 1; console.error("FAIL " + e.message); await last(); } finally { await end(); }
process.exit(failed);
