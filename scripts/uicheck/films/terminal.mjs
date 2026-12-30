// The terminal opens under a file, lists files and commits in its colors, and suggests the rest of a git command.
import { execFileSync } from "node:child_process";
import { until } from "../page_browser.mjs";

// A desktop with a terminal of its own, so the button that opens that one is there, as on most computers. Nothing presses it.
export const env = { DISPLAY: ":0" };
export const files = {
  // Ubuntu's own prompt and `ls`, with a made-up name
  "../.bashrc": "PS1='\\[\\e[01;32m\\]sam@laptop\\[\\e[00m\\]:\\[\\e[01;34m\\]\\w\\[\\e[00m\\]$ '\nalias ls='ls --color=auto'\nexport GIT_PAGER=cat\n",
  "README.md": "# Shop\n" };

export async function play({ shop, run, cdp, press, key, type, sleep }) {
  const git = (...a) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", ...a], { cwd: shop });
  for (const what of ["Free shipping from $50", "Prices in cents", "Add receipts"]) git("commit", "-q", "--allow-empty", "-m", what);
  git("branch", "spring-sale");
  execFileSync("mkdir", ["-p", "docs", "tests"], { cwd: shop });
  const has = (what) => until(what, () => run(`document.querySelector("#term")?.innerText.replace(/\\u00a0/g, " ").includes(${JSON.stringify(what)})`));
  await press("#left button", "Files");
  await press("#left .t-rows .row", "checkout.py");
  await sleep(600);
  for (const t of ["keyDown", "keyUp"]) await cdp("Input.dispatchKeyEvent", { type: t, key: "Dead", code: "Backquote", modifiers: 2, windowsVirtualKeyCode: 192 });
  await has("sam@laptop:~/shop$");
  await sleep(500);
  await type("ls", 70);
  await sleep(150);
  await key("Enter");
  await has("README.md");
  await sleep(500);
  await type("git log --oneline -3", 40);
  await sleep(200);
  await key("Enter");
  await has("Prices in cents");
  await sleep(900);
  await type("git sw", 90);
  await has("Switch branches");
  await sleep(700);
  await key("Tab");
  await has("spring-sale");
  await sleep(800);
  await key("Tab");
  await sleep(300);
  await key("Enter");
  await has("Switched to branch");
  await sleep(1200);
}
