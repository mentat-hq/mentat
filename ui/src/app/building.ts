// What the Chart Builder (Builder.tsx) knows: which column stands on which place, and how one step changes that. It draws nothing. What a column
// may do and which charts fit is mentat's word (src/mentat/chartbuild.py).
import { when } from "../chart/axis";
import type { Its } from "../chart/view";
import type { Chart, Long } from "../shared/charts";

/** The places of a chart, in the order in which they are written. */
export const PLACES = ["y", "x", "group", "split"] as const;
export type Place = (typeof PLACES)[number];
export const TAKES: Record<Place, string> = { y: "a number", x: "a date, a number or text", group: "text, such as a machine", split: "one chart per value" };
export const KINDS = { trend: "Trend and boxes", line: "Line", scatter: "Scatter", histogram: "Histogram", bar: "Bars", control: "Control chart" } as const;
export type Kind = keyof typeof KINDS;
export const ORDER: readonly Kind[] = ["trend", "line", "scatter", "histogram", "bar", "control"];

export interface Column { name: string; kind: "number" | "time" | "words"; low: string; high: string; different: number;
  /** In a long table: a parameter, which stands here like a column, or the column that names all of them. A chart takes one parameter, or one chart is drawn for each. */
  of?: "one" | "all"; no: Partial<Record<Place, string>>; first: readonly Place[] }
export interface Columns { rows: number; long?: number; columns: readonly Column[]; kinds: Partial<Record<Kind, string>> }
/** All that the person chose, so undo puts all of it back. kind, per and by (the step of a date that splits) are empty until they choose: then what fits best is drawn. sort: "own" for the column's order. */
export interface State { at: Partial<Record<Place, string>>; kind: string; per: string; by: string; sort: string; dots: boolean; where: readonly unknown[];
  /** The chart came without its date on x: that draws the course alone, until the person puts something else on x. */
  course: boolean }
/** What mentat answers to a state. */
export interface Built extends Its { kind?: Kind | null; kinds?: Partial<Record<Kind, string>>; steps?: readonly string[]; per?: string | null; rows?: number; of?: number; what?: Chart["what"]; dropped?: boolean }

const text = (x: unknown): string => (typeof x === "string" ? x : "");
/** mentat's description names the column of readings and keeps the rows of one parameter. Here the parameter stands like a column. */
function asListed(what: Chart["what"], { name, column, value }: Long): Chart["what"] {
  const { where, ...rest } = what, of = (x: unknown): unknown => (x === value ? name : x), all = Array.isArray(where) ? where : [];
  return { ...rest, y: of(rest.y), x: of(rest.x), where: name ? all.filter((w) => !(Array.isArray(w) && w[0] === column)).map((w) => (Array.isArray(w) ? [of(w[0]), ...w.slice(1)] : w)) : all };
}
/** The places and choices of an answer's chart, so that the builder begins with what is on the screen. */
export function stateOf(c: Chart, its: Its): State {
  const { long } = its, w = long ? asListed(c.what, long) : c.what, kind = w.chart === "compare" ? "trend" : text(w.chart), at: State["at"] = {}, { line } = its.split?.tiles[0] ?? its;
  const x = text(w.x) || (kind === "trend" ? line?.x ?? "" : "");
  for (const [p, name] of [["y", text(w.y)], ["x", x], ["group", text(w.group)], ["split", text(w.split)]] as const) if (name) at[p] = name;
  const per = c.step ?? (text(w.per) || (kind === "trend" && line ? line.per || "reading" : kind === "line" || kind === "control" ? "reading" : ""));
  return { at, kind, per, by: text(w.by), sort: text(w.sort), dots: its.dots ?? false, where: Array.isArray(w.where) ? w.where : [], course: kind === "trend" && !w.x && Boolean(x) };
}
/** The chart that mentat made of a sentence, after `s`, whose kind is the one that is drawn: what it says nothing about stays as the person had it, such as the step of a date that is still on x. */
export function told(s: State, what: Chart["what"], long?: Long): State {
  const next = stateOf({ path: "", what, head: "" }, { ...(long && { long }) }), course = s.course && next.kind === "trend" && Boolean(s.at.x) && (!next.at.x || next.at.x === s.at.x) && ![next.at.y, next.at.group, next.at.split].includes(s.at.x);
  if (course) next.at.x = s.at.x;
  const x = next.at.x === s.at.x && next.kind === s.kind, split = next.at.split === s.at.split;
  return { ...next, at: Object.fromEntries(PLACES.flatMap((p) => (next.at[p] ? [[p, next.at[p]]] : []))), course, dots: s.dots, per: text(what.per) || (x ? s.per : ""), by: text(what.by) || (split ? s.by : ""), sort: text(what.sort) || (split ? s.sort : "") };
}
export const same = (a: State, b: State): boolean => JSON.stringify(a) === JSON.stringify(b);
export const empty = (s: State): boolean => !PLACES.some((p) => s.at[p]);
export const held = (s: State, name: string): Place | undefined => PLACES.find((p) => s.at[p] === name);
const isOf = (all: readonly Column[], name: string | undefined): boolean => Boolean(name && all.find((c) => c.name === name)?.of);
/** Where the parameter of the chart stands, or the column of all of them. */
const param = (s: State, all: readonly Column[]): Place | undefined => PLACES.find((p) => isOf(all, s.at[p]));
const instead = (s: State, c: Column, all: readonly Column[]): Place | undefined => (c.of === "one" ? [param(s, all)].find((p) => p && !c.no[p]) : undefined);
/** Where a click puts a column: on the first free place that takes it, else on the first that does. A parameter takes the place of the one before it. */
export const first = (s: State, c: Column, all: readonly Column[]): Place | undefined => instead(s, c, all) ?? c.first.find((p) => !s.at[p]) ?? c.first[0];

