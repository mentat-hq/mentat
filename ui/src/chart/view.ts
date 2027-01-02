// What an answer's numbers say and draw, for the chart tab and the Chart Builder. Places come from paint.ts, control.ts and plain.ts.
import { inOrder, paint, tones } from "./paint";
import type { Boxes, Dots, Line, Painted } from "./paint";
import { controls, outside, thinned, unjudged } from "./control";
import type { Control, Plane } from "./control";
import { heat } from "./heat";
import type { Heat, Key } from "./heat";
import { bars, histogram, scatter } from "./plain";
import type { Bars, Histogram, Scatter } from "./plain";
import type { Sheet } from "./glide";
import { NOTE, note } from "./note";
import type { Inside } from "./note";
import { many, one } from "./split";
import type { Look, Split, Tile } from "./split";
import type { Long } from "../shared/charts";

/** split: a chart for each value of a column. at: which of them are looked at. tone: the colors that all of them share. */
export interface Its { split?: Split; at?: Look; tone?: ReadonlyMap<string, string>; title?: string; about?: string; inside?: Inside; compare?: Boxes; line?: Line; control?: Control; histogram?: Histogram; bars?: Bars; scatter?: Scatter; heat?: Heat; whole?: readonly string[]; pick?: string; dots?: boolean; changed?: boolean; builder?: boolean; long?: Long; why?: string }

