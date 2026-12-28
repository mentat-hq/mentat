// The README's picture of mentat's page (docs/pictures/mentat-dark.png and -light.png): a small shop, one change beside its chat.
//   node scripts/uicheck/readme_picture.mjs
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { address, browser, end, fakeModel, start, temp, until } from "./page_browser.mjs";
import { anyPort, pageHome, python } from "./page_start.mjs";

const ROOT = path.join(path.dirname(new URL(import.meta.url).pathname), "..", ".."), to = path.join(ROOT, "docs", "pictures");
const home = path.join(temp, "home"), shop = path.join(home, "shop"), MODEL = "qwen3.8:27b-q3", ASK = "Orders of exactly $50 should ship free from now on";
const CODE = `"""What an order costs, in cents."""

FREE_FROM = 50_00
SHIPPING = 4_99


def subtotal(items):
    """The price of everything in the cart."""
    return sum(item["price"] * item["count"] for item in items)


def shipping(amount):
    """Free from FREE_FROM up."""
    if amount == 0 or amount > FREE_FROM:
        return 0
    return SHIPPING


def total(items):
    amount = subtotal(items)
    return amount + shipping(amount)
`;

async function main() {
  fs.mkdirSync(shop, { recursive: true });
  fs.writeFileSync(path.join(shop, "checkout.py"), CODE);
  const git = (...a) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", ...a], { cwd: shop });
  git("init", "-q", "-b", "main"); git("add", "."); git("commit", "-qm", "start");
  const url = await fakeModel({ model: MODEL, default: "Done.", turns: [{ when: "ship free", steps: [
    { tool: { name: "replace_in_file", arguments: { path: "checkout.py", old: "amount > FREE", new: "amount >= FREE" } } }] },
    { when: "ship free", steps: [{ say: "Orders of exactly $50.00 now ship free. In `checkout.py`, `shipping` compared with `>`; it is `>=` now." }] }] });
  const env = pageHome(ROOT, home, shop, { model: MODEL, orchestrator: false, workerWorktrees: false, autoChecks: false }, url);
  const web = start(python(ROOT), anyPort(shop), env), { cdp, run } = await (await browser()).open(await address(web));
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1200, height: 675, deviceScaleFactor: 2, mobile: false });
  const rest = () => until("mentat at rest", () => run("!!window.__mentat && !__mentat.state().busy && __mentat.quiet(300)"));
  const press = (sel, text) => until(text || sel, () => run(`(() => { const b = [...document.querySelectorAll(${JSON.stringify(sel)})].find((x) => x.checkVisibility() && (x.innerText + x.ariaLabel).includes(${JSON.stringify(text)})); b?.click(); return !!b; })()`));
  const said = (text) => until(text, () => run(`document.querySelector("#log").innerText.includes(${JSON.stringify(text)})`));
  await until("the model's name", () => run('document.querySelector("#modelBadge")?.textContent.length > 0'));
  for (const text of ["Add a discount code for spring", "Explain checkout.py", "What does the receipt show?"]) {
    await run(`__mentat.send(${JSON.stringify(text)})`);
    await said("Done.");
    await rest();
    await press("#left button", "New chat");
    await until("an empty chat", () => run('!document.querySelector("#log").innerText.includes("Done.")'));
  }
  await run(`__mentat.send(${JSON.stringify(ASK)})`);
  await press(".card button", "Accept");
  await said("it is >=");
  await rest();
  await press("#left button", "Changes");
  await press("#left .t-rows .row", "checkout.py");
  await until("the change", () => run('document.querySelector("#fileView").innerText.includes(">= FREE")'));
  // The scripted model answers at once, so its time would promise a speed that no real model has
  await run('document.querySelectorAll(".done-foot").forEach((e) => { e.style.visibility = "hidden"; })');
  await run("document.activeElement?.blur()");
  fs.mkdirSync(to, { recursive: true });
  for (const theme of ["dark", "light"]) {
    await cdp("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: theme }, { name: "prefers-reduced-motion", value: "reduce" }] });
    await rest();
    fs.writeFileSync(path.join(to, `mentat-${theme}.png`), Buffer.from((await cdp("Page.captureScreenshot")).result.data, "base64"));
  }
}

let failed = 0;
try { await main(); } catch (e) { failed = 1; console.error("FAIL " + e.message); } finally { await end(); }
process.exit(failed);
