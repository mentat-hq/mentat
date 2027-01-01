// A question about a data file to this machine's real model: its answer, and the chart behind it. Needs the model, so it is filmed by hand:
//   node scripts/uicheck/film.mjs ask-data DIR
import { until } from "../page_browser.mjs";
import { pointer } from "../film_pointer.mjs";
import { tablets } from "../shop.mjs";

export const real = "http://127.0.0.1:11435", model = "qwen3.8:27b-q3", name = "tablets", longest = 45, files = { "tablets.csv": tablets() }, chats = [];

export async function play(page) {
  const { run, key, type, sleep, fast } = page, { click, hide } = await pointer(page);
  await run('document.getElementById("input").focus()');
  await type("Why is the hardness in tablets.csv going bad?", 45);
  await sleep(600);
  await key("Enter");
  await sleep(1500);
  await fast(10);
  await until("the answer", () => run('!__mentat.state().busy && __mentat.state().messages.some((m) => m.role === "assistant") && __mentat.quiet(1500)'), 300000).catch(async (e) => { console.log("STUCK AT:\n" + await run('document.body.innerText')); throw e; });
  await fast(1);
  console.log(await run('[...document.querySelectorAll(".msg.assistant")].map((e) => e.innerText).join("\\n----\\n")'));
  await sleep(4500);
  await click(".ch-chip", "", 900);
  await until("the chart", () => run('!!document.querySelector(".ch svg :is(path.line, rect.bar, circle.dot, path.run)")'));
  await hide();
  await sleep(5000);
}
