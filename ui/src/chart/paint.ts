// Paints what plot.py worked out into any box of the page: no number is computed here, only places. It knows no tab, button or message.
import { axis, said, when } from "./axis";
import type { Sheet, Stop } from "./glide";

export interface Box { name: string; n: number; apart: boolean; box: readonly number[] | null; ends: readonly [number, number]; far: readonly number[]; below: boolean; above: boolean }
/** Single readings: x, y, the number of its group and its row in the file, which is its name on every chart. Of very many only some are here. */
export interface Dots { points: readonly (readonly [x: number, y: number, group: number, row?: number])[]; of: number; aside: number }
/** names: all groups of the charts side by side, so that each has its place in every one of them. */
export interface Boxes { names?: readonly string[]; y: string; group: string; marks: readonly number[]; boxes: readonly Box[]; left_out: number; beyond: number }
export interface Line { what: string; x: string; along: "time" | "number" | "words"; marks: readonly number[]; ends: readonly [number, number]; long: number; per: string; beyond: number; left_out: number; dots?: Dots;
  lines: readonly { name: string; points: readonly (readonly [number, number])[] }[] }
export interface Rect { x: number; y: number; w: number; h: number }
/** One chart among several, with its heading, and which of them are on this page. */
export interface Cell extends Rect { name: string }
export interface Page { at: number; of: number; room: number; cells: readonly Cell[] }
/** What the pointer is on, and where its words go. */
export interface Tip { x: number; y: number; head: string; rows: readonly { name: string; tone: string; says: string }[] }
/** rects: the strip of the y axis, the strip of the x axis and the plot. at: what the pointer is on, marked in the picture. */
/** places: where each box stands. mid: the middle of the axis that x is on, if that is only a part of the plot. */
export interface Painted { page?: Page; mid?: number; places?: ReadonlyMap<string, number>; rects: { y: Rect; x: Rect; plot: Rect }; at(x: number, y: number): Tip | null }

export const LEFT = 58, FOOT = 26;
export const TOP = 8;
const GAP = 14, LETTER = 6.4;
type Of = Record<string, string | number>;
export function add(to: Element, tag: string, of: Of, text = ""): Element {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(of)) e.setAttribute(k, String(v));
  if (text) e.textContent = text;
  to.append(e);
  return e;
}
export const inOrder = (a: string, b: string): number => a.localeCompare(b, "en", { numeric: true });

/** How much room the numbers of a y axis and its name take. */
export const beside = (marks: readonly number[]): number => { const step = (marks[1] ?? 1) - (marks[0] ?? 0); return Math.max(LEFT, 26 + Math.max(0, ...marks.map((m) => said(m, step).length)) * 6.6); };
/** A y axis with these round numbers, and their lines across each of `on`. Returns where a value stands. `key`: the same axis on another chart has it too. */
export function upright(p: Sheet, key: string, r: Rect, on: readonly Rect[], marks: readonly number[], name: string, ends: readonly [number, number] = [marks[0] ?? 0, marks.at(-1) ?? 1], unit = ""): (v: number) => number {
  const [lo, hi] = ends, foot = r.y + r.h, step = (marks[1] ?? hi) - (marks[0] ?? lo), y = (v: number): number => foot - ((Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo)) * r.h, every = Math.max(1, Math.ceil((marks.length * 16) / Math.max(1, r.h))), scale = "y:" + key;
  p.scales.set(scale, { at: (v) => foot - ((v - lo) / (hi - lo)) * r.h, from: r.y, to: foot });
  marks.forEach((m, i) => {
    if (y(m) < foot - 0.5) on.forEach((one, n) => p.put(`grid:${key}:${n}:${m}`, "line", { x1: one.x, x2: one.x + one.w, y1: y(m), y2: y(m), class: "grid" }, "", { on: { scale, axis: "y", v: m, where: (at) => ({ y1: at, y2: at }) } }));
    if (i % every === 0) p.put("tick:" + key, "text", { x: r.x - 8, y: y(m) + 4, class: "tick", "text-anchor": "end" }, said(m, step) + unit, { on: { scale, axis: "y", v: m, where: (at) => ({ y: at + 4 }) } });
  });
  if (name) p.put("name:" + key, "text", { x: 0, y: 0, class: "name", "text-anchor": "middle", transform: `translate(${p.x + 11} ${r.y + r.h / 2}) rotate(-90)` }, name);
  return y;
}

/** A color by name, the same in both halves. Of more than 4 groups only those that stand apart have one. `whole`: the groups before a filter, so that each keeps its color. */
export function tones(names: readonly string[], apart: ReadonlySet<string>, whole?: readonly string[]): Map<string, string> {
  const all = (whole && whole.length <= 4 && names.every((n) => whole.includes(n)) ? [...whole] : [...names]).sort(inOrder), odd = all.filter((n) => apart.has(n)), order = ["g2", "g1", "g3", "g4"];
  return new Map(all.map((n, i) => [n, all.length <= 4 || !odd.length && all.length === 5 && i < 4 ? "g" + (i + 1) : order[odd.indexOf(n)] ?? "g0"] satisfies [string, string]).filter(([n]) => names.includes(n)));
}
/** Names of machines mostly differ at their end. */
export const cut = (name: string, room: number): string => { const n = Math.floor(room / LETTER); return name.length <= n ? name : n < 3 ? "" : name.slice(0, Math.ceil((n - 1) / 2)) + "\u2026" + name.slice(name.length - Math.floor((n - 1) / 2)); };

