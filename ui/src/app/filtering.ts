// What a filter by hand knows (Filters.tsx draws it): the rows that stay, as the `where` of a chart's description, one column at a time.
import { said, when } from "../chart/axis";
import type { Column } from "./building";

export type Where = readonly unknown[];
type One = readonly [column: string, op: string, value: unknown];
/** What a card shows, as mentat counted it under the other filters (src/mentat/chartfilter.py). */
export interface Words { values: readonly (readonly [name: string, n: number])[]; found: number; different: number; keep?: readonly string[] | null; missing?: readonly string[] }
export interface Numbers { low: string; high: string; whole: boolean; edges: readonly number[]; counts: readonly number[] }
export interface Times { low: string; high: string; units: readonly string[]; unit: string; starts: readonly string[]; ends: readonly string[]; counts: readonly number[] }
export interface Counts { rows?: number; of?: number; cards?: Readonly<Record<string, Words | Numbers | Times>>; dropped?: boolean }
/** From and to, both belong to it. Empty: it is open there. */
export type Ends = readonly [from: string, to: string];

const isEnds = (r: unknown): r is Ends => Array.isArray(r) && r.length === 2 && r.every((d) => typeof d === "string");
const isOne = (w: unknown): w is One => Array.isArray(w) && w.length === 3 && typeof w[0] === "string" && typeof w[1] === "string";
const on = (where: Where, name: string): One[] => where.filter(isOne).filter((w) => w[0] === name);
const text = (v: unknown): string => (typeof v === "string" ? v : JSON.stringify(v));
export const filtered = (where: Where): string[] => [...new Set(where.filter(isOne).map((w) => w[0]))];
/** The filter on one column becomes `next`, at the place where it stood. */
export function put(where: Where, name: string, next: readonly One[]): Where {
  const at = where.findIndex((w) => isOne(w) && w[0] === name), rest = where.filter((w) => !isOne(w) || w[0] !== name);
  return at < 0 ? [...rest, ...next] : [...rest.slice(0, at), ...next, ...rest.slice(at)];
}
export const ofWords = (name: string, names: readonly string[]): One[] => (names.length ? [[name, "in", names]] : []);
export const ofEnds = (name: string, [from, to]: Ends, number: boolean): One[] => {
  const v = (x: string): unknown => (number ? Number(x) : x);
  return [...(from ? [[name, ">=", v(from)] as const] : []), ...(to ? [[name, "<=", v(to)] as const] : [])];
};
/** Of these values the ones that stay, null without a filter. */
export function kept(where: Where, name: string, values: readonly string[]): string[] | null {
  const mine = on(where, name);
  if (!mine.length) return null;
  if (mine.every(([, op]) => op === "in" || op === "=")) {  // also those that aren't in the list
    const sets = mine.map(([, , v]) => (Array.isArray(v) ? v.map(text) : [text(v)]));
    return (sets[0] ?? []).filter((v) => sets.every((s) => s.includes(v)));
  }
  return values.filter((v) => mine.every(([, op, x]) => { const xs = Array.isArray(x) ? x.map(text) : [text(x)], one = xs[0] ?? ""; return op === "!=" ? v !== one : op === "<" ? v < one : op === "<=" ? v <= one : op === ">" ? v > one : op === ">=" ? v >= one : xs.includes(v); }));
}
/** From and to over all of it. `high`: the column's newest date, from which "last n days" counts back. */
export function endsOf(where: Where, name: string, high = ""): Ends | null {
  const mine = on(where, name), several = spansOf(where, name), last = lastOf(where, name);
  if (several) return [several[0]?.[0] ?? "", several.at(-1)?.[1] ?? ""];
  if (last) return [Number.isNaN(at(high)) ? "" : dayOf(at(high) - (last - 1) * DAY), ""];
  const end = (ops: string): string => { const w = mine.find(([, op]) => ops.split(" ").includes(op)); return w ? text(Array.isArray(w[2]) ? w[2][0] : w[2]) : ""; };
  return mine.length ? [end(">= > = in"), end("<= < = in")] : null;
}
const DAY = 86400e3, at = (day: string): number => Date.parse(day.slice(0, 10)), dayOf = (t: number): string => new Date(t).toISOString().slice(0, 10);
/** Where a day or a time of the day begins, and where the next one does. */
const since = (v: string): number => (v.length > 10 ? Date.parse(v.slice(0, 23).replace(" ", "T") + "Z") : at(v)), until = (v: string): number => (v.length > 10 ? since(v) + 1 : at(v) + DAY);
/** The bars are hours or minutes: all of the file is from one day. */
export const clocked = (k: Times | undefined): boolean => (k?.starts[0]?.length ?? 0) > 10;
/** Whether a bar of dates has a part in this stretch. */
export const touches = (k: Times, i: number, [from, to]: Ends): boolean => (!to || since(k.starts[i] ?? "") < until(to)) && (!from || until(k.ends[i] ?? "") > since(from));
/** Several stretches of dates, each with its last day. */
const spansOf = (where: Where, name: string): readonly Ends[] | null => { const [one, more] = on(where, name); return one?.[1] === "within" && !more && Array.isArray(one[2]) ? one[2].filter(isEnds) : null; };
/** The n of "last n days". */
export const lastOf = (where: Where, name: string): number => { const [one, more] = on(where, name); return one?.[1] === "last" && !more ? Number(one[2]) : 0; };
export const stretches = (where: Where, name: string, high = ""): readonly Ends[] => { const ends = endsOf(where, name, high); return spansOf(where, name) ?? (ends ? [ends] : []); };
/** A bar more, or out again if it's in. Stretches that touch become one; one from the file's first day to its last is no filter. */
export function toggled(name: string, had: readonly Ends[], [from, to]: Ends, low: string, high: string): One[] {
  const first = at(low), newest = at(high), a = at(from), b = at(to), bar: [number, number] = [a, b], all = had.map(([f, t]): [number, number] => [f ? at(f) : first, t ? at(t) : newest]);
  const cut = all.some(([f, t]) => f <= Math.max(a, first) && t >= Math.min(b, newest)), now: [number, number][] = [];
  for (const [f, t] of cut ? all.flatMap(([f, t]): [number, number][] => [[f, Math.min(t, a - DAY)], [Math.max(f, b + DAY), t]]) : [...all, bar].sort((m, n) => m[0] - n[0])) {
    const on = now.at(-1);
    if (f > t) continue;
    if (on && f <= on[1] + DAY) on[1] = Math.max(on[1], t); else now.push([f, t]);
  }
  const [one] = now;
  return !one ? [] : now.length > 1 ? [[name, "within", now.map(([f, t]) => [dayOf(f), dayOf(t)])]] : ofEnds(name, [one[0] <= first ? "" : dayOf(one[0]), one[1] >= newest ? "" : dayOf(one[1])], false);
}
/** "Sep 7 to Sep 13", with the year where it isn't the newest one's. */
export function days([from, to]: Ends, year = ""): string {
  const one = (d: string): string => (Number.isNaN(at(d)) ? d : when(at(d), DAY, d.slice(0, 4) === year ? at(d) : undefined) + (d.length > 10 ? ` ${d.slice(11, 16)}` : ""));
  return from === to ? one(from) : !from ? `up to ${one(to)}` : !to ? `from ${one(from)}` : `${one(from)} to ${one(to)}`;
}
export const figure = (v: string): string => { const n = Number(v); return Number.isFinite(n) && Math.abs(n) < 1e15 ? n.toLocaleString("en", { maximumSignificantDigits: 15 }).replace("-", "\u2212") : v; };
const lastSaid = (n: number): string => `last ${n.toLocaleString("en")} day${n === 1 ? "" : "s"}`;
/** The filter on a column in words, as its chip says it. */
export function told(where: Where, c: Column | undefined, name: string): string {
  const mine = on(where, name), ends = endsOf(where, name);
  if (!ends) return name;
  const several = spansOf(where, name), last = lastOf(where, name), year = c?.high.slice(0, 4);
  if (last) return `${name} ${lastSaid(last)}`;
  if (several) return several.length > 2 ? `${name}: ${several.length} date ranges` : `${name} ${several.map((one) => days(one, year)).join(", ")}`;
  const plain = mine.every(([, op]) => op === ">=" || op === "<="), names = mine.every(([, op]) => op === "in" || op === "=") ? kept(where, name, []) ?? [] : null;
  if (names) return names.length > 3 ? `${name}: ${names.length.toLocaleString("en")} values` : `${name} ${names.map((v) => v || "(empty)").join(", ")}`;
  if (!plain) return mine.map(([, op, v]) => `${name} ${op} ${Array.isArray(v) ? v.map(text).join(", ") : text(v)}`).join(", ");
  if (c?.kind === "time") return `${name} ${days(ends, c.high.slice(0, 4))}`;
  const [from, to] = ends.map((v) => v && figure(v));
  return `${name} ${!from ? `up to ${to}` : !to ? `from ${from}` : `${from} to ${to}`}`;
}

