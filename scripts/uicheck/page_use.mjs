// An everyday hour on mentat's own page, with real answers from `mentat web` and only the model faked: a change is looked at and
// taken, files, a picture and a commit's changes are read, another project is opened (first refused, then trusted), chats are
// searched, undone, stopped and deleted. Names from the disk that look like code stay text.
//   node scripts/uicheck/page_use.mjs [--shots DIR]
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { address, browser, end, fakeModel, hands, ok, sleep, start, temp, until } from "./page_browser.mjs";
import { anyPort, pageHome, python } from "./page_start.mjs";

const ROOT = path.join(path.dirname(new URL(import.meta.url).pathname), "..", ".."), shots = process.argv[process.argv.indexOf("--shots") + 1 || Infinity];
const home = path.join(temp, "home"), shop = path.join(home, "development", "shop"), wafers = path.join(home, "development", "wafer-maps");
const evil = "<img src=x onerror=window.pwned=1>.py", LONG = "A question with so many words that its row on the left cannot show all of them";
const PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==";
const read = (file) => fs.readFileSync(path.join(shop, file), "utf8");

/** Forty lines, every other one too long for the view, with this near its end and more after it. */
const cart = (last) => "items = []\na = 1\na = 2\n" + Array.from({ length: 20 }, (_, i) => `total_${i} = add(first_number, second_number, third_number, fourth_number, fifth_number, ${last})  # ${"and more ".repeat(12)}\nb = ${i}\n`).join("");

function repo(at, files) {
  for (const [name, text] of Object.entries(files)) {
    fs.mkdirSync(path.dirname(path.join(at, name)), { recursive: true });
    fs.writeFileSync(path.join(at, name), text);
  }
  const git = (...a) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", ...a], { cwd: at });
  git("init", "-q", "-b", "main"); git("add", "."); git("commit", "-qm", "start");
}

