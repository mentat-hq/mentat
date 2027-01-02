// Histogram, bars and scatter plot out of what plot.py worked out. Like paint.ts it computes only places.
import { axis, said, when } from "./axis";
import { add, beside, cut, LEFT, TOP, tones, upright } from "./paint";
import type { Dots, Painted, Rect, Tip } from "./paint";
import type { Sheet } from "./glide";

/** most: the highest column of the charts side by side. step: of the gauge, whose values lie half a step inside the bars' edges; 0: none. */
export interface Histogram { most?: number; y: string; group: string | null; start: number; width: number; step: number; whole: boolean; marks: readonly number[]; beyond: number; left_out: number; groups: readonly { name: string; n: number; counts: readonly number[]; share: readonly number[] }[] }
/** names, ends: every bar of the charts side by side, so that each has its place in all of them. */
export interface Bars { names?: readonly string[]; ends?: readonly [number, number]; what: string; x: string; bars: readonly { name: string; v: number }[]; left_out: number }
export interface Scatter { x: string; y: string; group: string | null; along: "time" | "number"; marks: readonly number[]; across: readonly number[]; names: readonly string[]; left_out: number; beyond: number; dots: Dots; fit?: Fit }
/** no: why there is no switch to the other kind. band: [x, from, to] along the line. */
export interface Fit { kind: string; no: string; equal: boolean; lines: readonly { name: string; ends: readonly [readonly [number, number], readonly [number, number]]; band?: readonly (readonly [number, number, number])[] }[] }

const FOOT = 44, HEAD = 20, NEAR = 24;  // under the plot: the marks and the name of x
interface Frame { plot: Rect; rects: Painted["rects"] }
function frame(p: Sheet, name: string, left = LEFT): Frame {
  const { w, h } = p, plot: Rect = { x: p.x + left, y: p.y + TOP, w: Math.max(1, w - left - 4), h: Math.max(1, h - TOP - FOOT) }, foot = plot.y + plot.h;
  p.put("name:x", "text", { x: plot.x + plot.w / 2, y: foot + 36, class: "name", "text-anchor": "middle" }, cut(name, plot.w));
  return { plot, rects: { y: { x: p.x, y: plot.y, w: left, h: plot.h }, x: { x: plot.x, y: foot, w: plot.w, h: FOOT }, plot } };
}
const base = (on: Sheet, r: Rect, y = r.y + r.h, i = 0): void => { on.put(`base:${i}`, "line", { x1: r.x, x2: r.x + r.w, y1: y, y2: y, class: "base" }); };
/** Round numbers from `lo` to `hi`, whole ones for a count. */
const round = (lo: number, hi: number, px: number, whole: boolean): number[] => axis("number", lo, hi, px, () => 26).ticks.map((t) => t.v).filter((v) => !whole || Math.abs(v - Math.round(v)) < 1e-9);
/** With no zeros at its end: the reading as the file has it. */
const plainly = (v: number, step: number): string => { const t = said(v, step); return t.includes(".") && !t.includes("e") ? t.replace(/\.?0+$/, "") : t; };
/** A value of a gauge with all its digits, and no more. */
const exact = (v: number, step: number): string => {
  let fine = 10 ** Math.floor(Math.log10(step) + 1e-9);
  for (let i = 0; i < 4 && Math.abs(v / fine - Math.round(v / fine)) > 1e-3; i++) fine /= 10;
  return said(v, fine);
};
const count = (n: number, one: string): string => `${n.toLocaleString("en")} ${one}${n === 1 ? "" : "s"}`;

