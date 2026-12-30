// The small shop of mentat's own pictures and films (readme_picture.mjs, film.mjs): a project, some older chats, a scripted model.
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { address, browser, fakeModel, start, temp, until } from "./page_browser.mjs";
import { anyPort, pageHome, python } from "./page_start.mjs";

export const ROOT = path.join(path.dirname(new URL(import.meta.url).pathname), "..", "..");
export const ASK = "Orders of exactly $50 should ship free from now on";
export const TURNS = [
  { when: "ship free", steps: [{ tool: { name: "replace_in_file", arguments: { path: "checkout.py", old: "amount > FREE", new: "amount >= FREE" } } }] },
  { when: "ship free", steps: [{ ms: 45, say: "Orders of exactly $50.00 now ship free. In `checkout.py`, `shipping` compared with `>`; it is `>=` now." }] }];
const FILES = { "checkout.py": `"""What an order costs, in cents."""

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
` };

/** Opens mentat on the shop with an empty chat. Its files are changed only by what is done with what comes back. */
export async function openShop({ model, files = {}, turns = TURNS, env: more = {} }) {
  const home = path.join(temp, "home"), shop = path.join(home, "shop"), str = JSON.stringify;
  fs.mkdirSync(shop, { recursive: true });
  for (const [name, text] of Object.entries({ ...FILES, ...files })) fs.writeFileSync(path.join(shop, name), text);
  const git = (...a) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", ...a], { cwd: shop });
  git("init", "-q", "-b", "main"); git("add", "."); git("commit", "-qm", "start");
  const url = await fakeModel({ model, default: "Done.", turns });
  const env = { ...pageHome(ROOT, home, shop, { model, orchestrator: false, workerWorktrees: false, autoChecks: false }, url), ...more };
  const web = start(python(ROOT), anyPort(shop), env), { cdp, run } = await (await browser()).open(await address(web));
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1200, height: 675, deviceScaleFactor: 2, mobile: false });
  const look = (scheme, motion) => cdp("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: scheme }, { name: "prefers-reduced-motion", value: motion }] });
  const rest = () => until("mentat at rest", () => run("!!window.__mentat && !__mentat.state().busy && __mentat.quiet(300)"));
  const press = (sel, text) => until(text, () => run(`(() => { const b = [...document.querySelectorAll(${str(sel)})].find((x) => x.checkVisibility() && (x.innerText + x.ariaLabel).includes(${str(text)})); b?.click(); return !!b; })()`));
  const said = (text) => until(text, () => run(`document.querySelector("#log").innerText.includes(${str(text)})`));
  await until("the model's name", () => run('document.querySelector("#modelBadge")?.textContent.length > 0'));
  // The scripted model answers at once, so its times would promise a speed that no real model has
  await run('document.head.append(Object.assign(document.createElement("style"), { textContent: ".done-foot, .live-time, .live-quote.detail, .wchip:is(.working, .needs) .wc-meta { visibility: hidden }" }))');
  for (const text of ["Add a discount code for spring", "Explain checkout.py", "What does the receipt show?"]) {
    await run(`__mentat.send(${str(text)})`);
    await said("Done.");
    await rest();
    await press("#left button", "New chat");
    await until("an empty chat", () => run('!document.querySelector("#log").innerText.includes("Done.")'));
  }
  return { shop, cdp, run, look, rest, press, said };
}