async function main() {
  repo(shop, { "checkout.py": "FREE = 5000\n\n\ndef shipping(amount):\n    return 0 if amount > FREE else 499\n", "src/cart.py": cart("limit=100"), "logo.png": Buffer.from(PNG, "base64") });
  fs.writeFileSync(path.join(shop, "src/cart.py"), cart("max_rows=250"));
  repo(wafers, { "load.py": "x = 1\n", "AGENTS.md": "Be brief.\n" });
  const tool = (name, args) => ({ tool: { name, arguments: args } });
  const url = await fakeModel({ model: "fake:1b", turns: [
    { when: "ship free", steps: [tool("replace_in_file", { path: "checkout.py", old: "amount > FREE", new: "amount >= FREE" }), tool("write_file", { path: evil, content: "print(1)\n" })] },
    { when: "slow", steps: [{ hold: "h" }, { say: "Held." }] }], default: "Hello there." });
  const env = pageHome(ROOT, home, shop, { theme: undefined, orchestrator: false, workerWorktrees: false, autoChecks: false }, url);
  const web = start(python(ROOT), anyPort(shop), env), b = await browser(), page = await b.open(await address(web));
  const { run, cdp } = page, str = JSON.stringify;
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });

  const { spot, mouse, hover, click, key, write, shows, gone, text } = hands(page);
  const idle = () => until("mentat at rest", () => run(`!document.body.classList.contains("busy") && !document.querySelector("#left .work")`));
  const focus = () => run("document.activeElement?.id || ''");
  const say = async (t) => { await click("#input"); await write(t); await key("Enter"); };
  const shot = async (name) => { if (shots) { fs.mkdirSync(shots, { recursive: true }); fs.writeFileSync(path.join(shots, name + ".png"), Buffer.from((await cdp("Page.captureScreenshot")).result.data, "base64")); } };

  /** The change as one line: the old sign struck, the new one beside it. */
  const changed = () => until("the edited line", () => run(`[...document.querySelectorAll("#fileView .fv-l.edit")].some((l) => l.querySelector("del").innerText === ">" && l.querySelector("ins").innerText === ">=")`));

  last = () => shot("failed");
  await until("the project's name", async () => (await text("#left .l-project .row")) === "shop");
  await until("the keyboard in the message box", async () => (await focus()) === "input");
  ok(true, "the page opens the project, with the keyboard in the message box");

  await say(LONG);
  await shows("#log", "Hello there.");
  await idle();
  await click("#left button", "New chat");
  await until("an empty chat", async () => !(await text("#log")).includes("Hello there."));
  await say("ship free please");
  await click(".card button", "Open diff");
  await changed();
  await shot("card");
  ok(read("checkout.py").includes("amount > FREE"), "a change shows beside the chat before the yes");
  await page.reload();
  await changed();
  ok(true, "also after a reload while it waits");
  await click(".card button", "Accept");
  await until("the second card", () => read("checkout.py").includes(">= FREE") && spot(".card button", "Accept"));
  await click(".card button", "Accept");
  await shows("#log", "Hello there.");
  await idle();

  await until("the count of changes", async () => (await text("#left .l-n")) === "3");
  await click("#left button", "Changes");
  await shows("#left .t-rows .row", evil);
  await shot("changes");
  await click("#left .t-rows .row", "checkout.py");
  await changed();
  const copied = await run(`(() => { const all = document.querySelector("#fileView .edit .fv-t"); getSelection().selectAllChildren(all); const t = String(getSelection()); getSelection().removeAllRanges(); return t.trim(); })()`);
  ok(copied === "return 0 if amount >= FREE else 499", "a line with a small edit is copied as it is now");
  ok(await spot("#left .t-rows .row", evil), "Changes lists the files on the left, shows one beside the chat and stays");
  await click("#left .t-rows .row", "cart.py");
  const wraps = () => run(`(() => {
    const view = document.querySelector("#fileView .fv-text"), box = view.getBoundingClientRect(), all = [...view.querySelectorAll(".fv-l")], at = all.map((l) => l.getBoundingClientRect()), one = view.querySelector(".fv-l.edit .wrap");
    if (!one) return null;
    getSelection().selectAllChildren(one); const copied = String(getSelection()).trim(); getSelection().removeAllRanges();
    return { copied, joined: at.every((r, i) => !i || Math.abs(r.top - at[i - 1].bottom) < 1), seen: [...view.querySelectorAll(".wrap :is(del, ins)")].every((e) => e.getBoundingClientRect().right <= box.right), end: Math.abs(at.at(-1).bottom - box.top + view.scrollTop - view.scrollHeight) < 1,
      top: all.find((_, i) => at[i].bottom > box.top + 1).innerText }; })()`);
  await until("a wrapped line", wraps);
  const small = await wraps();
  ok(small.joined && small.end && small.seen, "a line whose edit is past the edge wraps, and every line begins where the one above it ends");
  ok(small.copied === cart("max_rows=250").split("\n")[3].trim(), "it is copied as one line, as it is now");
  await run(`document.querySelector("#fileView .fv-text").scrollTop = 200`);
  const topmost = (await wraps()).top;
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1100, height: 800, deviceScaleFactor: 1, mobile: false }); await sleep(300);
  const narrow = await wraps();
  ok(narrow.top === topmost && narrow.joined && narrow.seen, "in another width too, with the same line at the top");
  await shot("wrapped");
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
  await key("Escape"); await gone("#fileView");
  const tree = () => run(`[...document.querySelectorAll("#left .t-rows .row")].map((e) => e.innerText.trim())`), rows = () => run(`[...document.querySelectorAll("#dialogs .dl-label")].map((e) => e.innerText)`);
  await click("#left button", "Files");
  await until("every file", async () => (await tree()).join() === ["src", evil, "checkout.py", "logo.png"].join());
  await shot("files");
  await click("#left .t-rows .row", "logo.png");
  await until("the picture", () => run(`document.querySelector("#fileView img")?.naturalWidth > 0`));
  ok(true, "Files lists the project, folders first, and a picture shows as one");
  await click("#left .t-rows .row", "src"); await click("#left .t-rows .row", "cart.py");
  await shows("#fileView", "items = []");
  await key("p", 2);
  await until("the files by name", async () => (await rows()).length === 4);
  ok((await rows()).slice(0, 2).sort().join() === [evil, "checkout.py"].sort().join(), "Ctrl+P lists the changed files first");
  await shot("by-name");
  await write("logo"); await key("Enter");
  await until("the picture", () => run(`document.querySelector("#fileView img")?.naturalWidth > 0`));
  await cdp("Page.reload");
  await shows("#left .t-rows .row", "cart.py");
  ok(true, "after a reload the files and the open folder are there again");
  await click("#left .t-find"); await write("cart");
  await until("the file that fits", async () => (await tree()).join() === "src,cart.py");
  await key("Enter");
  await shows("#fileView", "items = []");
  await click("#fileView .fv-btn", "Close");
  await gone("#fileView");
  await click("#left button", "Files");
  await shows("#left .chat", "ship free");
  ok(true, "a name typed there and Enter opens the file, and Files again brings the chats back");

  // The menu, the project's folder and the row under it: one place for chats, files and changes, whatever is typed or under the mouse
  const fixed = () => run(`[...document.querySelectorAll("#left .l-foot > *, #left .l-acts .row, #left .l-project > .row, #left .day:first-child, #left .t-find")].filter((e) => e.checkVisibility()).map((e) => { const r = e.getBoundingClientRect(); return [r.top, r.height].join(); }).join(" ")`);
  const stands = await fixed();
  for (const name of ["Files", "Changes"]) {
    await click("#left button", name); await shows("#left .t-rows .row", "checkout.py");
    const moved = async (when) => ok(await fixed() === stands, `${name}: nothing above the list moves, ${when}`);
    await moved("with another list");
    await hover("#left .l-project > .row"); await moved("under the mouse");
    await run(`document.querySelector("#left .l-project > .row").focus()`); await key("ArrowDown"); await write("ch");
    await until("the filter", () => run(`document.activeElement.value === "ch"`)); await moved("with a name typed");
    await key("ArrowUp"); ok(await run(`document.activeElement.matches("#left .l-project > .row")`), "the arrows go from the folder to the filter and back");
    await click("#left button", name); await shows("#left .chat", "ship free");
  }
  ok(await fixed() === stands, "and the chats stand where they were");

  const place = () => run(`[...document.querySelectorAll("#left .chat")].map((c) => { const r = c.firstElementChild.getBoundingClientRect(); return [r.left, r.top, r.width, r.height].join(); }).join(" ")`);
  const before = await place();
  await hover("#left .chat:not([aria-current])", "A question");
  await until("the row's x", () => spot("#left .chat .l-x"));
  ok(await place() === before, "the mouse on a chat moves nothing");
  await shot("hover");

  await click("#left button", "Settings");
  for (const tab of ["Security", "Project", "Models", "App", "Agent"]) {
    await click("#settingsPage .tab", tab);
    await sleep(150);
    ok(await run(`[...document.querySelectorAll("#settingsPage *")].every((e) => !e.checkVisibility() || !/auto|scroll/.test(getComputedStyle(e).overflowY) || e.scrollHeight <= e.clientHeight + 1)`), `Settings, ${tab}: nothing to scroll`);
    await shot("settings-" + tab);
  }
  // The theme: dark until light is chosen, whatever the computer has
  const system = (value) => cdp("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value }] });
  const looks = () => run(`(() => { const c = getComputedStyle(document.documentElement); return (c.getPropertyValue("--vscode-foreground") === "#262220" && document.body.matches(".vscode-light") ? "light " : "dark ") + c.colorScheme; })()`);
  const choose = async (name) => { await click("#set-theme button", { dark: "Dark", light: "Light", computer: "Same" }[name]); await until(name + " chosen", () => run(`document.body.dataset.theme === "${name}"`)); };
  await system("light");
  ok(await looks() === "dark dark", "mentat is dark on a light computer");
  await click("#settingsPage .tab", "App");
  await choose("light"); await system("dark");
  ok(await looks() === "light light", "light, once chosen, also on a dark computer");
  await shot("theme-row");
  await choose("computer");
  for (const now of ["dark", "light"]) { await system(now); await until("the computer's " + now, async () => (await looks()) === `${now} ${now}`); }
  ok(true, "or as the computer is");
  await choose("dark"); await shot("theme-row-dark");
  await key("Escape"); await gone("#settingsPage");

  await click("#serverBtn"); await shot("menu");
  await click("#dialogs .dl-label", "Undo last edit");
  await until("the undo", () => !fs.existsSync(path.join(shop, evil)));
  ok(true, "Undo last edit takes the new file away again");
  await until("rest", async () => !(await spot("#dialogs .dl-box")));

  const other = async (from) => {
    await click(from); await click(".l-pop button", "Open a folder");
    if (!(await spot("#dialogs .dl-label", "development"))) await shows("#dialogs .dl-label", "development");
    await click("#dialogs .dl-label", "development"); await click("#dialogs .dl-label", "wafer-maps");
    await click("#dialogs .yn.yes", "wafer-maps");
    await shows(".l-box", "Do you trust this folder?");
  };
  await other("#left .l-project .row");
  await shot("trust");
  await key("Enter"); await sleep(400);  // past the first moment, where no click counts
  ok(await spot(".l-box .yes:focus"), "an Enter that comes too early only marks the yes button");
  const yes = await spot(".l-box .yes");
  for (const type of ["mousePressed", "mouseReleased"]) await mouse(type, yes, { button: "left", clickCount: 2 });
  ok(await spot(".l-box .yes"), "nor is the second half of a double-click");
  await key("Escape"); await gone(".l-box");
  const trusted = () => fs.readFileSync(path.join(home, ".config", "mentat", "access.json"), "utf8").includes("wafer-maps");
  ok(await text("#left .l-project .row") === "shop" && !trusted(), "Esc is a no: the old project stays, the folder is not trusted");
  await other("#projectLine .p-name");
  await sleep(700); await key("Enter");
  await until("the other project", async () => (await text("#left .l-project .row")) === "wafer-maps");
  await until("its empty chat", async () => trusted() && !(await text("#log")).includes("ship free please") && !(await text("#left .l-n")) && !(await text("#left .l-list")).includes("A question"));
  await until("both saved chats", () => run(`(() => { window.dispatchEvent(new MessageEvent("message", { data: { type: "sessions", sessions: [{ id: "1", title: "Older", ts: 1, turns: 1 }], current: { ts: 2, title: "Open last" } } }));
    return [...document.querySelectorAll("#left .chat")].map((e) => e.innerText.trim() + (e.querySelector(".l-x") ? " x" : "")).join() === "Open last,Older x"; })()`));
  ok(true, "while mentat starts, the list has every saved chat, also the one it will open again");
  await say("hello");
  await shows("#log", "Hello there.");
  await idle();
  ok(true, "after the yes the other project opens, with its own chats and no changes");
  await shot("other");
  // Back to the first one from under the message box, with words typed
  const line = () => run(`(() => { const r = (q) => { const b = document.querySelector(q).getBoundingClientRect(); return [b.left, b.top, b.height].join(); }; return [r("#composerCard"), r("#serverBtn"), r("#projectLine")].join(" "); })()`);
  await click("#input"); await write("typed words");
  const stood = await line(), named = () => text("#projectLine .p-name");
  ok(await named() === "wafer-maps", "the line under the message box names the project");
  await click("#projectLine .p-name"); await spot("#projectLine .l-pop .row", "shop");
  await shot("line-up");
  ok(await run(`(() => { const p = document.querySelector("#projectLine .l-pop").getBoundingClientRect(); return p.top >= 0 && p.bottom <= document.querySelector("#projectLine .p-name").getBoundingClientRect().top; })()`), "in a chat that has begun its list opens upwards");
  await key("Escape"); ok(await run(`!document.querySelector(".l-pop") && document.activeElement.matches("#projectLine .p-name")`), "Esc closes it, and the keyboard stays on the name");
  await key("Enter"); await until("the list again", () => spot("#projectLine .l-pop .row", "shop"));
  await key("ArrowDown"); ok(await run(`document.activeElement.innerText.startsWith("shop")`), "the arrows go through it");
  await key("Enter");
  await until("the first project", async () => (await text("#left .l-project .row")) === "shop" && (await named()) === "shop");
  await until("the keyboard in the message box", async () => (await focus()) === "input");
  const typed = () => run(`document.querySelector("#input").value`);
  ok(await typed() === "typed words", "what was typed comes along to the other project");
  await shows("#log", "ship free please");  // its last chat comes back a moment after the empty one
  await page.reload();
  await until("the typed words after a reload", async () => (await typed()) === "typed words");
  ok(true, "and is there after a reload");
  await until("the names", async () => (await named()) === "shop" && (await text("#modelBadge")) !== "");
  await shows("#log", "ship free please");
  await click("#left button", "New chat");
  await until("the new chat", () => run(`!!document.querySelector("#log > .welcome")`)); await sleep(700);  // the message box moves up
  await click("#projectLine .p-name"); await spot("#projectLine .l-pop .row", "wafer-maps");
  await shot("line-down");
  ok(await run(`document.querySelector("#projectLine .l-pop").getBoundingClientRect().top >= document.querySelector("#projectLine .p-name").getBoundingClientRect().bottom`), "on a new chat it opens downwards");
  await key("Escape");
  await run(`(() => { const i = document.querySelector("#input"); i.value = ""; i.dispatchEvent(new Event("input")); })()`);
  ok(stood.split(" ").map((r) => r.split(",")[0]).join() === (await line()).split(" ").map((r) => r.split(",")[0]).join(), "no other name moves the line's ends");
  await click("#left .chat", "ship free");
  await shows("#log", "ship free please");
  await page.reload();
  await shows("#log", "ship free please");
  ok(true, "back in the first project its chat opens, also after a reload");

  await click("#left button", "New chat");
  await say("slow one");
  await until("a run", () => run(`!!document.querySelector("#left .chat[aria-disabled]")`));
  await click("#left .chat[aria-disabled]"); await sleep(200);
  await click("#projectLine .p-name"); await click("#projectLine .l-pop .row", "wafer-maps"); await sleep(200);
  ok(await text("#projectLine .p-name") === "shop" && await run(`document.querySelector("#projectLine .l-pop .row:not([aria-current])").dataset.tip === "Stop the run first"`), "nor another project");
  await key("Escape");
  ok((await text("#log")).includes("slow one"), "during a run no other chat opens");
  await click("#stopBtn"); await idle();
  ok(true, "Stop ends the run");
  await click("#left button", "Search");
  await shows("#dialogs .dl-label", "ship free");
  await shows("#dialogs .dl-label", "many words");
  for (const width of [1280, 360]) {
    await cdp("Emulation.setDeviceMetricsOverride", { width, height: 800, deviceScaleFactor: 1, mobile: false }); await sleep(150);
    ok(await run(`(() => { const name = [...document.querySelectorAll("#dialogs .dl-label")].find((e) => e.innerText.includes("many words")), date = name.nextElementSibling; return date.scrollWidth <= date.clientWidth && name.clientWidth > 40 && name.scrollWidth > name.clientWidth; })()`), `a long title leaves room for the chat's date, ${width} px wide`);
    await shot("long-title-" + width);
  }
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
  await write("many words");
  await until("the chat that fits", async () => (await rows()).length === 1);
  await shot("search");
  await key("Enter");
  await shows("#log", "Hello there.");
  await until("its row", () => spot("#left .chat[aria-current]", "A question"));  // the rows move up to here
  ok(true, "Search finds a chat and opens it");
  await hover("#left .chat:not([aria-current])", "ship free"); await click("#left .chat .l-x", "ship free");
  await until("one chat less", async () => !(await text("#left .l-list")).includes("ship free"));
  ok(true, "a chat can be deleted on the left");

  await run(`(() => { Object.defineProperty(document, "hasFocus", { value: () => false, configurable: true }); dispatchEvent(new Event("blur"));
    window.dispatchEvent(new MessageEvent("message", { data: { type: "approve_command", id: "none", command: "true" } })); })()`);
  await until("(1) in the title", () => run(`document.title.startsWith("(1) ")`));
  await sleep(300);
  ok(await run(`document.title.startsWith("(1) shop")`), "the tab's title says that something waits");
  await run(`(() => { delete document.hasFocus; dispatchEvent(new Event("focus")); })()`);
  await until("the plain title", () => run(`!document.title.startsWith("(1)")`));
  ok(!(await run("window.pwned")), "a file's name that looks like code stayed text");
  ok(!b.errors.length, "no script errors" + (b.errors.length ? ": " + b.errors[0] : ""));
  b.close();
}

let failed = 0, last = async () => {};  // a picture of where it failed
try { await main(); } catch (e) { failed = 1; console.error("FAIL " + e.message); await last(); } finally { await end(); }
process.exit(failed);
