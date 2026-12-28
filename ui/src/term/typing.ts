// What is being typed at the prompt, and the list of what could come next (src/mentat/suggest.py). The line is only read from the
// screen, and a row only adds letters to it, with the person's own key. Bash alone says which prompt is its own (terminal.py).
import type { IMarker, Terminal } from "@xterm/xterm";

/** [the letters that are missing, how it is shown, what it does] */
export type Row = readonly [string, string, string];
/** Where the list goes, in px from the top left of the screen: its box begins under the line, or ends over it where there is more room. */
export interface List { rows: readonly Row[]; lit: number; word: string; left: number; top: number }
interface Its { ask: (line: string) => void; send: (text: string) => void; show: (list: List | null) => void; screen: () => HTMLElement | null; busy: () => boolean }

const MOST = 8, HIGH = 24, GAP = 4, EDGE = GAP + 10;  // rows; px of one; px to the line; with those that the box takes besides its rows (terminal.css)
const TYPED = /^[^\x00-\x1f\x7f-\x9f]+$/;

export class Typing {
  private at: IMarker | undefined;  // the row where the prompt ended
  private from = 0;  // and the cell
  private prompt = "";  // what stood before it: a search through the history puts something else there
  private own = false;  // the mark before this prompt is mentat's, from bash
  private want: string | null = null;  // what the line should be with all keys that were typed. null: nobody knows until the next prompt
  private rows: readonly Row[] = [];
  private of = "";  // the line that the rows are for
  private asked = "";
  private lit = 0;
  private first = 0;  // the row on top
  private shut = -1;  // Escape closed it: the start of the word it stays closed for
  private told = "null";

  private readonly term: Terminal;
  private readonly its: Its;

  constructor(term: Terminal, its: Its) {
    this.term = term; this.its = its;
    term.onWriteParsed(() => this.read());
    term.onRender(() => this.draw());
  }

  /** A mark of the shell. A handler that is not the only one for its number: runs.ts hears them too. */
  mark(what: string): void {
    if (what.startsWith("A")) this.own = what === "A;mentat";
    this.stop();
    if (what !== "B" || !this.own || this.full) return;
    this.at = this.term.registerMarker(0);
    this.from = this.term.buffer.active.cursorX;
    this.prompt = this.cells(0, this.from);
    this.want = "";
  }
  stop(): void {
    this.at?.dispose();
    this.at = undefined; this.want = null; this.rows = []; this.asked = this.of = ""; this.lit = 0; this.shut = -1;
    this.draw();
  }

  /** What the keyboard sent, before it goes to the shell. */
  sent(text: string): void {
    if (this.want === null) return;
    if (TYPED.test(text)) this.want += text;
    else if (text === "\x7f") this.want = this.want.slice(0, -1);
    else { this.stop(); return; }  // the history, a search, a jump in the line: what stands there is no longer known
    this.lit = 0;
  }

  /** The keys that are the list's while one is there. true: it took this one. */
  takes(e: KeyboardEvent): boolean {
    if (e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || !e.type.endsWith("down") || e.isComposing) return false;
    const list = this.list();
    if (!list) return false;
    if (e.key === "Tab") return this.take(this.lit);
    if (e.key === "Escape") { this.shut = this.start; this.draw(); return true; }
    const to = this.lit + (e.key === "ArrowDown" ? 1 : e.key === "ArrowUp" ? -1 : NaN);
    if (!(to >= 0)) return false;  // over the first row the history begins
    this.lit = Math.min(to, list.rows.length - 1);
    this.draw();
    return true;
  }
  /** false: the list isn't for what stands there now, so the key is the shell's. */
  take(row: number): boolean {
    const line = this.line(), text = this.rows[row]?.[0];
    if (!text || line === null || line !== this.of || line !== this.want || !TYPED.test(text)) return false;
    this.want += text; this.lit = 0;
    this.its.send(text);
    this.draw();
    return true;
  }

  /** A row of those that show. */
  press(row: number): void { this.take(this.first + row); }

  heard(line: string, rows: readonly Row[]): void {
    if (line !== this.asked) return;
    this.of = line; this.rows = rows; this.lit = 0;
    this.draw();
  }

  private read(): void {
    const line = this.line();
    if (line === null || line !== this.want) return;  // the shell hasn't shown all keys yet
    if (this.start !== this.shut) this.shut = -1;
    if (line !== this.asked) { this.asked = line; if (/\S /.test(line)) this.its.ask(line); else { this.of = line; this.rows = []; } }
    this.draw();
  }

  private get full(): boolean { return this.term.buffer.active === this.term.buffer.alternate; }
  /** Where the word that is typed begins in the line. */
  private get start(): number { return (this.want ?? "").lastIndexOf(" ") + 1; }
  private cells(from: number, to?: number): string { return this.at ? this.term.buffer.active.getLine(this.at.line)?.translateToString(false, from, to) ?? "" : ""; }
  /** The line up to the cursor, when all of it is known to be the person's. */
  private line(): string | null {
    const { active } = this.term.buffer;
    if (!this.at || this.at.isDisposed || this.full || this.at.line !== active.baseY + active.cursorY || active.cursorX < this.from) return null;
    if (active.getLine(this.at.line + 1)?.isWrapped || this.cells(0, this.from) !== this.prompt || this.cells(active.cursorX).trim()) return null;
    return this.cells(this.from, active.cursorX);
  }

  private list(): List | null {
    const { active } = this.term.buffer, box = this.its.screen();
    if (!this.rows.length || !this.want?.startsWith(this.of) || this.want.length > this.of.length + 1 || this.shut === this.start || !box || this.its.busy() || active.viewportY !== active.baseY || this.term.hasSelection() || this.line() === null) return null;
    const high = box.offsetHeight / this.term.rows, wide = box.offsetWidth / this.term.cols, y = active.cursorY, start = this.of.lastIndexOf(" ") + 1;
    const under = box.offsetHeight - (y + 1) * high, over = y * high, down = under >= Math.min(this.rows.length, MOST) * HIGH + EDGE || under >= over;
    const fits = Math.min(MOST, Math.floor(((down ? under : over) - EDGE) / HIGH));
    if (fits < 1) return null;
    const first = this.first = Math.max(0, this.lit - fits + 1);
    const rows = this.rows.slice(first, first + fits);
    return { rows, lit: this.lit - first, word: this.of.slice(start), left: (this.from + start) * wide, top: down ? (y + 1) * high + GAP : y * high - rows.length * HIGH - EDGE };
  }
  draw(): void {
    const list = this.list(), told = JSON.stringify(list);
    if (told !== this.told) { this.told = told; this.its.show(list); }
  }
}
