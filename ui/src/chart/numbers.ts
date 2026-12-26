/** The numbers under the picture: what the test says, its table, the mean of each group, and the differences. */
import { said as written } from "./axis";
import { writer, type Picture } from "./chart";

const MOST = 8;  // differences listed while no group is chosen

function make(tag: string, name = "", text = "", ...inside: Node[]): HTMLElement {
  const e = document.createElement(tag);
  if (name) e.className = name;
  if (text) e.textContent = text;
  e.append(...inside);
  return e;
}

/** The first row names the columns. */
function table(rows: (string | HTMLElement)[][]): HTMLElement {
  const lines = rows.map((row, i) => make("tr", "", "", ...row.map((cell) => {
    const e = make(i ? "td" : "th", "", typeof cell === "string" ? cell : "");
    if (typeof cell !== "string") e.append(cell);
    return e;
  })));
  return make("table", "", "", make("thead", "", "", ...lines.slice(0, 1)), make("tbody", "", "", ...lines.slice(1)));
}

const chance = (p: string, clear: boolean) => make("span", clear ? "clear" : "", clear ? `${p}*` : p);

/** Fills the host. `choose` is told of a click on a group's name, -1 for none; the result shows a chosen group's differences. */
export function numbers(host: HTMLElement, p: Picture, choose: (group: number) => void): (group: number) => void {
  const value = writer(p), fine = (v: number | null) => (v === null ? "" : value(v)), name = (i: number) => p.groups[i]?.name ?? "";
  const few = p.groups.filter((g) => g.box).length < 2;  // else no difference is listed that rests on under 5 readings
  const exact = 10 ** (Math.floor(Math.log10(Math.min(...p.groups.flatMap((g) => g.error || [])))) - 1);  // two digits of the smallest standard error
  let chosen = -1;
  const names = p.groups.map((g, i) => {
    const e = make("button", "name", g.name);
    e.addEventListener("click", () => choose(i === chosen ? -1 : i));
    return e;
  });
  const means = make("section", "", "", make("h2", "", "Means"), table([[p.groupName, "Readings", "Mean", "Std error", "Lower 95%", "Upper 95%"],
    ...p.groups.flatMap((g, i) => g.mean === null ? [] : [[names[i] ?? "", g.n.toLocaleString("en"), value(g.mean), g.error ? written(g.error, exact) : fine(g.error), fine(g.reach === null ? null : g.mean - g.reach), fine(g.reach === null ? null : g.mean + g.reach)]])]),
    make("p", "note", "The 95% range comes from each group's own spread, with 5 readings or more."));
  const test = p.test, pairs = make("section", "pairs");
  if (test) host.replaceChildren(
    make("section", "", "", make("h2", "", test.name), table([test.cells.map(([label]) => label), test.cells.map(([label, said]) => (label === "p" ? chance(said, test.clear) : said))]),
      ...test.said.map((line) => make("p", "", line)), make("p", "note", `Method: ${test.name}, 95% level.`)), pairs, means);
  else host.replaceChildren(means);

  const show = (group: number): void => {
    chosen = group;
    names.forEach((e, i) => e.setAttribute("aria-pressed", String(i === group)));
    if (!test || !p.pairs.length) return;
    const sure = (i: number) => p.groups[i]?.box, clear = p.pairs.filter((q) => q[4] && (few || (sure(q[0]) && sure(q[1])))), mine = group < 0 ? clear.slice(0, MOST) : p.pairs.filter((q) => q[0] === group || q[1] === group);
    const title = group >= 0 ? `${p.groupName} ${name(group)} against the others` : clear.length > MOST ? `The ${MOST} largest of ${clear.length.toLocaleString("en")} clear differences` : "Clear differences";
    // from the chosen group's side: the others that lie above it come first
    const rows = group < 0 ? mine.map((q) => [`${name(q[0])} above ${name(q[1])}`, value(q[2]), chance(q[3], q[4])])
      : mine.map((q): [number, number, string, boolean] => [q[0] === group ? q[1] : q[0], q[0] === group ? q[2] : -q[2], q[3], q[4]]).sort((a, b) => a[1] - b[1])
        .map(([other, gap, chances, sure]) => [name(other), `${gap > 0 ? "+" : ""}${value(gap)}`, chance(chances, sure)]);
    pairs.replaceChildren(make("h2", "", title), ...(rows.length ? [table([[p.groupName, "Difference", "p"], ...rows])] : [make("p", "", "No two groups are clearly different.")]),
      make("p", "note", `${test.pairs}${test.pairs && " "}* below 0.05. ${group < 0 ? "Click a group to see it against all others." : ""}`));
  };
  show(-1);
  return show;
}
