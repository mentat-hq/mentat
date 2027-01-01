// The Chart Builder: a data file opens, and three of its columns are dragged onto the chart.
import { pointer } from "../film_pointer.mjs";
import { tablets } from "../shop.mjs";

export const name = "tablets", longest = 30, files = { "tablets.csv": tablets() }, chats = ["Which batches failed in August?", "Is press P3 drifting?"];

export const before = ({ press }) => press("#left button", "Files");
export async function play(page) {
  const { run, press, sleep } = page;
  const { click, drag, go, hide } = await pointer(page), calm = async (ms) => { await sleep(900); await sleep(ms); };
  await click("#left .t-rows .row", "tablets.csv");
  await sleep(1100);
  await click('#fileView .fv-path [aria-label="Chart this file"]');
  await sleep(1200);
  await drag('.cb-col[data-col="hardness_n"]', ".cb-zone.y");
  await calm(300);
  await drag('.cb-col[data-col="test_date"]', ".cb-zone.x");
  await calm(300);
  await drag('.cb-col[data-col="dryer"]', ".cb-stage");
  await calm(900);
  await go(".cb-stage", "", 500, [0.9, 0.95]);
  await hide();
  await sleep(2500);
}
