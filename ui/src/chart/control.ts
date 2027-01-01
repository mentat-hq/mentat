// Control charts out of what plot.py worked out: points in their order, the limits, and a sign on what lies outside. Like paint.ts it computes only places.
import { axis, said } from "./axis";
import { add, cut, FOOT, LEFT } from "./paint";
import type { Painted, Rect, Tip } from "./paint";

type Limits = readonly [low: number | null, center: number | null, high: number | null];
/** A point: its number, value, 1 above and -1 below its limits, and which of `limits` are its own where there are several. */
type Point = readonly [at: number, v: number, out: number, own?: number];
export interface Plane { what: string; judged: boolean; out: number; of: number; limits: readonly Limits[]; ends: readonly [number, number]; beyond: number; points: readonly Point[] }
export interface Panel { name: string; n: number; out: number; planes: readonly Plane[]; places: readonly (readonly [number, string])[]; at: Readonly<Record<string, string>> }
export interface Control { y: string; x: string; group: string | null; panels: readonly Panel[]; left_out: number; left_outside: number }

const HEAD = 24, SIDE = 6, BETWEEN = 22, NAMES: Readonly<Record<string, string>> = { means: "mean", ranges: "range", "standard deviations": "SD" };
export const outside = (p: Panel): string => p.planes.reduce((n, q) => n + q.out, 0).toLocaleString("en");
export const unjudged = (q: Plane): string => (q.what ? `${q.what} too few to judge` : "too few points to judge");
/** Of thousands of points not every one is drawn. */
export const thinned = (q: Plane): string => (q.points.length < q.of ? `${q.points.length.toLocaleString("en")} of ${q.of.toLocaleString("en")}${q.what ? ` ${q.what}` : " points"} drawn` : "");
const own = (q: Plane, p: Point): Limits => q.limits[p[3] ?? 0] ?? [null, null, null];

/** One plane in `r`. Returns where a value stands. */
function plane(svg: Element, r: Rect, q: Plane, name: string, x: (i: number) => number): (v: number) => number {
  const [lo, hi] = q.ends, foot = r.y + r.h, y = (v: number): number => foot - ((Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo)) * r.h;
  const slack = (hi - lo) * 1e-5, within = (v: number | null): boolean => v !== null && v >= lo - slack && v <= hi + slack;  // plot.py rounds the points, not the ends
  const label = (v: number, step: number): void => { add(svg, "text", { x: r.x - 8, y: y(v) + 4, class: "tick", "text-anchor": "end" }, said(v, step)); };
  if (q.limits.length === 1) {
    const step = 10 ** Math.floor(Math.log10((hi - lo) / 50)), [low = null, center = null, high = null] = q.limits[0] ?? [], ends = [high, low].filter((v): v is number => within(v));
    ends.forEach((v, i) => { if (!i || Math.abs(y(v) - y(ends[0] ?? v)) >= 12) label(v, step); });
    if (center !== null && within(center) && ends.every((v) => Math.abs(y(v) - y(center)) >= 12)) label(center, step);
  } else {  // no single number stands for them, so the axis has round ones
    const ticks = axis("number", lo, hi, r.h, () => 26).ticks, step = (ticks[1]?.v ?? hi) - (ticks[0]?.v ?? lo);
    for (const t of ticks) label(t.v, step);
  }
  [0, 1, 2].forEach((k) => {
    let d = "", was: number | null = null;
    q.points.forEach((p, i) => {
      const line = (one: Point): number | null => { const v = own(q, one)[k] ?? null; return within(v) ? v : null; };
      const v = line(p), before = q.points[i - 1], after = q.points[i + 1];
      if (v !== was && v !== null) d += `${was === null ? "M" : "V"}${was === null ? `${before ? (x(before[0]) + x(p[0])) / 2 : r.x} ` : ""}${y(v)}`;
      if (v !== null && (!after || line(after) !== v)) d += `H${after ? (x(p[0]) + x(after[0])) / 2 : r.x + r.w}`;
      was = v;
    });
    if (d) add(svg, "path", { d, class: k === 1 ? "center" : "limit" });
  });
  add(svg, "line", { x1: r.x, x2: r.x + r.w, y1: foot, y2: foot, class: "base" });
  const inside = (p: Point | undefined): boolean => p !== undefined && within(p[1]);  // the line stops where it leaves the axis
  add(svg, "path", { d: q.points.map((p, i) => (inside(p) ? `${inside(q.points[i - 1]) ? "L" : "M"}${x(p[0]).toFixed(1)} ${y(p[1]).toFixed(1)}` : "")).join(""), class: "run" });
  for (const p of [...q.points].sort((a, b) => Math.abs(a[2]) - Math.abs(b[2]))) {  // those outside on top
    const at = x(p[0]), v = y(p[1]);
    if (!inside(p)) add(svg, "path", { d: p[1] > hi ? `M${at - 4} ${v + 6}l4 -5l4 5z` : `M${at - 4} ${v - 6}l4 5l4 -5z`, class: p[2] ? "wrong" : "point" });
    else if (p[2]) add(svg, "path", { d: `M${at - 4} ${v - 4}l8 8m0 -8l-8 8`, class: "wrong" });
    else add(svg, "circle", { cx: at, cy: v, r: q.points.length > 150 ? 1.6 : 2.3, class: "point" });
  }
  if (name) add(svg, "text", { x: 0, y: 0, class: "name", "text-anchor": "middle", transform: `translate(12 ${r.y + r.h / 2}) rotate(-90)` }, name);
  return y;
}

