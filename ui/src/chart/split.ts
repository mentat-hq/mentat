// One small chart for each value of a column, all on the same axes, in pages. Each is painted by its own painter (view.ts) on a part of the picture; here are only
// the parts, the headings, and what the charts share: the numbers of an axis stand once. A mark keeps its name when its chart is made large, so it grows.
import { add, beside, cut, FOOT, LEFT, TOP } from "./paint";
import { NOTE } from "./note";
import { named } from "./heat";
import type { Cell, Painted, Rect, Tip } from "./paint";
import type { Scale, Sheet } from "./glide";
import type { Its } from "./view";

/** n: how many readings, few: the same in less room. say: its p. because: what stands behind that. */
export interface Tile extends Its { name: string; n: string; few: string; say: string; sure: boolean; because: string }
/** of: the column. by: the step of a date, out of `units`. sort.on: the smallest p stands first. sort.own: the column has an order, so there is no choice. own: each is about something else, with an axis of its own. */
export interface Split { of: string; by: string; units: readonly string[]; sort: { own: boolean; can: boolean; on: boolean; says: string }; own?: boolean; tiles: readonly Tile[] }
/** What is looked at: a page, and the one chart that is large. */
export interface Look { page: number; big: string | null }

const HEAD = 22, GAP = 18, WORDS = 26, OWN = 58, ROOM = 150, NAMED = 44;
/** As many as can be read, each at least `each` high. The grid is the same on every page. */
function grid(n: number, w: number, h: number, each: number): { cols: number; rows: number } {
  const cols = Math.min(n <= 4 && n !== 3 ? Math.min(n, 2) : 3, w < 480 ? 1 : w < 640 ? 2 : 3);
  return { cols, rows: Math.min(Math.ceil(n / cols), 3, Math.max(1, Math.floor((h - TOP - FOOT) / each))) };
}
/** A mark is called by its value and by where that stands: it grows into the large one and back, and in a new order the charts fade over and none crosses the page. */
const called = (t: Tile, i: number, room: number): string => `${i % room}:${t.name}`;
const layout = ({ tiles }: Split, w: number, h: number): { cols: number; rows: number } => grid(tiles.length, w, h, Math.max(ROOM, HEAD + 56 * (tiles[0]?.histogram?.groups.length ?? 0)));
/** A part of `all` for the chart `name`. quiet: names of marks that its neighbors already have. named: takes the name of an axis, which stands once for all. */
function part(all: Sheet, name: string, at: Rect, quiet: RegExp | null, named?: (axis: "x" | "y", text: string) => void): Sheet {
  const scales = new Map<string, Scale>(), pre = name + "/", set = scales.set.bind(scales);
  scales.set = (key, scale) => { all.scales.set(pre + key, scale); return set(key, scale); };
  return { ...all, ...at, scales, put: (mark, tag, of, text = "", more = {}) => {
    if (named && mark.startsWith("name:")) { named(mark === "name:x" ? "x" : "y", text); return; }
    if (quiet?.test(mark)) return;
    const par = text ? [] : [...(more.par === undefined ? [] : typeof more.par === "string" ? [pre + more.par] : more.par.map((p) => pre + p)), mark];  // it comes out of the one chart that stood there
    all.put(pre + mark, tag, of, text, { ...more, par, ...(more.on && { on: { ...more.on, scale: pre + more.on.scale } }) });
  } };
}
/** One of them, as large as the picture. */
export function one(all: Sheet, s: Split, t: Tile, paint: (on: Sheet) => Painted): Painted {
  const { cols, rows } = layout(s, all.w, all.h - NOTE);
  return paint(part(all, called(t, s.tiles.indexOf(t), cols * rows), all, null));
}

