// Undoing a whole run on mentat's own page, with real answers from `mentat web`: the button behind "Done" opens what the run
// changed, the ticked files go back, and come again.
//   node scripts/uicheck/page_undo.mjs [--shots DIR]
import fs from "node:fs";
import path from "node:path";
import { address, browser, end, fakeModel, hands, ok, start, temp, until } from "./page_browser.mjs";
import { anyPort, pageHome, python } from "./page_start.mjs";

const ROOT = path.join(path.dirname(new URL(import.meta.url).pathname), "..", ".."), shots = process.argv[process.argv.indexOf("--shots") + 1 || Infinity];
const home = path.join(temp, "home"), shop = path.join(home, "shop"), CTRL = 2, NOT_TEXT = Buffer.from([0, 1, 2, 3]);
const file = (name) => path.join(shop, name), there = (name) => fs.existsSync(file(name)), read = (name) => fs.readFileSync(file(name), "utf8");
const tool = (name, args) => ({ tool: { name, arguments: args } });

async function main() {
  fs.mkdirSync(path.join(shop, "src"), { recursive: true });
  const was = { "src/cart.py": "items = []\ntotal = 0\n", "src/old.py": "unused = 1\n" };
  for (const [name, text] of Object.entries(was)) fs.writeFileSync(file(name), text);
  fs.writeFileSync(file("logo.bin"), NOT_TEXT);
  const url = await fakeModel({ model: "fake:1b", turns: [
    { when: "clean up", steps: [
      tool("replace_in_file", { path: "src/cart.py", old: "items = []", new: "items = {}" }),
      tool("write_file", { path: "new.py", content: Array.from({ length: 400 }, (_, i) => `line_${i} = ${i}\n`).join("") }),
      tool("run_command", { command: "rm src/old.py logo.bin" })] },
    { when: "many files", steps: [tool("run_command", { command: "for i in 1 2 3 4 5 6 7 8 9 10 11 12; do echo $i > many$i.txt; done" })] }], default: "All done." });
  const env = pageHome(ROOT, home, shop, { orchestrator: false, workerWorktrees: false, autoChecks: false, autoEdit: true }, url);
  const web = start(python(ROOT), anyPort(shop), env), b = await browser(), page = await b.open(await address(web));
  const { run, cdp } = page, { click, key, write, text } = hands(page);
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
  const shot = async (name) => { for (const theme of shots ? ["dark", "light"] : []) {
    await cdp("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: theme }] });
    await until(theme, () => run(`document.body.classList.contains("vscode-${theme}")`));
    fs.mkdirSync(shots, { recursive: true }); fs.writeFileSync(path.join(shots, `${name}-${theme}.png`), Buffer.from((await cdp("Page.captureScreenshot")).result.data, "base64"));
  } };
  last = () => shot("failed");
  const work = async (what) => {
    const n = await run(`document.querySelectorAll(".done-foot").length`);
    await click("#input"); await write(what); await key("Enter");
    await until("the end of the run", async () => {
      await run(`[...document.querySelectorAll(".card button.primary")].filter((b) => !b.disabled && b.checkVisibility()).at(-1)?.click()`);
      return await run(`document.querySelectorAll(".done-foot").length`) > n;
    });
  };
  const button = () => run(`(document.querySelector(".run-btn")?.innerText || "").replace(/\\s+/g, " ")`), past = () => run(`!!document.querySelector(".run-btn.past")`);
  const head = () => text(".pc-top > span"), heads = () => run(`[...document.querySelectorAll(".pc-file")].map((f) => f.innerText.replace(/\\s+/g, " ").trim())`);
  const open = async (says) => { await click(".run-btn"); await until("the files", async () => (await head()) === says); };
  const tick = (path) => run(`document.querySelector('.pc-tick[aria-label="${path}"]').click()`);

  await until("the input", () => run(`!!document.activeElement?.closest("#input")`));
  await click("#autoModeBtn");
  await work("Please clean up the shop.");
  await until("the button", button);
  ok(await button() === "4 files +401 −2", "a finished run that changed files has a button behind Done");
  ok(await run(`(() => { const f = document.querySelector(".done-foot"), b = f.querySelector(".run-at"), h = f.offsetHeight; b.style.display = "none"; const same = f.offsetHeight === h; b.style.display = ""; return same; })()`), "the line is as high as without it");
  await open("Undo 4 of 4 files");
  ok(await run(`document.activeElement.matches(".pc-page")`), "it opens all files on one page, with the keyboard in it");
  const listed = await heads();
  ok(listed.some((h) => h === "logo.bin 4 B") && listed.some((h) => h === "new.py +400") && listed.some((h) => h === "cart.py src +1 −1"), "each file says how much changed, one without lines its size");
  ok(await run(`document.querySelectorAll(".pc-rows .fv-l").length < 300`), "lines far from the view are not drawn");
  await run(`document.querySelector(".pc-page").scrollTop = 6000`);
  await until("the lines further down", () => run(`document.querySelector(".pc-page").innerText.includes("line_250 = 250")`));
  ok(await run(`(() => { const p = document.querySelector(".pc-page").getBoundingClientRect(); return document.elementFromPoint(p.left + 60, p.top + 10).closest(".pc-file")?.innerText.includes("new.py"); })()`), "a file's head stays in sight over its lines");
  await run(`document.querySelector(".pc-page").scrollTop = 0`);
  await shot("run");

  await tick("new.py");
  ok(await head() === "Undo 3 of 4 files" && await run(`document.querySelector(".pc-top .pc-tick").getAttribute("aria-checked") === "mixed"`), "without its tick a file stays");
  await key("Enter", CTRL);
  await until("the undo", async () => await past() && await run(`!document.querySelector(".pc")`));
  ok(read("src/cart.py") === was["src/cart.py"] && read("src/old.py") === was["src/old.py"] && fs.readFileSync(file("logo.bin")).equals(NOT_TEXT) && there("new.py"), "Ctrl+Enter takes the others back, also what a command deleted");
  ok(await button() === "3 of 4 files +401 −2" && await run(`!!document.activeElement?.matches(".run-btn")`), "the page closes, the keyboard is on the button again, which says that 3 of 4 are undone");
  await shot("partly");

  await open("Redo 3 of 4 files");
  await click(".pc-turn");
  ok(await head() === "Undo 1 of 4 files" && (await heads()).filter((h) => h.includes("Undone already")).length === 3, "the other arrow shows what is still there to undo");
  await key("Enter", CTRL);
  await until("the rest", async () => await button() === "4 files +401 −2" && await past() && await run(`!document.querySelector(".pc")`));
  ok(!there("new.py"), "and undoes it");
  await shot("undone");

  fs.writeFileSync(file("src/cart.py"), "mine = 1\n");
  await open("Redo 3 of 4 files");
  ok((await heads()).some((h) => h === "cart.py src Changed after the run") && await run(`[...document.querySelectorAll(".pc-file")].find((f) => f.innerText.includes("cart.py")).querySelector(".pc-tick").disabled`), "a file that you changed since has no tick");
  await shot("stays");
  await run(`document.querySelector(".pc-top .pc-tick").click()`);
  ok(await head() === "Redo 0 of 4 files" && await run(`document.querySelector(".pc .yn.yes").disabled`), "with nothing ticked there is nothing to press");
  await key("Escape");
  await until("Esc", () => run(`!document.querySelector(".pc")`));
  await open("Redo 3 of 4 files");
  await key("Enter", CTRL);
  await until("the redo", async () => there("new.py") && !there("logo.bin") && await run(`!document.querySelector(".pc")`));
  ok(read("src/cart.py") === "mine = 1\n" && !there("src/old.py"), "redo brings the run's work back, and leaves yours");

  await cdp("Page.reload");
  await until("the page again", () => run(`!!document.querySelector(".done-foot.old .run-btn")`));
  ok((await button()).startsWith("4 files"), "after a reload the button is there again");
  await work("Now many files.");
  await until("the second button", () => run(`document.querySelectorAll(".run-btn").length === 2`));
  await run(`[...document.querySelectorAll(".run-btn")].at(-1).click()`);
  await until("12 files", async () => (await head()) === "Undo 12 of 12 files");
  ok(await run(`!document.querySelector(".pc-rows")`), "more than 10 files come folded");
  await run(`document.querySelector(".pc-name").click()`);
  ok(await run(`document.querySelectorAll(".pc-rows").length === 1`), "a click on a name unfolds it");
  await shot("many");
  await click(".pc .fv-head [aria-label=Close]");
  await until("closed", () => run(`!document.querySelector(".pc") && !document.body.classList.contains("fv-open")`));
  ok(true, "the x closes the column");
}

let failed = 0, last = async () => {};  // a picture of where it failed
try { await main(); } catch (e) { failed = 1; console.error("FAIL " + e.message); await last(); } finally { await end(); }
process.exit(failed);
