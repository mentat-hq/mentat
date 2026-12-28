// The commands in the terminal, from the marks that the shell sends around each (OSC 133, src/mentat/terminal.py): the line
// beside one of them, going from one to the next, and the text of its output.
import type { IBufferLine, IMarker, Terminal } from "@xterm/xterm";

/** Where one is drawn, in px from the top of the screen. copies: it has output. */
export interface Mark { top: number; height: number; copies: boolean }
interface Run { from: IMarker; out: IMarker; end?: IMarker; cells: number }  // from: its prompt. end: the row after its output, or with cells the start of a last line of that many, without an end: the next prompt goes on there

interface Its { screen: () => HTMLElement | null; show: (mark: Mark | null) => void; busy: () => boolean }  // busy: no line for the mouse
const MOST = 500;  // commands kept: xterm moves the marks of each with every line that scrolls away
const REST = 300;  // ms that the mouse stays on a command before its line shows
// Signs that aren't text, those that turn its direction around, and those that nobody sees. Joiners of emoji and of letters stay.
const HIDDEN = /[\x00-\x08\x0b-\x1f\x7f-\x9f\u061c\u200b\u200e\u200f\u202a-\u202e\u2060\u2066-\u2069\u{e0000}-\u{e007f}]/gu;

export class Runs {
  private all: Run[] = [];
  private prompt: IMarker | undefined;
  private now: Run | null = null;  // the one with the line
  private byKey = false;
  private rest = 0;
  private mouse = -1;  // the row of the screen it is on
  private told = "null";

  private readonly term: Terminal;
  private readonly its: Its;

  constructor(term: Terminal, its: Its) {
    this.term = term; this.its = its;
    term.parser.registerOscHandler(133, (what) => { this.heard(what.charAt(0)); return true; });
    term.onRender(() => this.draw());
    term.onSelectionChange(() => { if (!this.byKey) this.drop(); });
  }
  /** The keyboard put the line there. */
  get chosen(): boolean { return Boolean(this.byKey && this.now); }

