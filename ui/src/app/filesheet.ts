// What FileText.tsx draws: a file or a change as numbered lines.
import { colours, langOf } from "./filecode";
import type { Piece, Span } from "./filecode";
import type { DiffRow } from "./filediff";

export interface Line { kind: DiffRow["kind"] | ""; old: number; now: number; text: string; pieces: Piece[]; words: readonly Span[] }
export interface Sheet {
  diff: boolean; texts: readonly string[];
  wide: number; digits: number;  // of the longest line and the biggest number, in characters
  line(i: number): Line;
  row(line: number): number;  // where a line of the file stands, or the next one that is there
}

/** Columns that a line takes, in a font where every letter is as wide: a tab is 4, a Chinese character or a picture 2. */
const columns = (s: string): number => (/[\t\u1100-\uffff]/.test(s) ? [...s].reduce((n, c) => n + (c === "\t" ? 4 : c >= "\u1100" ? 2 : 1), 0) : s.length);
const widest = (all: readonly string[]): number => all.reduce((n, l) => (l.length * 4 <= n ? n : Math.max(n, columns(l))), 0);

export function fileSheet(text: string, path: string): Sheet {
  const texts = text.split(/\r?\n/);
  if (texts.at(-1) === "") texts.pop();
  const look = colours(texts, langOf(path));
  return { diff: false, texts, wide: widest(texts), digits: Math.max(3, String(texts.length).length),
    line: (i) => ({ kind: "", old: 0, now: i + 1, text: texts[i] ?? "", pieces: look(i), words: [] }),
    row: (line) => Math.min(Math.max(line, 1), texts.length) - 1 };
}

export function diffSheet(rows: readonly DiffRow[], path: string): Sheet {
  // Each side is coloured by itself: a comment that begins in a removed line isn't open in the new text.
  const side = (not: "add" | "del") => {
    const its: string[] = [], at = new Map<DiffRow, number>(), fresh = new Set<number>();
    for (const r of rows) if (r.kind === "gap") fresh.add(its.length); else if (r.kind !== not) { at.set(r, its.length); its.push(r.text); }
    return { at, look: colours(its, langOf(path), fresh) };
  };
  const old = side("add"), now = side("del"), last = rows.at(-1);
  const pieces = (r: DiffRow): Piece[] => {
    if (r.kind === "gap") return [[r.text, "c"]];
    const its = r.kind === "del" ? old : now;
    return its.look(its.at.get(r) ?? 0);
  };
  const texts = rows.map((r) => r.text);
  return { diff: true, texts, wide: widest(texts), digits: Math.max(3, String(Math.max(last?.old ?? 0, last?.now ?? 0)).length),
    line: (i) => { const r = rows[i]; return r ? { ...r, pieces: pieces(r), words: r.words() } : { kind: "", old: 0, now: 0, text: "", pieces: [], words: [] }; },
    row: (line) => { const i = rows.findIndex((r) => r.now >= line && r.kind !== "gap"); return i < 0 ? Math.max(0, rows.length - 1) : i; } };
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
