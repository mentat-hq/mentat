// What FileText.tsx draws: a change as numbered lines.
import type { Bit } from "../shared/linediff";
import { colours, langOf, part } from "./filecode";
import type { Piece, Span } from "./filecode";
import { drawn } from "../shared/filediff";
import type { DiffRow, DrawnRow } from "../shared/filediff";

/** A stretch of an edited line, or where old spaces are gone (from = to). */
export interface Part { as: Bit["as"]; from: number; to: number }
export interface Line { kind: DrawnRow["kind"] | ""; old: number; now: number; text: string; pieces: Piece[]; words: readonly Span[]; parts: readonly Part[] }
export interface Sheet {
  texts: readonly string[];  // as drawn: an edited line has its old pieces in it
  wide: number; digits: number;  // of the longest line and the biggest number, in characters
  line(i: number): Line;
  changed(i: number): readonly Span[];  // the pieces of a line that are only in the old or the new one
  row(line: number): number;  // where a line of the file stands, or the next one that is there
  copy(): string;  // all of it, an edited line as it is now
  find(what: RegExp, most: number): Hit[];
}
export interface Hit { row: number; span: Span }

/** Columns that a line takes, in a font where every letter is as wide: a tab is 4, a Chinese character or a picture 2. */
export const columns = (s: string): number => (/[\t\u1100-\uffff]/.test(s) ? [...s].reduce((n, c) => n + (c === "\t" ? 4 : c >= "\u1100" ? 2 : 1), 0) : s.length);
export const widest = (all: readonly string[]): number => all.reduce((n, l) => (l.length * 4 <= n ? n : Math.max(n, columns(l))), 0);

/** One side of an edited line, and where each of its letters is drawn. */
function sideOf(bits: readonly Bit[], not: "old" | "now"): { text: string; at: number[] } {
  const at: number[] = [];
  let text = "", n = 0;
  for (const b of bits) {
    if (b.as === "cut") continue;
    if (b.as !== not) { text += b.text; for (let k = 0; k < b.text.length; k++) at.push(n + k); }
    n += b.text.length;
  }
  return { text, at };
}
function partsOf(bits: readonly Bit[]): Part[] {
  let at = 0;
  return bits.map((b) => { const from = at; if (b.as !== "cut") at += b.text.length; return { as: b.as, from, to: at }; });
}

export function diffSheet(all: readonly DiffRow[], path: string): Sheet {
  const rows = drawn(all);
  // Each side is coloured by itself: a comment that begins in a removed line isn't open in the new text.
  const side = (not: "add" | "del") => {
    const its: string[] = [], at = new Map<DrawnRow, number>(), fresh = new Set<number>();
    for (const r of rows) if (r.kind === "gap") fresh.add(its.length); else if (r.kind !== not) { at.set(r, its.length); its.push(r.kind === "edit" ? sideOf(r.bits, not === "add" ? "now" : "old").text : r.text); }
    const look = colours(its, langOf(path), fresh);
    return (r: DrawnRow): Piece[] => look(at.get(r) ?? 0);
  };
  const old = side("add"), now = side("del"), last = all.at(-1);
  const pieces = (r: DrawnRow): Piece[] => {
    if (r.kind === "gap") return [[r.text, "c"]];
    if (r.kind !== "edit") return r.kind === "del" ? old(r) : now(r);
    const was = old(r), is = now(r);
    let i = 0, j = 0;
    return r.bits.flatMap((b): Piece[] => {
      const n = b.text.length;
      if (b.as === "cut") return [];
      if (b.as !== "now") i += n;
      if (b.as === "old") return part(was, i - n, i);
      j += n;
      return part(is, j - n, j);
    });
  };
  const texts = rows.map((r) => r.text), none = { kind: "" as const, old: 0, now: 0, text: "", pieces: [], words: [], parts: [] };
  return { texts, wide: widest(texts) + (rows.some((r) => r.kind === "edit") ? 5 : 0),  // and the gaps in an edited line (files.css)
    digits: Math.max(3, String(Math.max(last?.old ?? 0, last?.now ?? 0)).length),
    line: (i) => { const r = rows[i]; return r ? { ...r, pieces: pieces(r), words: r.kind === "edit" ? [] : r.words ?? [], parts: r.kind === "edit" ? partsOf(r.bits) : [] } : none; },
    changed: (i) => { const r = rows[i]; return r?.kind === "edit" ? partsOf(r.bits).flatMap((b): Span[] => (b.as === "old" || b.as === "now" ? [[b.from, b.to]] : [])) : r?.words ?? []; },
    row: (line) => { const i = rows.findIndex((r) => r.now >= line && r.kind !== "gap"); return i < 0 ? Math.max(0, rows.length - 1) : i; },
    copy: () => rows.map((r) => (r.kind === "edit" ? sideOf(r.bits, "old").text : r.text) + "\n").join(""),
    find: (what, most) => {
      const out: Hit[] = [];
      for (const [row, r] of rows.entries()) {
        // An edited line is looked through as it is and as it was: what is drawn has both words in a row.
        const its = r.kind === "edit" ? [sideOf(r.bits, "old"), sideOf(r.bits, "now")] : [{ text: r.text, at: null }], here = new Map<string, Span>();
        for (const { text, at } of its) for (const m of text.matchAll(what)) {
          const a = m.index, b = a + m[0].length, span: Span = at ? [at[a] ?? 0, (at[b - 1] ?? 0) + 1] : [a, b];
          here.set(String(span), span);
        }
        for (const span of [...here.values()].sort((a, b) => a[0] - b[0])) { if (out.length >= most) return out; out.push({ row, span }); }
      }
      return out;
    } };
}

/** Where line i of the old sheet is in the new one: text that came or went over it moves it. */
export function moved(was: Sheet, is: Sheet, i: number): number {
  const a = was.texts, b = is.texts;
  let top = 0, end = 0;
  while (top < a.length && top < b.length && a[top] === b[top]) top++;
  if (i < top) return i;
  while (end < a.length - top && end < b.length - top && a[a.length - 1 - end] === b[b.length - 1 - end]) end++;
  return a.length - i <= end ? i + b.length - a.length : Math.min(i, Math.max(0, b.length - 1));
}
