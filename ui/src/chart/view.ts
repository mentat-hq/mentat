// What an answer's numbers say and draw, for the chart tab and the Chart Builder. Places come from paint.ts, control.ts and plain.ts.
import { inOrder, paint, tones } from "./paint";
import type { Boxes, Dots, Line, Painted } from "./paint";
import { controls, outside, thinned, unjudged } from "./control";
import type { Control, Plane } from "./control";
import { bars, histogram, scatter } from "./plain";
import type { Bars, Histogram, Scatter } from "./plain";
import type { Sheet } from "./glide";
import { NOTE, note } from "./note";
import type { Inside } from "./note";

export interface Its { title?: string; about?: string; inside?: Inside; compare?: Boxes; line?: Line; control?: Control; histogram?: Histogram; bars?: Bars; scatter?: Scatter; whole?: readonly string[]; pick?: string; dots?: boolean; changed?: boolean; builder?: boolean; why?: string }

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
/** What the colors mean, and what isn't drawn. */
export function legend(its: Its): { names: [string, string][]; more: string[] } {
  if (its.control) return { names: [], more: picked(its) < 0 ? about(its.control) : [] };
  const plain = its.histogram ?? its.bars ?? its.scatter;
  if (plain) {
    const out = "beyond" in plain ? plain.beyond : 0, g = its.scatter, names = g?.group ? g.names : [], tone = tones(names.slice(0, 4), new Set(), its.whole), color = names.slice(0, 4).map((n): [string, string] => [n, tone.get(n) ?? "g0"]), grey = [...names.slice(4), ...(g?.left_out ? [some(g.left_out, "more group")] : [])];
    return { names: [...color, ...(grey.length ? [[grey.join(", "), "g0"] satisfies [string, string]] : [])],
      more: [...(plain.left_out && !g ? [its.bars ? `${some(plain.left_out, "bar")} in the middle not drawn` : `${some(plain.left_out, "more group")} not drawn`] : []), ...(out ? [`${some(out, "reading")} beyond the axis`] : []), ...thin(g?.dots)] };
  }
  const { compare, line } = its, all = compare?.boxes ?? line?.lines ?? [], color = tones(all.map((x) => x.name), new Set((compare?.boxes ?? []).filter((b) => b.apart).map((b) => b.name)), its.whole);
  const names = all.length > 1 ? [...color].filter(([, t]) => t !== "g0").sort(([a], [b]) => inOrder(a, b)) : [], rest = all.length - names.length, without = compare && line ? line.left_out : 0;
  const beyond = [...(compare?.beyond ? [some(compare.beyond, "reading")] : []), ...(line?.beyond ? [some(line.beyond, "point")] : [])], out = compare?.left_out ?? line?.left_out ?? 0;
  if (all.length > 1 && rest) names.push([(!names.length ? some(rest, "group") : rest > 1 ? "the others" : [...color].find(([, t]) => t === "g0")?.[0] ?? "") + (without ? `, ${without} without a line` : ""), "g0"]);
  return { names, more: [...(out ? [`${some(out, "more group")} not drawn`] : []), ...(beyond.length ? [`${beyond.join(", ")} beyond the axis`] : []), ...(its.dots ? [...thin(line?.dots), ...(line?.dots?.aside ? [`${some(line.dots.aside, "reading")} before or after the lines`] : [])] : [])] };
}
/** Nothing to draw yet: an empty picture, so that what stood there fades. */
const nothing = (on: Sheet): Painted => { const r = { x: on.x, y: on.y, w: on.w, h: on.h }; return { rects: { x: r, y: r, plot: r }, at: () => null }; };
export function draw(all: Sheet, now: Its): Painted {
  const on: Sheet = { ...all, y: NOTE, h: Math.max(0, all.h - NOTE) }, its = now.histogram ? histogram(on, now.histogram) : now.bars ? bars(on, now.bars) : now.scatter ? scatter(on, now.scatter, now.whole) : now.control ? controls(on, now.control, picked(now)) : now.compare ?? now.line ? paint(on, now.compare, now.line, now.dots, now.whole) : nothing(on);
  if (!now.inside) return its;
  const out = now.control && outOf(now.control, picked(now)), over = note(all, out === undefined ? now.inside : { ...now.inside, key: out, ...(out.startsWith("too") ? { test: "" } : {}) }, now.compare ? [] : legend(now).names.filter(([, tone]) => tone !== "g0"), its);
  return { ...its, at: (x, y) => { its.at(-1, -1); return over(x, y) ?? its.at(x, y); } };
}
