// A chart on a page of its own: `mentat chart` writes it (mentat/erg/picture.py) with this code and the numbers in it.
import { byId } from "../shared/dom";
import { trendBox } from "./chart";
import { picture } from "./host";

const p = picture(byId("picture").textContent ?? ""), button = byId("points");
byId("title").textContent = p.title;
byId("about").textContent = p.about;
const chart = trendBox(byId("chart"), p);
let on = p.points;
const show = (): void => { button.setAttribute("aria-pressed", String(on)); chart.points(on); };
button.hidden = !p.dots.length;
button.addEventListener("click", () => { on = !on; show(); });
matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => chart.draw());
show();
