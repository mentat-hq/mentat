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
export function endsOf(where: Where, name: string): Ends | null {
  const mine = on(where, name), at = (ops: string): string => { const w = mine.find(([, op]) => ops.split(" ").includes(op)); return w ? text(Array.isArray(w[2]) ? w[2][0] : w[2]) : ""; };
  return mine.length ? [at(">= > = in"), at("<= < = in")] : null;
}

const DAY = 86400e3, at = (day: string): number => Date.parse(day.slice(0, 10));
/** "Sep 7 to Sep 13", with the year where it isn't the newest one's. */
export function days([from, to]: Ends, year = ""): string {
  const one = (d: string): string => (Number.isNaN(at(d)) ? d : when(at(d), DAY, d.slice(0, 4) === year ? at(d) : undefined));
  return from === to ? one(from) : !from ? `up to ${one(to)}` : !to ? `from ${one(from)}` : `${one(from)} to ${one(to)}`;
}
export const figure = (v: string): string => { const n = Number(v); return Number.isFinite(n) && Math.abs(n) < 1e15 ? n.toLocaleString("en", { maximumSignificantDigits: 15 }).replace("-", "\u2212") : v; };
/** The filter on a column in words, as its chip says it. */
export function told(where: Where, c: Column | undefined, name: string): string {
  const mine = on(where, name), ends = endsOf(where, name);
  if (!ends) return name;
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
      const n = k.starts.length, i = k.starts.findIndex((d, j) => v.slice(0, 10) >= d && v.slice(0, 10) <= (k.ends[j] ?? d));
      if (i < 0) return v < (k.starts[0] ?? "") ? 0 : 1;
      const from = at(k.starts[i] ?? ""), long = at(k.ends[i] ?? "") - from + DAY;
      return (i + (at(v) - from + end * DAY) / long) / n;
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