export function many(on: Sheet, s: Split, page: number, paint: (on: Sheet, t: Tile) => Painted): Painted {
  const { tiles } = s, [first] = tiles, { cols, rows } = layout(s, on.w, on.h), room = cols * rows, of = Math.max(1, Math.ceil(tiles.length / room)), now = Math.max(0, Math.min(page, of - 1)), shown = tiles.slice(now * room, (now + 1) * room);
  const marksOf = (t: Tile | undefined): readonly number[] | undefined => t?.compare?.marks ?? t?.line?.marks ?? t?.scatter?.marks, marks = marksOf(first), plain = Boolean(first?.histogram ?? first?.bars ?? first?.scatter ?? first?.heat), apart = Boolean(s.own && (first?.histogram || tiles.some((t) => String(t.scatter?.across) !== String(first?.scatter?.across)))), own = Boolean(first?.control || s.own) || tiles.some((t) => String(marksOf(t)) !== String(marks));  // a control chart has limits of its own, so each says them
  const leftOf = (t: Tile): number => { const its = marksOf(t); return t.heat ? named(t.heat) : its ? beside(its) : LEFT; }, left = Math.max(...shown.map(leftOf), LEFT), foot = plain ? NAMED : FOOT, deep = apart && rows > 1 ? 24 : 0, gap = own ? OWN : plain ? WORDS : GAP, rest = plain || own || first?.line && !first.compare ? 4 : 0, wide = Math.max(1, (on.w - left - rest - gap * (cols - 1)) / cols), high = (on.h - TOP - foot) / rows;
  const isIts = (axis: "x" | "y"): boolean => (apart ? axis === "x" || Boolean(first?.scatter) : axis === "y");  // the heading says it
  const names = { x: "", y: "" }, fits = (t: Tile, says: string): boolean => on.wide(cut(t.name, wide * 0.5), "head") + 12 + on.wide(says, "tick") + (t.say ? 14 + on.wide(t.say, t.sure ? "sure" : "tick on") : 0) <= wide, long = shown.every((t) => fits(t, t.n));
  const all = shown.map((t, i) => {
    const col = i % cols, pre = called(t, i, room), r: Rect = { x: on.x + left + col * (wide + gap), y: on.y + TOP + Math.floor(i / cols) * high + HEAD, w: wide, h: Math.max(1, high - HEAD - (rows > 1 ? 10 + deep : 0)) }, name = cut(t.name, wide * 0.5), y = r.y - 7;
    const quiet = [...(own || !col ? [] : ["tick"]), ...(i + cols < shown.length && !apart ? ["along", "under", "place"] : [])];
    const its = paint(part(on, pre, { x: r.x - leftOf(t), y: r.y - TOP, w: r.w + leftOf(t) + rest, h: r.h + TOP + foot }, quiet.length ? new RegExp(`^(${quiet.join("|")}):`) : null, (axis, text) => { if (!s.own || !isIts(axis)) names[axis] = text; }), t);
    on.put(`${pre}/head`, "text", { x: r.x, y, class: "head" }, name);
    const says = long ? t.n : t.few && fits(t, t.few) ? t.few : t.few || !fits(t, t.n) ? "" : t.n, far = t.say ? on.wide(t.say, t.sure ? "sure" : "tick on") : 0;
    if (says) on.put(`${pre}/many`, "text", { x: r.x + on.wide(name, "head") + 12, y, class: "tick" }, says);
    if (t.say) on.put(`${pre}/key`, "text", { x: r.x + r.w - far / 2, y, class: t.sure ? "sure" : t.because ? "tick on" : "tick", "text-anchor": "middle" }, t.say);
    return { t, r, its, far, cell: { name: t.name, x: r.x - 6, y: r.y - HEAD, w: r.w + 12, h: r.h + HEAD + 4 } satisfies Cell };
  });
  const top = on.y + TOP + HEAD, plot: Rect = { x: on.x + left, y: top, w: Math.max(1, on.w - left), h: Math.max(1, on.h - TOP - HEAD - foot) };
  if (names.y) on.put("name:y", "text", { x: 0, y: 0, class: "name", "text-anchor": "middle", transform: `translate(${on.x + 11} ${plot.y + plot.h / 2}) rotate(-90)` }, names.y);
  if (names.x) on.put("name:x", "text", { x: plot.x + plot.w / 2, y: on.y + on.h - 8, class: "name", "text-anchor": "middle" }, cut(names.x, plot.w));
  const at = (x: number, y: number): Tip | null => {
    on.over.replaceChildren();
    const hit = all.find(({ cell: c }) => x >= c.x && x <= c.x + c.w && y >= c.y && y <= c.y + c.h);
    if (!hit) return null;
    const { t, r, far } = hit, tip = hit.its.at(x, y);
    if (y >= r.y) return tip && { ...tip, head: `${t.name}, ${tip.head}` };
    on.over.replaceChildren();
    if (!t.say || !t.because || x < r.x + r.w - far - 8) return null;
    add(on.over, "path", { d: `M${r.x + r.w - far} ${r.y - 4}h${far}`, class: "cross" });
    return { x: r.x + r.w - far, y: r.y, head: t.because, rows: [] };
  };
  return { rects: { y: { ...plot, x: on.x, w: left }, x: { ...plot, y: plot.y + plot.h, h: foot }, plot }, at, page: { at: now, of, room, cells: all.map((a) => a.cell) } };
}
