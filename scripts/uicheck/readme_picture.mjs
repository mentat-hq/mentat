// The README's picture of mentat's page (docs/pictures/mentat-dark.png and -light.png): a small shop, one change beside its chat.
//   node scripts/uicheck/readme_picture.mjs
import fs from "node:fs";
import path from "node:path";
import { end, until } from "./page_browser.mjs";
import { ASK, openShop, ROOT } from "./shop.mjs";

const to = path.join(ROOT, "docs", "pictures");

async function main() {
  const { cdp, run, look, rest, press, said } = await openShop({ model: "qwen3.8:27b-q3" });
  await run(`__mentat.send(${JSON.stringify(ASK)})`);
  await press(".card button", "Accept");
  await said("it is >=");
  await rest();
  await press("#left button", "Changes");
  await press("#left .t-rows .row", "checkout.py");
  await until("the change", () => run('document.querySelector("#fileView").innerText.includes(">= FREE")'));
  await run("document.activeElement?.blur()");
  fs.mkdirSync(to, { recursive: true });
  for (const theme of ["dark", "light"]) {
    await look(theme, "reduce");
    await rest();
    fs.writeFileSync(path.join(to, `mentat-${theme}.png`), Buffer.from((await cdp("Page.captureScreenshot")).result.data, "base64"));
  }
}

let failed = 0;
try { await main(); } catch (e) { failed = 1; console.error("FAIL " + e.message); } finally { await end(); }
process.exit(failed);
