// The terminal opens under a file, runs the tests, and suggests the rest of a git command.
import { execFileSync } from "node:child_process";
import { until } from "../page_browser.mjs";

export const files = {
  "../.bashrc": "PS1='sam@laptop:\\w$ '\n",
  "test_checkout.py": `import unittest
from checkout import shipping


class Shipping(unittest.TestCase):
    def test_small_orders_pay(self):
        self.assertEqual(shipping(20_00), 4_99)

    def test_big_orders_ship_free(self):
        self.assertEqual(shipping(80_00), 0)
` };

export async function play({ shop, run, cdp, press, key, type, sleep }) {
  execFileSync("git", ["branch", "spring-sale"], { cwd: shop });
  const has = (what) => until(what, () => run(`document.querySelector("#term")?.innerText.replace(/\\u00a0/g, " ").includes(${JSON.stringify(what)})`));
  await press("#left button", "Files");
  await press("#left .t-rows .row", "checkout.py");
  await sleep(700);
  for (const t of ["keyDown", "keyUp"]) await cdp("Input.dispatchKeyEvent", { type: t, key: "Dead", code: "Backquote", modifiers: 2, windowsVirtualKeyCode: 192 });
  await has("sam@laptop:~/shop$");
  await sleep(600);
  await type("python3 -m unittest", 45);
  await sleep(250);
  await key("Enter");
  await has("Ran 2 tests");
  await sleep(1100);
  await type("git sw", 90);
  await has("Switch branches");
  await sleep(700);
  await key("Tab");
  await has("spring-sale");
  await sleep(900);
  await key("Tab");
  await sleep(300);
  await key("Enter");
  await has("Switched to branch");
  await sleep(1800);
}
