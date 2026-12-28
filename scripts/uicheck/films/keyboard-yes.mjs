// A change is asked for, its card is accepted with Ctrl+Enter, and Changes shows it.
import { until } from "../page_browser.mjs";
import { ASK } from "../shop.mjs";

export async function play({ run, rest, press, said, key, type, sleep }) {
  await run('document.getElementById("input").focus()');
  await type(ASK, 28);
  await sleep(450);
  await key("Enter");
  await until("the card", () => run('[...document.querySelectorAll(".card button")].some((b) => /Accept/.test(b.innerText + b.ariaLabel))'));
  await sleep(1500);
  await key("Enter", 2);
  await said("it is >=");
  await rest();
  await sleep(600);
  await press("#left button", "Changes");
  await sleep(500);
  await press("#left .t-rows .row", "checkout.py");
  await until("the change", () => run('document.querySelector("#fileView").innerText.includes(">= FREE")'));
  await run("document.activeElement?.blur()");
  await sleep(2200);
}
