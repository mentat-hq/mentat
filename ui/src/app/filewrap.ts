// Which rows of a change take more than one line: only those with a changed word past the right edge.
import { LONG } from "./filecode";
import { columns, widest } from "./filesheet";
import type { Sheet } from "./filesheet";
import type { Span } from "./filecode";

const MOST = 4;  // lines of a row; one that needs more stays one line
const SPARE = 5;  // columns kept free for the gaps in an edited line (files.css)
const LEAST = 30;  // columns of a view that is worth wrapping in

export interface Flow {
  fit: number;  // columns that it was made for
  breaks: ReadonlyMap<number, readonly number[]>;  // by row: where its later lines begin, in letters
  tops: readonly number[];  // the line at which each row begins, and one more for the end
  wide: number;  // of the longest line, in columns
}

const indent = (text: string): string => /^\s*/.exec(text)?.[0] ?? "";
/** How far a wrapped row's later lines stand in: a bit more than its first, unless that takes half the view. */
export const inset = (text: string, fit: number): number => { const n = columns(indent(text)) + 2; return n * 2 <= fit ? n : Math.min(n, 16); };

/** The letter up to which a line from `from` has room for `room` columns. */
function reach(text: string, from: number, room: number): number {
  let n = 0, i = from;
  for (const c of text.slice(from, from + room)) { n += columns(c); if (n > room) break; i += c.length; }
  return i;
}
/** Where the later lines of a line with these changed pieces begin, or null when it stays one line. What follows the last piece runs on past the edge, as in any other row. */
export function breaksOf(text: string, edits: readonly Span[], fit: number): number[] | null {
  const end = edits.at(-1)?.[1] ?? 0;
  if (!end || fit < LEAST || text.length > LONG || columns(text.slice(0, end)) + SPARE <= fit) return null;
  const out: number[] = [], begin = indent(text).length, later = fit - SPARE - inset(text, fit);
  // What had better stay in one piece: an old piece with the new one that replaces it, then each by itself.
  const whole = [...edits.flatMap(([a, b], i): Span[] => (edits[i + 1]?.[0] === b ? [[a, edits[i + 1]?.[1] ?? b]] : [])), ...edits];
  for (let from = 0, room = fit - SPARE; ; room = later) {
    let to = reach(text, from, room);
    if (to >= end) return out;
    if (out.length === MOST - 1) return null;
    const space = text.lastIndexOf(" ", to - 1) + 1;
    if (space > Math.max(begin, from + (to - from) / 2)) to = space;
    to = whole.find(([a, b]) => a > Math.max(begin, from) && a < to && b > to && columns(text.slice(a, b)) <= later)?.[0] ?? to;
    out.push(to); from = to;
  }
}
/** fit: columns beside the numbers, 0 while that isn't known. */
export function flow(sheet: Sheet, fit: number): Flow {
  const breaks = new Map<number, readonly number[]>(), tops = [0];
  let wide = 0;
  sheet.texts.forEach((text, i) => {
    const its = text.length + SPARE > fit || /[^ -~]/.test(text) ? breaksOf(text, sheet.changed(i), fit) : null;
    if (its) { breaks.set(i, its); wide = Math.max(wide, inset(text, fit) + columns(text.slice(its.at(-1)))); }
    tops.push((tops[i] ?? 0) + 1 + (its?.length ?? 0));
  });
  return { fit, breaks, tops, wide: breaks.size ? Math.max(wide, widest(sheet.texts.filter((_, i) => !breaks.has(i)))) + SPARE : sheet.wide };
}
/** Where this letter of a row is drawn, in columns from the start of its line. */
export function across(f: Flow, row: number, text: string, at: number): number {
  const from = f.breaks.get(row)?.filter((b) => b <= at).at(-1) ?? 0;
  return at - from + (from ? inset(text, f.fit) : 0);
}
/** The row that has this line of the view. */
export function rowAt(f: Flow, line: number): number {
  let a = 0, b = f.tops.length - 1;
  while (b - a > 1) { const m = (a + b) >> 1; if ((f.tops[m] ?? 0) <= line) a = m; else b = m; }
  return a;
}
