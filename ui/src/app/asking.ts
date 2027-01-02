// What a saved analysis wants of its databases before anything is read: which rows, by any column of a query. QueryPage.tsx draws it, and
// mentat puts it into the query (src/mentat/erg/pick.py).
import type { Sign } from "./analyses";
import { days, figure } from "./filtering";
import { valuesOf } from "./listed";

/** name: as the query calls it. as: as mentat wants it in a filter. needed: the file uses it. values: when a run read it without a filter on it, and all that there were. */
export interface Col { name: string; kind: "category" | "number" | "time"; as: string; needed: boolean; values: readonly [at: number, all: readonly string[]] | null }
export type Query = Sign["sql"][number];
/** values: for a text, "" is an empty cell. from, to: both belong to it. last: so many days up to today. */
export interface Filter { table: string; as: string; name: string; kind: Col["kind"]; not: boolean; values: readonly string[]; from: string; to: string; last: string }

export const noFilter = (table: string, c: Col): Filter => ({ table, as: c.as, name: c.name, kind: c.kind, not: false, values: [], from: "", to: "", last: "" });
const lastOf = (f: Filter): number => (/^\d{1,4}$/.test(f.last.trim()) ? Number(f.last) : 0);
/** Whether it leaves any row out. */
export const filters = (f: Filter): boolean => (f.kind === "category" ? f.values.length > 0 : Boolean(f.from.trim() || f.to.trim() || lastOf(f)));
/** As mentat takes them, by table. */
export function picksOf(all: readonly Filter[]): Record<string, unknown[]> {
  const out: Record<string, unknown[]> = {};
  for (const f of all.filter(filters)) (out[f.table] ??= []).push(...(f.kind === "category" ? [[f.as, f.not ? "not in" : "in", f.values]]
    : lastOf(f) ? [[f.as, ">=", `today-${lastOf(f) - 1}d`]] : [...(f.from.trim() ? [[f.as, ">=", f.from.trim()]] : []), ...(f.to.trim() ? [[f.as, "<=", f.to.trim()]] : [])]));
  return out;
}
/** "L0102 and 36 more", "ETCH-03, ETCH-04" */
export const some = (list: readonly string[]): string => { const [first = "", ...more] = list.map((v) => v || "(empty)"); return more.length > 1 ? `${first} and ${more.length.toLocaleString("en")} more` : [first, ...more].join(", "); };
/** What it says beside its column, in the SQL and in its box. */
export function words(f: Filter): string {
  if (!filters(f)) return "";
  if (f.kind === "category") return (f.not ? "not " : "") + some(f.values);
  const n = lastOf(f), [from, to] = [f.from.trim(), f.to.trim()];
  if (n) return `last ${n} ${n === 1 ? "day" : "days"}`;
  return f.kind === "time" ? days([from, to], String(new Date().getFullYear())) : !from ? `up to ${figure(to)}` : !to ? `from ${figure(from)}` : `${figure(from)} to ${figure(to)}`;
}
/** A piece of the SQL: its text, or the key of what a chip there opens. */
export interface Piece { text: string; key?: string }
export const keyOf = (table: string, as: string): string => `${table}/${as}`;
/** What mentat puts below the author's lines for these filters, a line each. */
export function added(all: readonly Filter[], whole: string): Piece[][] {
  return all.filter(filters).map((f, i) => {
    const c = `${whole ? "" : "q."}${f.name}`, chip: Piece = { text: `${f.name}: ${words(f)}`, key: keyOf(f.table, f.as) }, start = whole ? "" : i ? "  AND " : ") q WHERE ";
    if (whole) return [{ text: "then mentat keeps " }, chip];
    if (f.kind === "category") return [{ text: `${start}${c} ${f.not ? "NOT IN" : "IN"} (` }, chip, { text: ")" }];
    return [{ text: `${start}${c} ${f.to.trim() && !lastOf(f) ? (f.from.trim() ? "BETWEEN" : "<=") : ">="} ` }, chip];
  });
}
/** The author's line, with a chip in place of each {name} that the file asks for. */
export function pieces(line: string, says: (name: string) => string | undefined): Piece[] {
  return line.split(/(\{[a-z][a-z0-9_]*\})/).filter(Boolean).map((text) => { const name = text.startsWith("{") ? text.slice(1, -1) : "", said = name && says(name); return said ? { text: said, key: name } : { text }; });
}
/** Another filter on that column, or none: its place among the others stays. */
export function changed(all: readonly Filter[], next: Filter): Filter[] {
  const same = (f: Filter): boolean => f.table === next.table && f.as === next.as;
  return all.some(same) ? all.map((f) => (same(f) ? next : f)) : [...all, next];
}
/** A list that one box can hold as text: no empty cell, and no comma inside of a value. */
export const plain = (f: Filter): boolean => f.kind === "category" && !f.not && f.values.every((v) => valuesOf(v).join() === v && v !== "");