/** The column on that place. One that stood there takes the place that was left, if it can. */
export function put(s: State, all: readonly Column[], name: string, p: Place): State {
  const from = held(s, name), was = s.at[p], at = { ...s.at, [p]: name };
  if (from && from !== p) { if (was && !all.find((c) => c.name === was)?.no[from]) at[from] = was; else delete at[from]; }
  if (isOf(all, name)) for (const q of PLACES) if (q !== p && isOf(all, at[q])) delete at[q];
  return inPlaces({ ...s, at }, s, all);
}
/** Where a column let go over p goes. The plot belongs to group: what group can't take goes to the free axis that can. */
export function route(s: State, c: Column, p: Place, all: readonly Column[]): Place {
  const to = p === "group" && c.no.group && !held(s, c.name) ? instead(s, c, all) ?? c.first.find((q) => !s.at[q]) : undefined;
  return to ?? p;
}
/** What would happen on that place, or why nothing can. */
export function says(s: State, all: readonly Column[], c: Column, p: Place): { no: boolean; what: string; more: string } {
  const no = c.no[p], from = held(s, c.name), other = c.of ? param(s, all) : undefined, goes = other && other !== p && s.at[other] !== c.name ? s.at[other] : undefined, was = s.at[p] ?? goes;
  if (no) return { no: true, what: no, more: "" };
  if (was === c.name) return { no: false, what: `${was} stays`, more: "" };
  const what = { y: `${c.name} as y`, x: `${c.name} along x`, group: `group by ${c.name}`, split: `one chart per ${c.name}` }[p], swaps = from && was && !all.find((o) => o.name === was)?.no[from];
  return { no: false, what, more: was ? `${swaps ? "swaps with" : "in place of"} ${was}${goes && goes !== was ? ` and ${goes}` : ""}` : "" };
}
export function off(s: State, p: Place, all: readonly Column[]): State { const at = { ...s.at }; delete at[p]; return inPlaces({ ...s, at }, s, all); }
/** In one order, so that the same places are the same state. The filter on a parameter goes with it. */
const inPlaces = (s: State, was: State, all: readonly Column[]): State => ({ ...s, where: s.where.filter((w) => !Array.isArray(w) || !isOf(all, String(w[0])) || PLACES.some((p) => s.at[p] === w[0])), course: s.course && Boolean(s.at.x) && s.at.x === was.at.x, at: Object.fromEntries(PLACES.flatMap((p) => (s.at[p] ? [[p, s.at[p]]] : []))) });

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
  const numbers = all.filter((c) => c.kind === "number" && !c.no.y && c.different > 2 && !NUMBERED.test(c.name)), y = numbers[0]?.name, other = numbers.find((c) => c.name !== y && !(c.of && numbers[0]?.of))?.name;
  const group = all.find((c) => c.kind === "words" && !c.of && !c.no.group && c.different > 1 && c.different <= 12)?.name, time = all.find((c) => c.kind === "time" && !c.no.x)?.name;
  if (!y) return group ? [{ kind: "bar", says: `rows by ${group}`, at: { x: group } }] : [];
  return [...(group ? [{ kind: "trend" as const, says: `${y} by ${group}`, at: { y, group } }] : []), ...(time ? [{ kind: "line" as const, says: `${y} over time`, at: { y, x: time } }] : []),
    ...(other ? [{ kind: "scatter" as const, says: `${y} against ${other}`, at: { y, x: other } }] : [{ kind: "histogram" as const, says: `how ${y} is spread`, at: { y } }])];
}
