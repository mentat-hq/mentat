// The tabs of the files that are open beside the chat, on mentat's own page with real answers from `mentat web`.
//   node scripts/uicheck/page_tabs.mjs [--shots DIR]
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { address, browser, end, fakeModel, hands, ok, sleep, start, temp, until } from "./page_browser.mjs";
import { anyPort, pageHome, python } from "./page_start.mjs";

const ROOT = path.join(path.dirname(new URL(import.meta.url).pathname), "..", ".."), shots = process.argv[process.argv.indexOf("--shots") + 1 || Infinity];
const home = path.join(temp, "home"), shop = path.join(home, "shop"), ALT = 1, CTRL = 2, SHIFT = 8;
const file = (name) => path.join(shop, name);

async function main() {
  fs.mkdirSync(file("src/shop"), { recursive: true });
  const names = Array.from({ length: 12 }, (_, i) => `part_${String(i + 1).padStart(2, "0")}.py`);
  for (const n of names) fs.writeFileSync(file(n), `name = "${n}"\n`);
  fs.writeFileSync(file("src/shop/checkout.py"), "total = 0\n"); fs.writeFileSync(file("src/part_01.py"), "other = 1\n");
  const git = (...a) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", ...a], { cwd: shop });
  git("init", "-q", "-b", "main"); git("add", "."); git("commit", "-qm", "start");
  const url = await fakeModel({ model: "fake:1b", turns: [], default: "Hello there." });
  const web = start(python(ROOT), anyPort(shop), pageHome(ROOT, home, shop, { theme: undefined, orchestrator: false, workerWorktrees: false, autoChecks: false }, url));
  const b = await browser(), page = await b.open(await address(web)), { run, cdp } = page, { click, key, write, shows, gone, spot } = hands(page);
  const size = (width) => cdp("Emulation.setDeviceMetricsOverride", { width, height: 800, deviceScaleFactor: 1, mobile: false });
  const shot = async (name) => { if (shots) { fs.mkdirSync(shots, { recursive: true }); fs.writeFileSync(path.join(shots, name + ".png"), Buffer.from((await cdp("Page.captureScreenshot")).result.data, "base64")); } };
  last = () => shot("failed");
  const tabs = async () => JSON.parse(await run(`JSON.stringify([...document.querySelectorAll(".fv-tab")].map((t) => t.querySelector(":scope > span").innerText + (t.classList.contains("look") ? "?" : "") + (t.getAttribute("aria-selected") === "true" ? "*" : "")))`));
  const are = (...want) => until("the tabs " + want.join(" "), async () => (await tabs()).join(" ") === want.join(" ")).catch(async (e) => { throw new Error(`${e.message}, there are ${(await tabs()).join(" ")}`); });
  const code = (has) => until(has, () => run(`(document.querySelector("#fileView .cm-content")?.innerText || "").includes(${JSON.stringify(has)})`));
  const row = async (name, twice) => {
    const at = await until(name, () => spot("#left .t-rows .row", name));
    for (const n of twice ? [1, 2] : [1]) for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", { type, ...at, button: "left", clickCount: n });
  };
  const box = (sel) => run(`(({ left, right, top, height }) => ({ left, right, top, height }))(document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect())`);
  await size(1440);
  await click("#left button", "Files");

  await row("part_01.py"); await are("part_01.py?*"); await row("part_02.py"); await are("part_02.py?*"); await code("part_02");
  ok(true, "a file that is only looked at gives its tab to the next one");
  const first = [await box(".fv-head"), await box(".cm-line")];
  await row("part_01.py", true); await are("part_01.py*"); await row("part_02.py"); await code("part_02"); await run(`document.querySelector("#fileView .cm-content").focus()`);
  await write("x = 1\n"); await are("part_01.py", "part_02.py*");
  ok(await run(`document.querySelectorAll(".fv-tab .ed-dot.on").length === 1`), "two clicks or typing keep it, and the dot says what isn't saved");
  await until("the save", () => fs.readFileSync(file("part_02.py"), "utf8").includes("x = 1"));
  await row("src"); await row("shop"); await row("checkout.py"); await are("part_01.py", "part_02.py", "checkout.py?*");
  ok(await run(`document.querySelector(".fv-title").innerText.replace(/\\s+/g, " ") === "src / shop / checkout.py"`), "the row under the tabs says where the file is"); await shot("three");

  await key("PageDown", CTRL); await are("part_01.py*", "part_02.py", "checkout.py?"); await key("PageUp", CTRL); await key("PageUp", CTRL); await are("part_01.py", "part_02.py*", "checkout.py?");
  await key("Tab", CTRL); await are("part_01.py", "part_02.py", "checkout.py?*"); await key("1", ALT); await are("part_01.py*", "part_02.py", "checkout.py?");
  await key("w", CTRL); await are("part_02.py", "checkout.py?*"); await key("t", CTRL + SHIFT); await are("part_02.py", "checkout.py?", "part_01.py*");
  ok(true, "the keys go along, to the last used, to a number, close and bring back");
  await key("b", CTRL + ALT); await gone("#fileView"); await key("b", CTRL + ALT); await are("part_02.py", "checkout.py?", "part_01.py*");
  ok(true, "the column goes away and comes back with its tabs");
  await run(`document.querySelector("#input").focus()`); await page.reload(); await are("part_02.py", "checkout.py?", "part_01.py*"); await code("part_01");
  ok(await run(`document.activeElement.id !== "fileView" && !document.activeElement.closest("#fileView")`), "a reload keeps them, and the keyboard is not taken");

  for (const n of names) await row(n, true);
  await until("ten", async () => (await tabs()).length === 10); await code("part_12");
  const many = [await box(".fv-head"), await box(".cm-line")];
  ok(JSON.stringify(many) === JSON.stringify(first) && many[0].height === 36, "twelve files: ten tabs, the row and the first line stay where they were");
  const seen = () => run(`(() => { const r = document.querySelector(".fv-tabs").getBoundingClientRect(), t = document.querySelector(".fv-tab[aria-selected=true]").getBoundingClientRect(); return t.top === r.top && t.right <= r.right + 1; })()`);
  ok(await seen() && await run(`+document.querySelector(".fv-more").innerText > 0`), "the shown one is always to see, a number counts the rest"); await shot("many");
  await click(".fv-more", ""); await shot("list"); await click("#dialogs [role=option]", "part_05.py"); await until("part_05", async () => (await tabs()).includes("part_05.py*")); ok(await seen(), "the number opens the list of all");
  await run(`[...document.querySelectorAll("#left .t-rows .row")].find((r) => r.dataset.path === "src/part_01.py").click()`);
  await code("other"); ok((await tabs()).includes("src/part_01.py?*") || (await tabs()).includes("part_01.py?*"), "a file with the name of another one"); await shot("same");

  await row("part_12.py", true); await code("part_12"); await sleep(300); fs.rmSync(file("part_12.py")); await run(`dispatchEvent(new Event("focus"))`);
  await until("the red tab", () => run(`document.querySelector(".fv-tab[aria-selected=true]").classList.contains("gone")`)); await code("part_12");
  ok(await run(`document.querySelector("#fileView .cm-content").getAttribute("aria-readonly") === "true"`), "a deleted file keeps its tab, red, and its text to read"); await shot("deleted");
  await row("part_10.py"); await code("part_10"); await key("Tab", CTRL); await until("what it was", () => run(`Boolean(document.querySelector(".fv-tab.gone[aria-selected=true]")) && document.querySelector(".fv-body").innerText.includes("part_12.py")`));
  await row("part_10.py", true); await code("part_10"); await run(`document.querySelector("#fileView .cm-content").focus()`); fs.rmSync(file("part_10.py")); await write("typed = 1\n");
  await row("part_11.py", true); await code("part_11"); await row("part_10.py"); await code("typed = 1");
  ok(await run(`document.querySelector("#fileView .cm-content").getAttribute("aria-readonly") === "true" && document.querySelector(".fv-tab[aria-selected=true]").innerText.includes("part_10")`), "what was typed in a file that is deleted is still there after another tab");
  await key("Tab", CTRL); await write("lost"); await code("part_11"); await sleep(1500);
  ok(fs.readFileSync(file("part_11.py"), "utf8") === 'name = "part_11.py"\n' && !fs.existsSync(file("part_10.py")), "keys pressed while the next file loads go nowhere");
  await key("Tab", CTRL); await code("typed = 1"); await key("w", CTRL); await shows("#notices", "part_10.py isn't saved."); await shot("notice");
  ok(true, "closing the tab of what can't be saved says so");
  for (let i = 0; i < 10; i++) { await key("w", CTRL); await sleep(60); }
  await gone("#fileView"); ok(await run(`!document.body.classList.contains("fv-open")`), "with the last tab the column closes");

  // A saved analysis whose query another program changed: Run asks about the new one. Without the person's yes nothing goes out.
  const query = (table) => fs.writeFileSync(file("yield.mentat"), JSON.stringify({ mentat: 1, id: "y13ldt4bs1", version: 1, name: "Yield", tables: { t: { from: { database: "snowflake/acme-plant1/fab", sql: [`SELECT lot, pct FROM ${table}`] }, expect: { lot: { kind: "category" }, pct: { kind: "number" } } } },
    charts: { c: { title: "Yield", table: "t", chart: { chart: "compare", y: "pct", group: "lot" } } } }));
  const asks = (table) => until("the question about " + table, () => run(`(document.querySelector(".an-query")?.innerText || "").includes("FROM ${table}") && document.querySelector(".an-run").ariaLabel === "Run"`));
  query("wafers"); await run(`mentatApp.Files.openFile("yield.mentat")`);
  await until("the analysis", () => run(`document.querySelector(".an-from")?.innerText === "Not run yet"`)); await click(".an-run"); await asks("wafers");
  await click(".an-sign .yn:not(.yes)"); await gone(".an-sign");
  query("lots"); await click(".an-run"); await asks("lots"); await sleep(600); await asks("lots");
  ok(true, "a query that changed since the file was opened is asked about, and the question stays"); await shot("query");
  await key("w", CTRL); await gone("#fileView");
  await size(700); await key("p", CTRL); await until("the list", () => spot("#dialogs", "part_02.py")); await key("Enter"); await until("a file", () => run(`Boolean(document.querySelector("#fileView .cm-content"))`)); await shot("narrow"); await seen();
  ok(!b.errors.length, "no script errors" + (b.errors.length ? ": " + b.errors[0] : ""));
  b.close();
}

let failed = 0, last = async () => {};  // a picture of where it failed
try { await main(); } catch (e) { failed = 1; console.error("FAIL " + e.message); await last(); } finally { await end(); }
process.exit(failed);