const some = (n: number, one: string): string => `${n.toLocaleString("en")} ${one}${n === 1 ? "" : "s"}`;
/** Of subgroups one group is shown at a time: its place among them. */
export const picked = (its: Its): number => (its.control && paired(its.control) ? Math.max(0, its.control.panels.findIndex((q) => q.name === its.pick)) : -1);
const paired = (c: Control): boolean => c.panels.some((q) => q.planes[0]?.what);
export const turned = (its: Its): Control | undefined => (its.control?.group && paired(its.control) ? its.control : undefined);
export const left = (c: Control): string => `${c.left_out.toLocaleString("en")} not drawn${c.left_outside ? `, ${c.left_outside.toLocaleString("en")} beyond limits` : ""}`;
const beyond = (planes: readonly Plane[]): string[] => { const n = planes.reduce((sum, q) => sum + q.beyond, 0); return n ? [`${some(n, "point")} beyond the axis`] : []; };
/** Under the title for rows of groups. */
function about(c: Control): string[] {
  return [...(c.left_out ? [`${some(c.left_out, "more group")} not drawn${c.left_outside ? `, ${c.left_outside.toLocaleString("en")} with points outside` : ""}`] : []), ...beyond(c.panels.flatMap((q) => q.planes))];
}
/** What to know about the one group that is shown, before the line that may be cut. */
export function first(its: Its): string {
  const c = its.control, pick = picked(its), all = !c || pick < 0 && c.group ? [] : c.panels[Math.max(0, pick)]?.planes ?? [], few = all.filter((q) => !q.judged);
  return [...(few.length && few.length === all.length ? ["too few to judge"] : few.map(unjudged)), ...(pick < 0 ? [] : beyond(all)), ...all.map(thinned)].filter(Boolean).map((x) => x.charAt(0).toUpperCase() + x.slice(1) + ". ").join("");
}
/** Of very many readings only some are drawn. */
const thin = (d: Dots | undefined): string[] => (d && d.points.length < d.of ? [`${d.points.length.toLocaleString("en")} of ${d.of.toLocaleString("en")} readings drawn`] : []);
/** How many points of the shown charts lie outside. Those with too few to judge say so over their own chart. */
const outOf = (c: Control, pick: number): string => {
  const planes = (pick < 0 ? c.panels : c.panels.slice(pick, pick + 1)).flatMap((q) => q.planes).filter((q) => q.judged), sum = (some: readonly Plane[], of: (q: Plane) => number): string => some.reduce((n, q) => n + of(q), 0).toLocaleString("en");
  const each = [...new Set(planes.map((q) => q.what))].map((what) => { const some = planes.filter((q) => q.what === what); return `${sum(some, (q) => q.out)} of ${sum(some, (q) => q.of)}${what && ` ${what}`}`; });  // a mean and a range are no two points
  return each.length ? `${each.join(", ")} outside` : "too few points to judge";
};
const colors = (compare: Boxes | undefined, line: Line | undefined, whole: readonly string[] | undefined): Map<string, string> => tones((compare?.boxes ?? line?.lines ?? []).map((x) => x.name), new Set((compare?.boxes ?? []).filter((b) => b.apart).map((b) => b.name)), whole);
/** What the colors mean, and what isn't drawn. */
export function legend(its: Its): { names: [string, string][]; more: string[]; key?: Key } {
  if (its.split) return legend(together(its));
  if (its.heat) return { names: [], more: its.heat.key.plain ? [`Plain: ${its.heat.key.plain}`] : [], key: its.heat.key };
  if (its.control) return { names: [], more: picked(its) < 0 ? about(its.control) : [] };
  const plain = its.histogram ?? its.bars ?? its.scatter;
  if (plain) {
    const out = "beyond" in plain ? plain.beyond : 0, g = its.scatter, names = g?.group ? g.names : [], color = [...tones(names.slice(0, 4), new Set(), its.whole)], grey = [...names.slice(4), ...(g?.left_out ? [some(g.left_out, "more group")] : [])];
    return { names: [...color, ...(grey.length ? [[grey.join(", "), "g0"] satisfies [string, string]] : [])],
      more: [...(plain.left_out && !g ? [its.bars ? `${some(plain.left_out, "bar")} in the middle not drawn` : `${some(plain.left_out, "more group")} not drawn`] : []), ...(out ? [`${some(out, "reading")} beyond the axis`] : []), ...thin(g?.dots)] };
  }
  const { compare, line } = its, all = compare?.boxes ?? line?.lines ?? [], color = colors(compare, line, its.whole);
  const names = all.length > 1 ? [...color].filter(([, t]) => t !== "g0").sort(([a], [b]) => inOrder(a, b)) : [], rest = all.length - names.length, without = compare && line ? line.left_out : 0;
  const beyond = [...(compare?.beyond ? [some(compare.beyond, "reading")] : []), ...(line?.beyond ? [some(line.beyond, "point")] : [])], out = compare?.left_out ?? line?.left_out ?? 0;
  if (all.length > 1 && rest) names.push([(!names.length ? some(rest, "group") : rest > 1 ? "the others" : [...color].find(([, t]) => t === "g0")?.[0] ?? "") + (without ? `, ${without} without a line` : ""), "g0"]);
  return { names, more: [...(out ? [`${some(out, "more group")} not drawn`] : []), ...(beyond.length ? [`${beyond.join(", ")} beyond the axis`] : []), ...(its.dots ? [...thin(line?.dots), ...(line?.dots?.aside ? [`${some(line.dots.aside, "reading")} before or after the lines`] : [])] : [])] };
}
/** Nothing to draw yet: an empty picture, so that what stood there fades. */
const chart = (on: Sheet, now: Its): Painted => (now.histogram ? histogram(on, now.histogram) : now.bars ? bars(on, now.bars) : now.scatter ? scatter(on, now.scatter, now.whole) : now.heat ? heat(on, now.heat) : now.control ? controls(on, now.control, picked(now)) : now.compare ?? now.line ? paint(on, now.compare, now.line, now.dots, now.whole, now.tone) : nothing(on));
const nothing = (on: Sheet): Painted => { const r = { x: on.x, y: on.y, w: on.w, h: on.h }; return { rects: { x: r, y: r, plot: r }, at: () => null }; };
/** The chart that is large, if one of many is. */
export const large = (its: Its): Tile | undefined => its.split?.tiles.find((t) => t.name === its.at?.big);
/** All groups of the charts side by side as if they were one chart's, for their colors. */
export function together(its: Its): Its {
  const tiles = its.split?.tiles ?? [], [first] = tiles, unique = <T extends { name: string }>(all: readonly T[]): T[] => [...new Map(all.map((x) => [x.name, x])).values()], sum = (of: (t: Tile) => number | undefined): number => tiles.reduce((n, t) => n + (of(t) ?? 0), 0);
  if (!first) return its;
  const boxes = tiles.flatMap((t) => t.compare?.boxes ?? []), apart = new Set(boxes.filter((b) => b.apart).map((b) => b.name));
  return { whole: its.whole, dots: its.dots, ...(first.heat && !its.split?.own && { heat: first.heat }), ...(first.control && { control: { ...first.control, panels: tiles.flatMap((t) => t.control?.panels ?? []) } }), ...(first.compare && { compare: { ...first.compare, boxes: unique(boxes).map((b) => ({ ...b, apart: apart.has(b.name) })), beyond: sum((t) => t.compare?.beyond) } }),
    ...(first.line && { line: { ...first.line, lines: unique(tiles.flatMap((t) => t.line?.lines ?? [])), beyond: sum((t) => t.line?.beyond), ...(first.line.dots && { dots: { points: tiles.flatMap((t) => t.line?.dots?.points ?? []), of: sum((t) => t.line?.dots?.of), aside: sum((t) => t.line?.dots?.aside) } }) } }),
    ...(first.scatter && { scatter: { ...first.scatter, beyond: sum((t) => t.scatter?.beyond), dots: { points: tiles.flatMap((t) => t.scatter?.dots.points ?? []), of: sum((t) => t.scatter?.dots.of), aside: 0 } } }) };
}
export function draw(all: Sheet, now: Its): Painted {
  if (now.split) {
    const shared = together(now), tone = colors(shared.compare, shared.line, shared.whole), big = large(now), its = (t: Tile): Its => ({ ...t, whole: now.whole, dots: now.dots, tone });
    if (big) return one(all, now.split, big, (on) => draw(on, its(big)));
    const on: Sheet = { ...all, y: NOTE, h: Math.max(0, all.h - NOTE) }, grid = many(on, now.split, now.at?.page ?? 0, (part, t) => chart(part, its(t)));
    const page = grid.page && grid.page.of > 1 ? [`page ${grid.page.at + 1} of ${grid.page.of}`] : [];
    if (!now.inside) return grid;
    const over = note(all, { ...now.inside, parts: [...(now.inside.parts ?? []), ...page] }, now.split.tiles[0]?.compare ? [] : legend(shared).names.filter(([, t]) => t !== "g0"), grid);
    return { ...grid, at: (x, y) => { grid.at(-1, -1); return over(x, y) ?? grid.at(x, y); } };
  }
  const on: Sheet = { ...all, y: all.y + NOTE, h: Math.max(0, all.h - NOTE) }, its = chart(on, now);
  if (!now.inside) return its;
  const out = now.control && outOf(now.control, picked(now)), over = note(all, out === undefined ? now.inside : { ...now.inside, key: out, ...(out.startsWith("too") ? { test: "" } : {}) }, now.compare ? [] : legend(now).names.filter(([, tone]) => tone !== "g0"), its);
  return { ...its, at: (x, y) => { its.at(-1, -1); return over(x, y) ?? its.at(x, y); } };
}