  private heard(sign: string): void {
    if (this.full) return;
    const last = this.all.at(-1);
    if (sign === "A") {
      if (last) this.ends(last);  // a prompt, though nothing said that the command ended
      this.prompt?.dispose();
      this.prompt = this.term.registerMarker(0);
    } else if (sign === "D" && last) this.ends(last);
    else if (sign === "C") {
      const from = this.prompt;
      this.prompt = undefined;
      if (!from || from.isDisposed) return;
      if (last?.from.line === from.line) { from.dispose(); return; }  // no shell does that: one for each row is enough
      const run: Run = { from, out: this.term.registerMarker(0), cells: 0 };
      this.all.push(run);
      if (this.all[MOST]) this.gone(this.all[0] ?? run);
      // Without its first line, or cleared: nothing of it can be shown or copied as a whole.
      for (const m of [run.from, run.out]) m.onDispose(() => this.gone(run));
    }
  }
  private gone(run: Run): void {
    if (!this.all.includes(run)) return;
    this.all = this.all.filter((r) => r !== run);
    for (const m of [run.from, run.out, run.end]) m?.dispose();
    if (this.now === run) this.drop();
  }
  /** Marks where its last line starts and how long that is: the row of the cursor is another one at another width. */
  private ends(run: Run): void {
    if (run.end) return;
    const { active } = this.term.buffer, at = active.baseY + active.cursorY;
    let y = at, cells = active.cursorX;
    if (!cells && active.getLine(y)?.isWrapped) { cells = this.sign(y - 1); if (cells) y--; }
    if (cells) while (y > run.out.line && active.getLine(y)?.isWrapped) cells += this.used(--y);
    run.end = this.term.registerMarker(y - at);
    run.cells = cells;
  }
  /** After output without an end zsh writes a % or # of its own, light on dark, and spaces up to the next row: the cells before it. */
  private sign(y: number): number {
    const line = this.term.buffer.active.getLine(y), { cols } = this.term;
    let x = cols - 1;
    while (x > 0 && !line?.getCell(x)?.getChars().trim()) x--;
    const cell = line?.getCell(x);
    return cell?.isInverse() && /^[%#]$/.test(cell.getChars()) && (x === cols - 1 || line?.getCell(x + 1)?.getChars() === " ") ? x : 0;
  }
  clear(): void { this.all = []; this.prompt = undefined; this.drop(); }
  /** true when there was a line to take away. */
  drop(): boolean {
    clearTimeout(this.rest);
    const had = Boolean(this.now);
    this.now = null; this.byKey = false;
    this.draw();
    return had;
  }

  private get full(): boolean { return this.term.buffer.active === this.term.buffer.alternate; }
  /** The last row of its output, or of its command when there is none. */
  private last(run: Run): number {
    const { active } = this.term.buffer;
    return Math.max(run.out.line - 1, !run.end ? active.baseY + active.cursorY - (active.cursorX ? 0 : 1) : run.cells ? this.tail(run.end.line, run.cells)[0] : run.end.line - 1);
  }

  /** Where a line of so many cells that starts in row y ends: its last row, and the cells there. Counted, since xterm leaves the line with the cursor as it was wrapped before. */
  private tail(y: number, cells: number): [number, number] {
    for (const { active } = this.term.buffer; active.getLine(y + 1)?.isWrapped; y++) {
      const used = this.used(y);
      if (used >= cells) break;
      cells -= used;
    }
    return [y, cells];
  }
  /** The cells of a row that goes on in the next one, without what is empty at its end. */
  private used(y: number): number {
    const line = this.term.buffer.active.getLine(y);
    let x = this.term.cols;
    for (let cell = line?.getCell(x - 1); x > 0 && (!cell || (cell.getWidth() && !cell.getChars())); cell = line?.getCell(x - 1)) x--;
    return x;
  }

  // ---- the mouse ----
  /** y: from the top of the page, or null when it left. */
  over(y: number | null, atOnce = false): void {
    const at = this.its.screen()?.getBoundingClientRect();
    this.mouse = y === null || !at?.height || y < at.top || y >= at.bottom ? -1 : Math.floor((y - at.top) / at.height * this.term.rows);
    clearTimeout(this.rest);
    if (!this.byKey && this.now && this.now !== this.under()) this.drop();
    if (this.mouse < 0) return;
    const rested = (): void => {
      const run = this.under();
      if (!run || run === this.now) return;
      this.now = run; this.byKey = false;
      this.draw();
    };
    if (atOnce) rested(); else this.rest = window.setTimeout(rested, REST);
  }
  stay(): void { clearTimeout(this.rest); }
  private under(): Run | null {
    if (this.mouse < 0 || this.full || this.its.busy() || this.term.hasSelection() || this.term.modes.mouseTrackingMode !== "none") return null;
    const row = this.term.buffer.active.viewportY + this.mouse;
    return this.all.find((r) => r.out.line <= this.last(r) && r.from.line <= row && row <= this.last(r)) ?? null;
  }

  // ---- the keyboard ----
  /** To the command before (-1) or after (1). false: the shell marks none here, so the key is for the program. */
  go(by: number): boolean {
    if (this.full || !this.all.length) return false;
    const { active } = this.term.buffer, i = this.chosen && this.now ? this.all.indexOf(this.now) : -1;
    let to = i + by;
    if (i < 0) {  // from what is in view
      const below = active.viewportY >= active.baseY ? -1 : this.all.findIndex((r) => r.from.line >= active.viewportY);
      to = below < 0 ? (by < 0 ? this.all.length - 1 : this.all.length) : by < 0 ? below - 1 : below;
    }
    clearTimeout(this.rest);
    this.now = this.all[Math.max(0, to)] ?? null;
    this.byKey = Boolean(this.now);
    if (this.now) this.term.scrollToLine(this.now.from.line); else this.term.scrollToBottom();
    this.draw();
    return true;
  }

  private draw(): void {
    if (!this.now && this.told === "null") return;
    if (this.now && (this.full || (!this.byKey && this.now !== this.under()))) { this.now = null; this.byKey = false; }
    const run = this.now, high = (this.its.screen()?.offsetHeight ?? 0) / this.term.rows, { viewportY } = this.term.buffer.active;
    const last = run ? this.last(run) : 0, a = run ? Math.max(0, run.from.line - viewportY) : 0, z = Math.min(this.term.rows, last + 1 - viewportY);
    const mark = run && z > a ? { top: a * high, height: (z - a) * high, copies: run.out.line <= last } : null, told = JSON.stringify(mark);
    if (told !== this.told) { this.told = told; this.its.show(mark); }
  }

  /** The output of the command with the line, as it can be read on the screen. */
  text(): string {
    const run = this.now, { active } = this.term.buffer, lines: string[] = [];
    if (!run) return "";
    const last = this.last(run), rest = run.cells && run.end ? this.tail(run.end.line, run.cells)[1] : Infinity;
    for (let y = run.out.line, text = ""; y <= last; y++) {
      const line = active.getLine(y), goes = y < last && Boolean(active.getLine(y + 1)?.isWrapped);
      if (line) text += this.row(line, goes ? this.used(y) : y === last ? rest : Infinity);
      if (!goes) { lines.push(text.replace(HIDDEN, "").trimEnd()); text = ""; }
    }
    return lines.join("\n").trimEnd();
  }
  private row(line: IBufferLine, most: number): string {
    let text = "", cell = line.getCell(0);
    for (let x = 0; x < Math.min(most, this.term.cols); x++) {
      cell = line.getCell(x, cell);
      if (!cell || !cell.getWidth()) continue;  // the second half of a wide sign
      if (!cell.isInvisible()) text += cell.getChars() || " ";
    }
    return text;
  }
}
