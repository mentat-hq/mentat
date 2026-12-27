// One file's unified diff as rows to draw, with the words that changed in lines that have a new self.
import { pairs } from "../shared/linediff";
import type { Span } from "./filecode";

/** A changed file, as mentat lists it. */
export interface Change { path: string; state: "new" | "edited" | "deleted" | "renamed"; added: number; removed: number }

export interface DiffRow { kind: "add" | "del" | "same" | "gap"; old: number; now: number; text: string; words: readonly Span[] }

export function parseDiff(diff: string): DiffRow[] {
  const rows: DiffRow[] = [], lines = diff.split(/\r?\n/);
  if (lines.at(-1) === "") lines.pop();
  let old = 1, now = 1;
  const plain = !lines.some((l) => l.startsWith("@@"));  // some cards have only the lines
  let inside = plain;
  let gone: DiffRow[] = [], come: DiffRow[] = [];
  const spent = { work: 0 };
  const pair = (): void => {
    for (const p of pairs(gone.map((r) => r.text), come.map((r) => r.text), spent)) {
      const old = gone[p.gone], its = come[p.come];
      if (old && its) { old.words = p.old; its.words = p.now; }
    }
    gone = []; come = [];
  };
  for (const line of lines) {
    const hunk = /^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)/.exec(line);
    if (hunk) {
      pair();
      // A side without lines names the line before it.
      old = Number(hunk[1]) + (hunk[2] === "0" ? 1 : 0); now = Number(hunk[3]) + (hunk[4] === "0" ? 1 : 0);
      if (rows.length) rows.push({ kind: "gap", old: 0, now, text: hunk[5] ?? "", words: [] });
      inside = true;
      continue;
    }
    if (!inside || line.startsWith("\\") || (plain && !rows.length && /^(--- |\+\+\+ |diff |index )/.test(line))) continue;  // "\ No newline at end of file"
    const text = line.slice(1);
    if (line[0] === "-") { if (come.length) pair(); const r: DiffRow = { kind: "del", old: old++, now, text, words: [] }; gone.push(r); rows.push(r); }
    else if (line[0] === "+") { const r: DiffRow = { kind: "add", old, now: now++, text, words: [] }; come.push(r); rows.push(r); }
    else { pair(); rows.push({ kind: "same", old: old++, now: now++, text, words: [] }); }
  }
  pair();
  return rows;
}
