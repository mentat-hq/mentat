// One file's unified diff as rows to draw, with the words that changed in lines that have a new self.
import type { Span } from "./filecode";

/** A changed file, as mentat lists it. */
export interface Change { path: string; state: "new" | "edited" | "deleted" | "renamed"; added: number; removed: number }

export interface DiffRow { kind: "add" | "del" | "same" | "gap"; old: number; now: number; text: string; words: () => readonly Span[] }

const WORDS = 200, AHEAD = 6, RUN = 100;  // words compared on each side, new lines looked through for an old one's new self, lines of one change
const NONE = (): readonly Span[] => [];

export function parseDiff(diff: string): DiffRow[] {
  const rows: DiffRow[] = [], lines = diff.split(/\r?\n/);
  if (lines.at(-1) === "") lines.pop();
  let old = 1, now = 1;
  const plain = !lines.some((l) => l.startsWith("@@"));  // some cards have only the lines
  let inside = plain;
  let gone: DiffRow[] = [], come: DiffRow[] = [];
  const pair = (): void => { if (gone.length && come.length) pairUp(gone, come); gone = []; come = []; };
  for (const line of lines) {
    const hunk = /^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)/.exec(line);
    if (hunk) {
      pair();
      // A side without lines names the line before it.
      old = Number(hunk[1]) + (hunk[2] === "0" ? 1 : 0); now = Number(hunk[3]) + (hunk[4] === "0" ? 1 : 0);
      if (rows.length) rows.push({ kind: "gap", old: 0, now, text: hunk[5] ?? "", words: NONE });
      inside = true;
      continue;
    }
    if (!inside || line.startsWith("\\") || (plain && !rows.length && /^(--- |\+\+\+ |diff |index )/.test(line))) continue;  // "\ No newline at end of file"
    const text = line.slice(1);
    if (line[0] === "-") { if (come.length) pair(); const r: DiffRow = { kind: "del", old: old++, now, text, words: NONE }; gone.push(r); rows.push(r); }
    else if (line[0] === "+") { const r: DiffRow = { kind: "add", old, now: now++, text, words: NONE }; come.push(r); rows.push(r); }
    else { pair(); rows.push({ kind: "same", old: old++, now: now++, text, words: NONE }); }
  }
  pair();
  return rows;
}

/** Old lines and the new ones after them: each old line's new self is the one most like it among the next few. Worked out when first drawn. */
function pairUp(gone: DiffRow[], come: DiffRow[]): void {
  if (gone.length > RUN || come.length > RUN) return;
  let done = false;
  const spans = new Map<DiffRow, readonly Span[]>();
  const work = (): void => {
    done = true;
    let j = 0;
    for (const g of gone) {
      let hit = -1, best: Alike | null = null;
      for (let k = j; k < Math.min(come.length, j + AHEAD); k++) {
        const got = compare(g.text, come[k]?.text ?? "");
        if (got && got.share > (best?.share ?? 0)) { best = got; hit = k; }
      }
      const c = come[hit];
      if (!best || !c) continue;
      spans.set(g, best.old); spans.set(c, best.now);
      j = hit + 1;
    }
  };
  for (const r of [...gone, ...come]) r.words = () => { if (!done) work(); return spans.get(r) ?? []; };
}

const split = (s: string): string[] => s.match(/[\p{L}\p{M}\p{N}_]+|\s+|[^\p{L}\p{M}\p{N}_\s]/gu) ?? [];
const letters = (s: string): number => s.replace(/[^\p{L}\p{M}\p{N}_]/gu, "").length;

interface Alike { old: Span[]; now: Span[]; share: number }
/** What differs between two lines, and how much they share; null when that is too little to mark words. As in worddiff.js. */
function compare(old: string, now: string): Alike | null {
  const a = split(old), b = split(now);
  let top = 0, end = 0;
  while (top < a.length && top < b.length && a[top] === b[top]) top++;
  while (end < a.length - top && end < b.length - top && a[a.length - 1 - end] === b[b.length - 1 - end]) end++;
  const x = a.slice(top, a.length - end), y = b.slice(top, b.length - end);
  if (x.length > WORDS || y.length > WORDS) return null;
  const sameX = x.map(() => false), sameY = y.map(() => false);
  const best = Array.from({ length: x.length + 1 }, () => new Uint16Array(y.length + 1));  // the longest common run of words, in order
  const at = (i: number, j: number): number => best[i]?.[j] ?? 0;
  for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) { const row = best[i]; if (row) row[j] = x[i] === y[j] ? at(i + 1, j + 1) + 1 : Math.max(at(i + 1, j), at(i, j + 1)); }
  for (let i = 0, j = 0; i < x.length && j < y.length;) {
    if (x[i] === y[j]) { sameX[i++] = true; sameY[j++] = true; } else if (at(i + 1, j) >= at(i, j + 1)) i++; else j++;
  }
  const kept = [...a.slice(0, top), ...x.filter((_, i) => sameX[i]), ...a.slice(a.length - end)].reduce((n, w) => n + letters(w), 0);
  const small = Math.min(letters(old), letters(now));
  if (!small || kept * 5 < small * 2) return null;
  return { old: changed(a, top, sameX), now: changed(b, top, sameY), share: kept / Math.max(letters(old), letters(now)) };
}
/** Where the changed words are. A lone space or sign between two of them goes with them. */
function changed(all: string[], top: number, same: boolean[]): Span[] {
  const isNew = (i: number): boolean => i >= top && i < top + same.length && !same[i - top];
  const out: Span[] = [];
  let at = 0;
  all.forEach((w, i) => {
    const on = isNew(i) || (isNew(i - 1) && isNew(i + 1) && w.length < 3 && !/[\p{L}\p{N}_]/u.test(w)), last = out.at(-1);
    if (on && last && last[1] === at) last[1] = at + w.length; else if (on) out.push([at, at + w.length]);
    at += w.length;
  });
  return out;
}
