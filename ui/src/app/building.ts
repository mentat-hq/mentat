// What the Chart Builder (Builder.tsx) knows: which column stands on which place, and how one step changes that. It draws nothing. What a column
// may do and which charts fit is mentat's word (src/mentat/chartbuild.py).
import { when } from "../chart/axis";
import type { Its } from "../chart/view";
import type { Chart } from "../shared/charts";

/** The places of a chart, in the order in which they are written. */
export const PLACES = ["y", "x", "group", "split"] as const;
export type Place = (typeof PLACES)[number];
export const TAKES: Record<Place, string> = { y: "a number", x: "a date, a number or text", group: "text, such as a machine", split: "one chart per value" };
export const KINDS = { trend: "Trend and boxes", line: "Line", scatter: "Scatter", histogram: "Histogram", bar: "Bars", control: "Control chart" } as const;
export type Kind = keyof typeof KINDS;
export const ORDER: readonly Kind[] = ["trend", "line", "scatter", "histogram", "bar", "control"];

export interface Column { name: string; kind: "number" | "time" | "words"; low: string; high: string; different: number; no: Partial<Record<Place, string>>; first: readonly Place[] }
export interface Columns { rows: number; columns: readonly Column[]; kinds: Partial<Record<Kind, string>> }
/** All that the person chose, so undo puts all of it back. kind, per and by (the step of a date that splits) are empty until they choose: then what fits best is drawn. sort: "own" for the column's order. */
export interface State { at: Partial<Record<Place, string>>; kind: string; per: string; by: string; sort: string; dots: boolean; where: readonly unknown[];
  /** The chart came without its date on x: that draws the course alone, until the person puts something else on x. */
  course: boolean }
/** What mentat answers to a state. */
export interface Built extends Its { kind?: Kind | null; kinds?: Partial<Record<Kind, string>>; steps?: readonly string[]; per?: string | null; rows?: number; of?: number; what?: Chart["what"]; dropped?: boolean }

const text = (x: unknown): string => (typeof x === "string" ? x : "");
/** The places and choices of an answer's chart, so that the builder begins with what is on the screen. */
export function stateOf(c: Chart, its: Its): State {
  const w = c.what, kind = w.chart === "compare" ? "trend" : text(w.chart), at: State["at"] = {};
  const x = text(w.x) || (kind === "trend" ? its.line?.x ?? "" : "");
  for (const [p, name] of [["y", text(w.y)], ["x", x], ["group", text(w.group)], ["split", text(w.split)]] as const) if (name) at[p] = name;
  const per = c.step ?? (text(w.per) || (kind === "trend" && its.line ? its.line.per || "reading" : kind === "line" || kind === "control" ? "reading" : ""));
  return { at, kind, per, by: text(w.by), sort: text(w.sort), dots: its.dots ?? false, where: Array.isArray(w.where) ? w.where : [], course: kind === "trend" && !w.x && Boolean(x) };
}
export const same = (a: State, b: State): boolean => JSON.stringify(a) === JSON.stringify(b);
export const empty = (s: State): boolean => !PLACES.some((p) => s.at[p]);
export const held = (s: State, name: string): Place | undefined => PLACES.find((p) => s.at[p] === name);
/** Where a click puts a column: on the first free place that takes it, else on the first that does. */
export const first = (s: State, c: Column): Place | undefined => c.first.find((p) => !s.at[p]) ?? c.first[0];

