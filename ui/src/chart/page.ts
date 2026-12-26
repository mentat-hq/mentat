// A chart on a page of its own: `mentat chart` writes it (mentat/erg/picture.py) with this code and the numbers in it.
import { byId } from "../shared/dom";
import { trendBox } from "./chart";
import { picture } from "./host";
import { numbers } from "./numbers";

const p = picture(byId("picture").textContent ?? ""), button = byId("points");
byId("title").textContent = p.title;
byId("about").textContent = p.about;
const show = numbers(byId("numbers"), p, (group) => chart.choose(group));
const chart = trendBox(byId("chart"), p, show);
let on = p.points;
const points = (): void => { button.setAttribute("aria-pressed", String(on)); chart.points(on); };
button.hidden = !p.dots.length;
button.addEventListener("click", () => { on = !on; points(); });
matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => chart.draw());
points();
