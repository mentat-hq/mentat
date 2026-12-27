// One file's unified diff as rows, and the rows to draw: a small edit is one of them, an old line and its new self stand together.
import { pairs } from "../shared/linediff";
import type { Bit } from "../shared/linediff";
import type { Span } from "./filecode";

/** A changed file, as mentat lists it. */
export interface Change { path: string; state: "new" | "edited" | "deleted" | "renamed"; added: number; removed: number }

export interface DiffRow { kind: "add" | "del" | "same" | "gap"; old: number; now: number; text: string }
/** words: what changed in a line that stays two. bits: what an edited line is made of, its text is all of them that are drawn. */
export type DrawnRow = (DiffRow & { words?: readonly Span[] }) | { kind: "edit"; old: number; now: number; text: string; bits: readonly Bit[] };

export function parseDiff(diff: string): DiffRow[] {
  const rows: DiffRow[] = [], lines = diff.split(/\r?\n/);
  if (lines.at(-1) === "") lines.pop();
  let old = 1, now = 1;
  const plain = !lines.some((l) => l.startsWith("@@"));  // some cards have only the lines
  let inside = plain;
  for (const line of lines) {
    const hunk = /^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)/.exec(line);
    if (hunk) {
      // A side without lines names the line before it.
      old = Number(hunk[1]) + (hunk[2] === "0" ? 1 : 0); now = Number(hunk[3]) + (hunk[4] === "0" ? 1 : 0);
      if (rows.length) rows.push({ kind: "gap", old: 0, now, text: hunk[5] ?? "" });
      inside = true;
      continue;
    }
    if (!inside || line.startsWith("\\") || (plain && !rows.length && /^(--- |\+\+\+ |diff |index )/.test(line))) continue;  // "\ No newline at end of file"
    const text = line.slice(1);
    if (line[0] === "-") rows.push({ kind: "del", old: old++, now, text });
    else if (line[0] === "+") rows.push({ kind: "add", old, now: now++, text });
    else rows.push({ kind: "same", old: old++, now: now++, text });
  }
  return rows;
}

/** The rows to draw. Lines without an old or new self keep their place around those that have one. */
export function drawn(rows: readonly DiffRow[]): DrawnRow[] {
  const out: DrawnRow[] = [], spent = { work: 0 };
  let gone: DiffRow[] = [], come: DiffRow[] = [];
  const put = (): void => {
    let i = 0, j = 0;
    const first = gone[0]?.now ?? 0;  // the new line that stands where the old ones were
    const upTo = (a: number, b: number): void => { out.push(...gone.slice(i, a).map((r) => ({ ...r, now: first + j })), ...come.slice(j, b)); i = a; j = b; };
    for (const p of pairs(gone.map((r) => r.text), come.map((r) => r.text), spent)) {
      upTo(p.gone, p.come);
      const old = gone[i++]?.old ?? 0, now = first + j, text = come[j++]?.text ?? "";
      if (p.bits) out.push({ kind: "edit", old, now, text: p.bits.map((b) => (b.as === "cut" ? "" : b.text)).join(""), bits: p.bits });
      else out.push({ kind: "del", old, now, text: gone[p.gone]?.text ?? "", words: p.old }, { kind: "add", old, now, text, words: p.now });
    }
    upTo(gone.length, come.length);
    gone = []; come = [];
  };
  for (const r of rows) {
    if (r.kind === "del") { if (come.length) put(); gone.push(r); } else if (r.kind === "add") come.push(r); else { put(); out.push(r); }
  }
  put();
  return out;
}