export function paint(p: Sheet, boxes: Boxes | undefined, line: Line | undefined, dots = false, whole?: readonly string[], its?: ReadonlyMap<string, string>): Painted {
  const { w, h } = p, marks = boxes?.marks ?? line?.marks ?? [], start = beside(marks), head = p.y + TOP;
  const gone = (boxes?.names ?? []).filter((n) => !boxes?.boxes.some((b) => b.name === n)).map((name): Box => ({ name, n: 0, apart: false, box: null, ends: [0, 0], far: [], below: false, above: false }));
  const all = [...(boxes?.boxes ?? []), ...gone].sort((a, b) => inOrder(a.name, b.name)), odd = new Set(all.filter((b) => b.apart).map((b) => b.name));
  const color = its ?? tones(boxes ? all.map((b) => b.name) : line?.lines.map((l) => l.name) ?? [], odd, whole), tone = (name: string): string => (color.get(name) ?? "g0") + (odd.has(name) ? " odd" : "");
  const high = Math.max(0, h - TOP - FOOT), wide = !boxes ? 0 : !line ? w - start : Math.min(Math.max(all.length * (w < 520 ? 34 : 52), w < 360 ? 0 : 130), w * 0.42);
  const left: Rect = { x: p.x + start, y: head, w: line ? Math.max(0, w - start - (boxes ? wide + GAP : 4)) : 0, h: high }, right: Rect = { x: p.x + w - wide, y: head, w: wide, h: high };
  const halves = [...(line ? [left] : []), ...(boxes ? [right] : [])], foot = head + high, yof = boxes?.y ?? line?.what ?? "", by = boxes?.group ?? line?.x ?? "";
  const rects = { y: { x: p.x, y: head, w: start, h: high }, x: { x: p.x + start, y: foot, w: w - start, h: FOOT }, plot: { x: p.x + start, y: head, w: w - start, h: high } };
  (halves.length ? halves : [rects.plot]).forEach((r, i) => p.put(`base:${i}`, "line", { x1: r.x, x2: r.x + r.w, y1: foot, y2: foot, class: "base" }));
  const lo = marks[0] ?? 0, hi = marks.at(-1) ?? 1, step = (marks[1] ?? hi) - lo;
  const y = upright(p, yof, rects.plot, halves, marks, yof);

  /** A sign at the edge for what lies beyond it. */
  const out = (name: string, m: number, up: boolean, t: string): void => { p.put(`out:${name}:${up ? "up" : "down"}`, "path", { d: up ? `M${m - 4} ${head + 5}l4 -5l4 5z` : `M${m - 4} ${foot - 6}l4 5l4 -5z`, class: "dot out " + t }); };
  const spots = new Map<number, { name: string; v: number }[]>();  // what stands at each x
  let x = (_: number): number => 0;
  if (line) {
    const k = line.along === "time" ? 1000 : 1, half = line.long / 2, last = Math.max(line.ends[1] + line.long, ...(line.dots?.points.map((p) => p[0]) ?? [])), a = axis(line.along === "time" ? "time" : "number", line.ends[0] * k, last * k, left.w, (l) => l.length * 6 + 16);
    x = (v) => left.x + a.at((v + half) * k);
    const scale = "x:" + line.x;
    p.scales.set(scale, { at: (v) => left.x + a.at(v), from: left.x, to: left.x + left.w });
    const ends = a.ticks.length > 1 || k === 1 ? undefined : [line.ends[0] * k, last * k], tight = left.w < 140, side = ends ? (tight ? 18 : 32) : k === 1 ? 6 : 14;
    for (const t of ends?.slice(0, left.w < 80 ? 1 : 2).map((v) => ({ v, label: when(v, 86400e3, tight ? v : undefined) })) ?? a.ticks) p.put("along:" + line.x, "text", { x: Math.min(left.x + left.w - (ends ? side : 6), Math.max(left.x + side, left.x + a.at(t.v))), y: foot + 18, class: "tick", "text-anchor": "middle" }, t.label, { on: { scale, axis: "x", v: t.v, where: (at) => ({ x: at }) } });
    if (dots) line.dots?.points.forEach(([at, v, g, id], i) => p.put(`row:${id ?? i}`, "circle", { cx: left.x + a.at(at * k), cy: y(v), r: 1.8, class: "dot one " + (color.get(boxes?.boxes[g]?.name ?? "") ?? "g0") }, "", { from: { r: 0 }, crowd: true }));
    for (const one of [...line.lines].sort((m, n) => Number(tone(m.name) !== "g0") - Number(tone(n.name) !== "g0"))) {  // those in color on top
      const inside = (q: readonly [number, number] | undefined): boolean => q !== undefined && q[1] >= lo && q[1] <= hi, pts = one.points;  // the line stops where it leaves the axis
      const stops = pts.map((q): Stop => [q[0], x(q[0]), y(q[1]), inside(q)]), its = `${line.x}:${one.name}`;
      p.put("halo:" + its, "path", { class: "halo" }, "", { stops, ...(one.name && { par: `halo:${line.x}:` }) });
      p.put("line:" + its, "path", { class: "line " + tone(one.name), "data-name": one.name }, "", { stops, ...(one.name && { par: `line:${line.x}:` }) });
      pts.forEach((q, i) => {
        if (!inside(q)) out(`${its}:${q[0]}`, x(q[0]), q[1] > hi, tone(one.name));
        else if (!inside(pts[i - 1]) && !inside(pts[i + 1])) p.put(`lone:${its}:${q[0]}`, "circle", { cx: x(q[0]), cy: y(q[1]), r: 2.5, class: "dot " + tone(one.name) });
      });
      for (const [at, v] of one.points) spots.set(at, [...(spots.get(at) ?? []), { name: one.name, v }]);
    }
  }
  const slot = Math.min(110, right.w / Math.max(1, all.length)), from = right.x + (right.w - slot * all.length) / 2, middle = (i: number): number => from + slot * (i + 0.5);
  all.forEach((b, i) => {
    const m = middle(i), half = Math.min(15, slot * 0.32), t = tone(b.name), its = `${by}:${b.name}`;
    if (b.box) {
      const [low = 0, q1 = 0, mid = 0, q3 = 0, top = 0] = b.box.map(y);
      p.put("whisker:" + its, "path", { d: `M${m} ${low}V${q1}M${m} ${q3}V${top}M${m - half / 2} ${low}h${half}M${m - half / 2} ${top}h${half}`, class: "box " + t });
      p.put("box:" + its, "rect", { x: m - half, y: q3, width: half * 2, height: q1 - q3, class: "box fill " + t, "data-name": b.name });
      p.put("mid:" + its, "path", { d: `M${m - half} ${mid}h${half * 2}`, class: "mid " + t });
    }
    for (const v of b.far) p.put(`far:${its}:${v}`, "circle", { cx: m, cy: y(v), r: 2.2, class: "dot " + t });
    if (b.above) out(its, m, true, t);
    if (b.below) out(its, m, false, t);
    p.put("under:" + its, "text", { x: m, y: foot + 18, class: b.apart ? "tick on" : "tick", "text-anchor": "middle" }, cut(b.name, slot - 4));
  });

  const cross = p.over;
  const at = (px: number, py: number): Tip | null => {
    cross.replaceChildren();
    if (py < head || py > foot + FOOT) return null;
    if (line && px >= left.x - 6 && px <= left.x + left.w + 6 && spots.size) {
      const near = [...spots.keys()].reduce((m, n) => (Math.abs(x(n) - px) < Math.abs(x(m) - px) ? n : m)), its = [...(spots.get(near) ?? [])].sort((m, n) => n.v - m.v);
      add(cross, "line", { x1: x(near), x2: x(near), y1: head, y2: foot, class: "cross" });
      for (const s of its) add(cross, "circle", { cx: x(near), cy: y(s.v), r: 4, class: "at " + tone(s.name) });
      const day = when(near * 1000, line.per === "month" || line.per === "quarter" ? 30 * 86400e3 : line.per === "week" || line.per === "day" ? 86400e3 : 60e3);
      return { x: x(near), y: head + 14, head: line.along !== "time" ? `${line.x} ${near}` : [line.what.startsWith("mean") ? "Mean" : "", line.per === "week" || line.per === "quarter" ? `${line.per} from ${day}` : day].filter(Boolean).join(", "), rows: its.map((s) => ({ name: s.name || line.what, tone: tone(s.name), says: said(s.v, step / 100) })) };
    }
    const i = Math.floor((px - from) / slot), b = boxes && px >= from ? all[i] : undefined;
    if (!b) return null;
    const box = b.box, rows = box ? [["highest", b.ends[1]], ["upper quarter", box[3]], ["median", box[2]], ["lower quarter", box[1]], ["lowest", b.ends[0]]] satisfies [string, number | undefined][] : [];
    return { x: middle(i), y: head + 14, head: `${b.name}, ${b.n.toLocaleString("en")} reading${b.n === 1 ? "" : "s"}`, rows: rows.map(([name, v]) => ({ name, tone: "", says: said(v ?? 0, step / 100) })) };
  };
  return { rects, ...(line && boxes && { mid: left.x + left.w / 2 }), at, places: new Map(all.map((b, i) => [b.name, middle(i)])) };
}