/** The column on that place. One that stood there takes the place that was left, if it can. */
export function put(s: State, all: readonly Column[], name: string, p: Place): State {
  const from = held(s, name), was = s.at[p], at = { ...s.at, [p]: name };
  if (from && from !== p) { if (was && !all.find((c) => c.name === was)?.no[from]) at[from] = was; else delete at[from]; }
  return inPlaces({ ...s, at }, s);
}
/** Where a column let go over p goes. The plot belongs to group: what group can't take goes to the free axis that can. */
export function route(s: State, c: Column, p: Place): Place {
  const to = p === "group" && c.no.group && !held(s, c.name) ? c.first.find((q) => !s.at[q]) : undefined;
  return to ?? p;
}
/** What would happen on that place, or why nothing can. */
export function says(s: State, all: readonly Column[], c: Column, p: Place): { no: boolean; what: string; more: string } {
  const no = c.no[p], was = s.at[p], from = held(s, c.name);
  if (no) return { no: true, what: no, more: "" };
  if (was === c.name) return { no: false, what: `${was} stays`, more: "" };
  const what = { y: `${c.name} as y`, x: `${c.name} along x`, group: `group by ${c.name}`, split: `one chart per ${c.name}` }[p], swaps = from && was && !all.find((o) => o.name === was)?.no[from];
  return { no: false, what, more: was ? `${swaps ? "swaps with" : "in place of"} ${was}` : "" };
}
export function off(s: State, p: Place): State { const at = { ...s.at }; delete at[p]; return inPlaces({ ...s, at }, s); }
/** In one order, so that the same places are the same state. */
const inPlaces = (s: State, was: State): State => ({ ...s, course: s.course && Boolean(s.at.x) && s.at.x === was.at.x, at: Object.fromEntries(PLACES.flatMap((p) => (s.at[p] ? [[p, s.at[p]]] : []))) });

const num = (v: string): string => Number(v).toLocaleString("en", { maximumSignificantDigits: 5 }).replace("-", "\u2212");
const day = (v: string, last?: number): string => { const t = Date.parse(v.slice(0, 10)); return Number.isNaN(t) ? v : when(t, 86400e3, last); };
/** What is in a column, in a few words: its range, or how many values. */
export function inside(c: Column): string {
  if (!c.different) return "empty";
  if (c.kind === "words") return `${c.different.toLocaleString("en")} ${c.different === 1 ? "value" : "values"}`;
  if (c.low === c.high) return c.kind === "time" ? day(c.low) : num(c.low);
  if (c.kind === "number") return `${num(c.low)} to ${num(c.high)}`;
  const from = Date.parse(c.low.slice(0, 10)), one = c.low.slice(0, 4) === c.high.slice(0, 4);
  return `${day(c.low, one ? from : undefined)} to ${day(c.high, one ? from : undefined)}`;
}
/** The letters of a name that the search found, null if it lacks one of its parts. */
export function found(name: string, sought: string): ReadonlySet<number> | null {
  const low = name.toLowerCase(), on = new Set<number>();
  for (const part of sought.toLowerCase().split(/\s+/).filter(Boolean)) {
    const i = low.indexOf(part);
    if (i < 0) return null;
    for (let n = 0; n < part.length; n++) on.add(i + n);
  }
  return on;
}

const NUMBERED = /(^|[^a-z])(id|no|nr|num|index|row)$/i;  // counts something up, measures nothing
/** Up to three charts to begin with. */
export function ideas(all: readonly Column[]): { kind: Kind; says: string; at: State["at"] }[] {
  const numbers = all.filter((c) => c.kind === "number" && !c.no.y && c.different > 2 && !NUMBERED.test(c.name)), y = numbers[0]?.name, other = numbers[1]?.name;
  const group = all.find((c) => c.kind === "words" && !c.no.group && c.different > 1 && c.different <= 12)?.name, time = all.find((c) => c.kind === "time" && !c.no.x)?.name;
  if (!y) return group ? [{ kind: "bar", says: `rows by ${group}`, at: { x: group } }] : [];
  return [...(group ? [{ kind: "trend" as const, says: `${y} by ${group}`, at: { y, group } }] : []), ...(time ? [{ kind: "line" as const, says: `${y} over time`, at: { y, x: time } }] : []),
    ...(other ? [{ kind: "scatter" as const, says: `${y} against ${other}`, at: { y, x: other } }] : [{ kind: "histogram" as const, says: `how ${y} is spread`, at: { y } }])];
}
