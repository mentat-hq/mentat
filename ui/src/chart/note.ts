// The line over a plot that a photo of the chart alone still has: the p value over the boxes it compares, the test, how many readings, which filter.
// It always takes the same room, so that nothing jumps when there is less to say. chartpage.py (_inside) chooses the words, this only finds their places.
import { add, cut } from "./paint";
import type { Painted, Rect, Tip } from "./paint";
import type { Sheet } from "./glide";

/** key: a p, an r, a median. sure: it is significant, and why says so in a sentence. pair: the groups that the p compares. r: what stands behind a group's name.
 *  parts: of one chart among many, which one it is and how its p counts the others. star: a p in the chart has one. */
export interface Inside { file: string; key: string; sure: boolean; why: string; test: string; of: string; filters: readonly string[]; parts?: readonly string[]; star?: boolean; pair: readonly string[]; r: Readonly<Record<string, string>> }
export const NOTE = 26;
const BASE = 14, GAP = 14, DOT = " \u00b7 ";

/** Draws the line on top of `on`, whose chart stands `below`. `names`: groups that nothing in the chart names, with their color. Returns what the pointer finds on it. */
export function note(on: Sheet, its: Inside, names: readonly (readonly [name: string, tone: string])[], below: Painted): (x: number, y: number) => Tip | null {
  const y = on.y + BASE, { x: from } = below.rects.plot, edge = on.x + on.w;
  let left = from, right = edge, zone: Rect | null = null;
  for (const [name, tone] of names) {
    const says = [cut(name, 110), its.r[name]].filter(Boolean).join(" "), wide = on.wide(says, "head");
    if (left + wide > from + (edge - from) * 0.85) break;  // the rest is in the legend
    if (its.why) zone = { x: from - GAP, y: on.y, w: left + wide + 2 * GAP - from, h: NOTE };
    on.put(`note:${name}`, "text", { x: left, y, class: `head of ${tone}` }, says);
    left += wide + 12;
  }
  const parts = its.parts ?? [], star = its.sure || its.star ? ["* below 0.05"] : [], words = [its.test, ...parts, its.of, ...its.filters].filter(Boolean), wide = (all: readonly string[]): number => on.wide(all.join(DOT), "tick");
  if (its.key) {
    const long = on.wide(its.key, its.sure ? "sure" : "tick on"), xs = its.pair.flatMap((name) => below.places?.get(name) ?? []).sort((a, b) => a - b), [a] = xs, b = xs.at(-1);
    let middle = edge - long / 2;
    if (a !== undefined && b !== undefined && a < b) {
      const over = (a + b) / 2;
      middle = Math.min(edge - long / 2, left + wide([its.file, ...words, ...star]) + GAP <= over - long / 2 ? over : Math.max(over, b));
      on.put("span", "line", { x1: a, x2: b, y1: on.y + 21, y2: on.y + 21, class: "span" });
      for (const name of its.pair) { const x = below.places?.get(name); if (x !== undefined) on.put(`span:${name}`, "line", { x1: x, x2: x, y1: on.y + 21, y2: on.y + 26, class: "span" }); }
    }
    on.put("key", "text", { x: middle, y, class: its.sure ? "sure" : "tick on", "text-anchor": "middle" }, its.key);
    right = middle - long / 2 - GAP;
    zone = { x: right, y: on.y, w: long + 2 * GAP, h: NOTE };
  }
  const room = right - left, sifted = its.filters.length > 1 ? [`${its.filters.length} filters`] : its.filters, few = (of: string, test = ""): string[] => [test, ...parts, of, ...sifted].filter(Boolean);
  // what goes first when there is little room: what the star means, the file, the filters' words, the test, the count
  const line = [[its.file, ...words, ...star], ...(parts.length ? [[...words, ...star]] : []), [its.file, ...words], words, few(its.of, its.test), few(its.of), few(""), parts.length ? [...parts.slice(0, 1), ...sifted] : []].find((all) => wide(all) <= room)?.join(DOT);
  if (line) on.put("note", "text", { x: left, y, class: "tick" }, line);
  return (px, py) => {
    if (!zone || !its.why || px < zone.x || px > zone.x + zone.w || py < zone.y || py >= zone.y + zone.h) return null;
    add(on.over, "path", { d: `M${zone.x + GAP} ${y + 3}h${zone.w - 2 * GAP}`, class: "cross" });
    return { x: zone.x + GAP, y: on.y + NOTE + 4, head: its.why, rows: [] };
  };
}