/** Where the ends stand on the bars, as shares of their width. */
export function spots(k: Numbers | Times, ends: Ends | null): [number, number] {
  const share = (v: string, end: 0 | 1): number => {
    if (!v) return end;
    if ("starts" in k) {
      const n = k.starts.length, t = end ? until(v) : since(v), i = k.starts.findLastIndex((d) => since(d) <= t), from = since(k.starts[i] ?? "");
      return i < 0 ? 0 : (i + Math.min(1, (t - from) / (until(k.ends[i] ?? "") - from))) / n;
    }
    const lo = k.edges[0] ?? 0, hi = k.edges.at(-1) ?? 1;
    return Math.min(1, Math.max(0, (Number(v) + (end && k.whole ? 1 : 0) - lo) / (hi - lo)));  // a whole number ends where the next one begins
  };
  return [share(ends?.[0] ?? "", 0), share(ends?.[1] ?? "", 1)];
}
const fine = (k: Numbers): number => { const step = (k.edges[1] ?? 1) - (k.edges[0] ?? 0); return k.whole ? 0 : Math.min(12, Math.max(0, 1 - Math.floor(Math.log10(step) + 1e-9))); };
/** The value at a share of the bars. Dates snap to them, numbers to round ones. "" at the file's own end. */
export function valueAt(k: Numbers | Times, share: number, end: 0 | 1): string {
  if ("starts" in k) {
    const n = k.starts.length, i = Math.round(share * n);
    return end ? (i >= n ? "" : k.ends[Math.max(0, i - 1)] ?? "") : i <= 0 ? "" : k.starts[Math.min(n - 1, i)] ?? "";
  }
  const lo = k.edges[0] ?? 0, hi = k.edges.at(-1) ?? 1, v = lo + share * (hi - lo) - (end && k.whole ? 1 : 0);
  return end ? (v >= Number(k.high) ? "" : v.toFixed(fine(k))) : v <= Number(k.low) ? "" : v.toFixed(fine(k));
}
/** One step of the keyboard from there. */
export function nudged(k: Numbers | Times, ends: Ends, end: 0 | 1, by: number): string {
  const n = "starts" in k ? k.starts.length : 2 * (k.edges.length - 1), from = spots(k, ends)[end] * n;
  return valueAt(k, Math.min(1, Math.max(0, (by > 0 ? Math.floor(from + 1e-6) + 1 : Math.ceil(from - 1e-6) - 1) / n)), end);
}
/** Whether the two ends are in order. An open one always is. */
export const inOrder = ([from, to]: Ends, number: boolean): boolean => !from || !to || (number ? Number(from) <= Number(to) : from <= to);
/** As typed: an end at or beyond the file's own, or nothing, is none. undefined: no number. */
export function typed(k: Numbers | Times, v: string, end: 0 | 1): string | undefined {
  if ("starts" in k) return !v.trim() ? "" : /^\d{4}-\d\d-\d\d$/.test(v.trim()) && !Number.isNaN(at(v.trim())) ? v.trim() : undefined;
  const s = v.trim().replace(/\u2212/g, "-").replace(/,(?=\d{3}(\D|$))/g, "").replace(",", ".");
  if (!s) return "";
  const n = Number(s);
  return !Number.isFinite(n) ? undefined : end ? (n >= Number(k.high) ? "" : String(n)) : n <= Number(k.low) ? "" : String(n);
}
export const axisText = (k: Numbers, v: string): string => said(Number(v), 10 ** -fine(k));