/** As many of a panel's five places as have room, each under the point it names. */
function places(svg: Element, r: Rect, p: Panel, x: (i: number) => number): void {
  const last = p.n - 1, wide = Math.max(...p.places.map(([, t]) => t.length)) * 6.6, even = (v: number): number => { const n = Math.floor(v + 0.5); return n - v === 0.5 && n % 2 ? n - 1 : n; };  // rounds as Python does
  const all = last < 1 ? p.places.slice(0, 1) : last < 4 || r.w < 2 * wide + 80 ? [p.places[0], p.places[4]] : r.w < 6 * wide + 40 ? [p.places[0], p.places[2], p.places[4]] : p.places;
  all.forEach((one, i) => { if (one) add(svg, "text", { x: x(even(one[0] * last)), y: r.y + r.h + 18, class: "tick", "text-anchor": last < 1 ? "middle" : i === 0 ? "start" : i === all.length - 1 ? "end" : "middle" }, cut(one[1], r.w / all.length - 8)); });
}

/** Single readings: a row for each group. Subgroups: the group `pick`, its means above and how far their readings lie apart below. */
export function controls(host: HTMLElement, title: string, c: Control, pick: number): Painted {
  const w = host.clientWidth, h = host.clientHeight, svg = add(host, "svg", { width: w, height: h, role: "img", "aria-label": title });
  host.replaceChildren(svg);
  const shown = pick < 0 ? c.panels : c.panels.slice(pick, pick + 1), each = h / Math.max(1, shown.length), wide = Math.max(0, w - LEFT - 4), top = pick < 0 && c.group ? HEAD : 8;
  const rows = shown.map((p, i) => {
    const y = i * each, room = Math.max(0, each - top - FOOT - (shown.length > 1 ? SIDE : 0)), first = p.planes.length > 1 ? (room - BETWEEN) * 0.62 : room, x = (k: number): number => LEFT + SIDE + (p.n > 1 ? k / (p.n - 1) : 0.5) * (wide - 2 * SIDE);
    if (top === HEAD) {
      const head = add(svg, "text", { x: LEFT, y: y + 13, class: "head" }, cut(p.name, wide * 0.6)), q = p.planes[0];
      if (q) add(svg, "text", { x: LEFT + (head instanceof SVGTextElement ? head.getComputedTextLength() : 0) + 12, y: y + 13, class: "tick" }, q.judged ? `${q.out.toLocaleString("en")} of ${q.of.toLocaleString("en")} outside${thinned(q) && `, ${q.points.length.toLocaleString("en")} drawn`}` : unjudged(q));
    }
    const planes = p.planes.map((q, k) => {
      const r: Rect = { x: LEFT, y: y + top + (k ? first + BETWEEN : 0), w: wide, h: Math.max(1, k ? room - BETWEEN - first : first) };
      return { q, r, y: plane(svg, r, q, NAMES[q.what] ?? (shown.length > 1 ? "" : c.y), x) };
    });
    const under = planes.at(-1)?.r;
    if (under) places(svg, under, p, x);
    return { p, x, planes, y, foot: y + top + room };
  });

  const cross = add(svg, "g", {});
  const at = (px: number, py: number): Tip | null => {
    cross.replaceChildren();
    const row = rows.find((r) => py >= r.y && py < r.y + each), all = row?.planes.flatMap((l) => l.q.points.map((p) => p[0])) ?? [];
    if (!row || !all.length || px < LEFT - SIDE || px > w) return null;
    const near = all.reduce((a, b) => (Math.abs(row.x(b) - px) < Math.abs(row.x(a) - px) ? b : a)), x = row.x(near);
    add(cross, "line", { x1: x, x2: x, y1: row.y + top, y2: row.foot, class: "cross" });
    const says = row.planes.flatMap(({ q, y }) => {
      const p = q.points.find((one) => one[0] === near), step = (q.ends[1] - q.ends[0]) / 500;
      if (!p) return [];
      add(cross, "circle", { cx: x, cy: y(p[1]), r: 6, class: "ring" });
      const [low, , high] = own(q, p), line = (name: string, v: number | null): { name: string; tone: string; says: string }[] => (q.limits.length > 1 && v !== null ? [{ name, tone: "", says: said(v, step) }] : []);
      return [...line("upper limit", high), { name: (NAMES[q.what] ?? c.y) + (p[2] > 0 ? ", above its limit" : p[2] < 0 ? ", below its limit" : ""), tone: "", says: said(p[1], step) }, ...line("lower limit", low)];
    });
    return { x, y: Math.min(row.y + top + 6, Math.max(0, h - 34 - says.length * 20)), head: `${row.p.at[near] ?? `Point ${(near + 1).toLocaleString("en")}`}${pick < 0 && row.p.name ? `, ${row.p.name}` : ""}`, rows: says };
  };
  return { rects: { y: { x: 0, y: top, w: LEFT, h: Math.max(0, h - top - FOOT) }, x: { x: LEFT, y: h - FOOT, w: wide, h: FOOT }, plot: { x: LEFT, y: top, w: wide, h: Math.max(0, h - top - FOOT) } }, at };
}