/** One group: how many readings. Several: a row for each, and the share of its readings, since the groups may differ in size. */
export function histogram(on: Sheet, p: Histogram): Painted {
  const { plot, rects } = frame(on, p.y), bins = p.groups[0]?.counts.length ?? 1, end = p.start + p.width * bins, each = plot.h / Math.max(1, p.groups.length), many = p.group !== null, step = p.marks.length > 1 ? (p.marks[1] ?? 1) - (p.marks[0] ?? 0) : p.width;
  const x = (v: number): number => plot.x + ((v - p.start) / (end - p.start)) * plot.w, tall = (g: Histogram["groups"][number]): readonly number[] => (many ? g.share : g.counts), top = p.most ?? Math.max(...p.groups.flatMap(tall), many ? 0.1 : 1);
  on.scales.set("x:" + p.y, { at: x, from: plot.x, to: plot.x + plot.w });
  const rows = p.groups.map((g, i) => {
    const r: Rect = { x: plot.x, y: plot.y + i * each + (many ? HEAD : 0), w: plot.w, h: Math.max(1, each - (many ? HEAD + 4 : 0)) }, y = upright(on, `readings:${g.name}`, r, [r], round(0, top, r.h, !many), many ? "" : "readings", [0, top * 1.04], many ? "%" : "");
    if (many) { const name = cut(g.name, r.w * 0.6); on.put(`head:${g.name}`, "text", { x: r.x, y: r.y - 6, class: "head" }, name); on.put(`many:${g.name}`, "text", { x: r.x + on.wide(name, "head") + 12, y: r.y - 6, class: "tick" }, count(g.n, "reading")); }
    base(on, r, r.y + r.h, i);
    tall(g).forEach((n, k) => { if (n) { const from = x(p.start + k * p.width), wide = x(p.start + (k + 1) * p.width) - from, gap = wide > 5 ? 1 : 0; on.put(`column:${p.y}:${g.name}:${k}`, "rect", { x: from + gap, y: y(n), width: wide - 2 * gap, height: r.y + r.h - y(n), rx: gap * 1.5, class: "bar", "data-name": `${g.name} ${k}` }, "", { from: { y: r.y + r.h, height: 0 }, ...(g.name && { par: `column:${p.y}::${k}` }) }); } });
    return { g, r, y };
  });
  const wide = Math.max(...p.marks.map((m) => said(m, step).length)) * 6.4 + 10, every = Math.max(1, Math.ceil((p.marks.length * wide) / plot.w));
  p.marks.forEach((m, i) => { if (i % every === 0) { const at = x(m); on.put("along:" + p.y, "text", { x: Math.min(plot.x + plot.w, at), y: plot.y + plot.h + 18, class: "tick", "text-anchor": at > plot.x + plot.w - wide / 2 ? "end" : "middle" }, said(m, step), { on: { scale: "x:" + p.y, axis: "x", v: m, where: (to) => ({ x: to }) } }); } });
  const cross = on.over;
  return { rects, at: (px, py) => {
    cross.replaceChildren();
    const k = Math.floor(((px - plot.x) / plot.w) * bins), row = rows[Math.floor((py - plot.y) / each)], n = row?.g.counts[k];
    if (!row || n === undefined) return null;
    const from = p.start + k * p.width, to = from + p.width, fine = Math.min(step, p.width), middle = x(from + p.width / 2), first = exact(from + p.step / 2, p.step || 1), last = exact(to - p.step / 2, p.step || 1), says = !p.step ? `${said(from, fine)} to ${said(to, fine)}` : first === last ? first : `${first} to ${last}`;
    add(cross, "line", { x1: middle, x2: middle, y1: row.r.y, y2: row.r.y + row.r.h, class: "cross" });
    return { x: middle, y: row.r.y + 8, head: [says, row.g.name].filter(Boolean).join(", "), rows: [{ name: "readings", tone: "", says: n.toLocaleString("en") }, { name: "share", tone: "", says: `${(row.g.share[k] ?? 0).toFixed(1)}%` }] };
  } };
}

/** Names under their places: what all of them begin with is left out first, since only the rest tells them apart. Still too many: every second or third has one. */
function brief(names: readonly string[], slot: number): string[] {
  if (names.length < 2 || names.every((n) => cut(n, slot - 8) === n)) return names.map((n) => cut(n, slot - 8));
  const [first = "", ...rest] = names;
  let same = 0;
  while (same < first.length && rest.every((n) => n[same] === first[same])) same++;
  while (same && /[\p{L}\p{N}]/u.test(first[same - 1] ?? "")) same--;  // never inside a word
  const some = names.map((n) => n.slice(same)), every = Math.max(1, Math.ceil(Math.min(48, Math.max(...some.map((n) => n.length)) * 6.4 + 9) / slot));
  return some.map((n, i) => (i % every ? "" : cut(n, slot * every - 8)));
}

export function bars(on: Sheet, p: Bars): Painted {
  const { plot, rects } = frame(on, p.x), values = p.bars.map((b) => b.v), whole = values.every(Number.isInteger), [low, high] = p.ends ?? [Math.min(0, ...values), Math.max(0, ...values)], order = p.names ?? p.bars.map((b) => b.name), room = (high - low || 1) * 0.1, lo = low < 0 ? low - room : 0, hi = high > 0 || !low ? high + room : 0;
  const marks = round(lo, hi, plot.h, whole), step = (marks[1] ?? hi) - (marks[0] ?? lo), y = upright(on, p.what, plot, [plot], marks, p.what, [lo, hi]), slot = plot.w / Math.max(1, order.length), half = Math.min(32, slot * 0.3), zero = y(0), middle = (i: number): number => plot.x + slot * (i + 0.5);
  const says = (v: number): string => (whole ? v.toLocaleString("en").replace("-", "\u2212") : said(v, step / 100)), fits = Math.max(...values.map((v) => says(v).length)) * 6.6 + 4 <= slot;
  const names = brief(order, slot);
  base(on, plot, zero);
  p.bars.forEach((b) => {
    const m = middle(order.indexOf(b.name)), to = y(b.v), up = b.v >= 0, round = Math.min(3, Math.abs(zero - to), half), turn = up ? round : -round;
    on.put(`bar:${p.x}:${b.name}`, "path", { d: `M${m - half} ${zero}V${to + turn}q0 ${-turn} ${round} ${-turn}h${2 * (half - round)}q${round} 0 ${round} ${turn}V${zero}z`, class: "bar", "data-name": b.name }, "", { from: { d: `M${m - half} ${zero}V${zero}q0 0 0 0h${2 * half}q0 0 0 0V${zero}z` } });
    if (fits) on.put(`value:${p.x}:${b.name}`, "text", { x: m, y: up ? to - 7 : to + 15, class: "tick on", "text-anchor": "middle" }, says(b.v));
  });
  names.forEach((name, i) => { if (name) on.put(`under:${p.x}:${order[i] ?? ""}`, "text", { x: middle(i), y: plot.y + plot.h + 18, class: "tick", "text-anchor": "middle" }, name); });
  return { rects, at: (px, py) => {
    const i = Math.floor((px - plot.x) / slot), b = py < plot.y ? undefined : p.bars.find((one) => one.name === order[i]);
    return b ? { x: middle(i), y: plot.y + 6, head: b.name, rows: [{ name: p.what, tone: "", says: says(b.v) }] } : null;
  } };
}

export function scatter(on: Sheet, p: Scatter, whole?: readonly string[]): Painted {
  const { plot, rects } = frame(on, p.x, beside(p.marks)), y = upright(on, p.y, plot, [plot], p.marks, p.y), color = tones(p.names.slice(0, 4), new Set(), whole), timed = p.along === "time", k = timed ? 1000 : 1, lo = (p.across[0] ?? 0) * k, hi = (p.across.at(-1) ?? 1) * k;
  const a = axis(p.along, lo, hi, plot.w, (l) => l.length * 6 + 16), x = (v: number): number => plot.x + a.at(v * k), ends = timed && a.ticks.length < 2, tight = plot.w < 140, side = ends ? (tight ? 18 : 32) : timed ? 14 : 0, tone = (g: number): string => (p.group === null ? "g1" : color.get(p.names[g] ?? "") ?? "g0");
  base(on, plot);
  on.scales.set("x:" + p.x, { at: (v) => plot.x + a.at(v), from: plot.x, to: plot.x + plot.w });
  for (const t of ends ? [lo, hi].map((v) => ({ v, label: when(v, 86400e3, tight ? v : undefined) })) : a.ticks) on.put("along:" + p.x, "text", { x: Math.min(plot.x + plot.w + 4 - t.label.length * 3.1, Math.max(plot.x + side, plot.x + a.at(t.v))), y: plot.y + plot.h + 18, class: "tick", "text-anchor": "middle" }, t.label, { on: { scale: "x:" + p.x, axis: "x", v: t.v, where: (to) => ({ x: to }) } });
  const path = (all: readonly (readonly [number, number])[]): string => "M" + all.map(([at, v]) => `${x(at)} ${y(v)}`).join("L"), its = (name: string): string => (p.group === null ? "g1" : color.get(name) ?? "g0"), lines = (p.fit?.lines ?? []).filter((l) => p.group === null || color.has(l.name));
  for (const l of lines) if (l.band) on.put(`band:${l.name}`, "path", { d: path([...l.band.map(([at, low]) => [at, low] as const), ...l.band.map(([at, , high]) => [at, high] as const).reverse()]) + "z", class: "band " + its(l.name) });
  const spots = p.dots.points.map(([at, v, g, id], i) => ({ i, id, at, v, g, x: x(at), y: y(v) })), r = spots.length > 1500 ? 1.8 : 2.6;
  for (const s of [...spots].sort((m, n) => Number(tone(m.g) !== "g0") - Number(tone(n.g) !== "g0"))) on.put(`row:${s.id ?? s.i}`, "circle", { cx: s.x, cy: s.y, r, class: "dot one " + tone(s.g) }, "", { from: { r: 0 }, crowd: true });
  if (p.fit?.equal) { const m = Math.max(lo, p.marks[0] ?? 0), n = Math.min(hi, p.marks.at(-1) ?? 1); if (m < n) on.put("equal", "path", { d: path([[m, m], [n, n]]), class: "equal" }); }
  for (const l of lines) for (const c of ["halo", "line fit " + its(l.name)]) on.put(`${c.slice(0, 4)}:${l.name}`, "path", { d: path(l.ends), class: c });
  const cross = on.over, fine = Math.abs((p.marks[1] ?? 1) - (p.marks[0] ?? 0)) / 1000, across = (hi - lo) / k / 10000;
  return { rects, at: (px, py): Tip | null => {
    cross.replaceChildren();
    const far = (s: { x: number; y: number }): number => Math.hypot(s.x - px, s.y - py), near = spots.reduce<(typeof spots)[number] | undefined>((m, s) => (!m || far(s) < far(m) ? s : m), undefined);
    if (!near || far(near) > NEAR) return null;
    add(cross, "circle", { cx: near.x, cy: near.y, r: 6, class: "ring" });
    const name = p.group === null ? "" : p.names[near.g] ?? "another group", place = timed ? when(near.at * 1000, 60e3) : plainly(near.at, across);
    return { x: near.x, y: Math.min(near.y, plot.y + plot.h - 60), head: name || (timed ? place : "Reading"), rows: [...(name || !timed ? [{ name: p.x, tone: "", says: place }] : []), { name: p.y, tone: name ? tone(near.g) : "", says: plainly(near.v, fine) }] };
  } };
}
