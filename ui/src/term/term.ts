// The screen of the terminal (app/Terminal.tsx), as a file of its own: xterm.js comes with the first one that is opened.
// What a program prints is untrusted: it gets no links of its own making, no clipboard, no title and no colours of the page.
import { FitAddon } from "@xterm/addon-fit";
import { SearchAddon } from "@xterm/addon-search";
import { Terminal } from "@xterm/xterm";
import type { ILink, ITheme } from "@xterm/xterm";
import sheet from "@xterm/xterm/css/xterm.css";
import { isKey } from "../shared/keys";
import { Runs } from "./runs";
import type { Mark } from "./runs";
import { Typing } from "./typing";
import type { List, Row } from "./typing";
export type { List, Mark, Row };

export interface Opts {
  onKeys: (text: string) => void;
  onSize: (rows: number, cols: number) => void;
  onLink: (url: string, meant: boolean) => void;  // meant: with Ctrl, or Cmd on a Mac
  onMark: (mark: Mark | null) => void;
  onCopied: () => void;  // the output of the marked command
  onFound: (count: string) => void;
  onAsk: (line: string) => void;  // what could come next in it?
  onList: (list: List | null) => void;
}
const FOUND = 1000;  // places that are marked and counted at most
const URL_IN = /https?:\/\/[^\s"'<>`\\^{|}]+/gi, ENDS = /[.,;:!?)\]]+$/;

const probe = document.createElement("i"), dot = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
const MAC = navigator.platform.startsWith("Mac");
const isLight = (): boolean => document.body.classList.contains("vscode-light");
/** A colour of the page as #rrggbb: xterm reads neither var() nor color-mix(). */
function hex(css: string): string {
  if (!dot) return "";
  probe.style.color = css;
  dot.fillStyle = getComputedStyle(probe).color;
  dot.fillRect(0, 0, 1, 1);
  return "#" + [...dot.getImageData(0, 0, 1, 1).data].slice(0, 3).map((n) => n.toString(16).padStart(2, "0")).join("");
}
/** The same, outside theme(). */
function hexOf(css: string): string { document.body.append(probe); const is = hex(css); probe.remove(); return is; }
/** Calm, for long hours: each colour is mixed with the text's, bright ones are as the others, black is the quiet grey. */
function theme(): ITheme {
  document.body.append(probe);
  const light = isLight(), text = "var(--vscode-foreground)", quiet = "var(--vscode-descriptionForeground)", back = "var(--vscode-sideBar-background)";
  const mix = (name: string, dark: number, pale = 80): string => hex(`color-mix(in srgb, var(--m-${name}) ${light ? pale : dark}%, ${text})`);
  const black = hex(quiet), white = hex(text), red = mix("danger", 85, 85), green = mix("teal", 50), yellow = mix("sand", 60), blue = mix("ibad", 55), magenta = mix("code-key", 70), cyan = mix("code-fn", 60, 85);
  const steps = [0, 95, 135, 175, 215, 255], step = (n: number): number => steps[n % 6] ?? 0;
  const more = [...Array.from({ length: 216 }, (_, i) => [step(Math.floor(i / 36)), step(Math.floor(i / 6)), step(i)]), ...Array.from({ length: 24 }, (_, i) => [8 + i * 10, 8 + i * 10, 8 + i * 10])];
  const all: ITheme = {
    background: hex(back) + "00",  // seen through, but its colour is what xterm holds the contrast against
    foreground: white, cursor: hex(`color-mix(in srgb, ${quiet} 72%, ${back})`), cursorAccent: hex(back), selectionBackground: white + "38",
    black, red, green, yellow, blue, magenta, cyan, white,
    brightBlack: black, brightRed: red, brightGreen: green, brightYellow: yellow, brightBlue: blue, brightMagenta: magenta, brightCyan: cyan, brightWhite: white,
    extendedAnsi: more.map((c) => hex(`color-mix(in srgb, rgb(${c.join(" ")}) ${light ? 80 : 55}%, ${text})`)),
  };
  probe.remove();
  return all;
}

export class Screen {
  private readonly term: Terminal;
  private readonly fitter = new FitAddon();
  private readonly box: HTMLElement;
  private readonly copied: Opts["onCopied"];
  private readonly found: Opts["onFound"];
  private mute = 0;
  private readonly finder = new SearchAddon({ highlightLimit: FOUND });
  private readonly runs: Runs;
  private readonly typing: Typing;
  private sought = "";
  private finding = false;  // the find line is open
  private any = false;  // it found something
  private last = false;  // the last line was in view before a change of size

  constructor(box: HTMLElement, opts: Opts) {
    this.box = box;
    const css = new CSSStyleSheet();
    css.replaceSync(sheet);
    document.adoptedStyleSheets = [css, ...document.adoptedStyleSheets];
    this.term = new Terminal({ allowProposedApi: true, allowTransparency: true, cursorBlink: false, cursorInactiveStyle: "outline", fontFamily: getComputedStyle(box).fontFamily, fontSize: 12.5, lineHeight: 1.2,
      fontWeightBold: "normal", minimumContrastRatio: 4.5, scrollback: 5000, theme: theme() });
    this.term.loadAddon(this.fitter);
    this.term.loadAddon(this.finder);
    this.found = opts.onFound;
    this.finder.onDidChangeResults(({ resultIndex: i, resultCount: n }) => {
      this.any = n > 0; this.fade();
      const all = n >= FOUND ? `${n}+` : String(n);
      opts.onFound(!this.sought ? "" : !n ? "none" : i < 0 ? all : `${i + 1} of ${all}`);
    });
    for (const id of [8, 52]) this.term.parser.registerOscHandler(id, () => true);
    for (const id of [4, 10, 11, 12]) this.term.parser.registerOscHandler(id, (what) => !what.includes("?"));  // it may ask for a colour, not set one
    this.term.registerLinkProvider({ provideLinks: (y, done) => { done(this.links(y, opts.onLink)); } });
    this.copied = opts.onCopied;
    this.runs = new Runs(this.term, { screen: () => box.querySelector<HTMLElement>(".xterm-screen"), show: opts.onMark, busy: () => this.finding });
    this.typing = new Typing(this.term, { ask: opts.onAsk, send: opts.onKeys, show: opts.onList, screen: () => box.querySelector<HTMLElement>(".xterm-screen"), busy: () => this.finding });
    this.term.parser.registerOscHandler(133, (what) => { this.typing.mark(what); return false; });  // and then the one of runs.ts
    this.term.attachCustomKeyEventHandler((e) => { if (this.typing.takes(e)) { e.preventDefault(); return false; } return !this.copies(e) && !this.goes(e); });
    // What xterm answers to a program by itself comes this way too: not to the questions in old output that is only drawn again.
    this.term.onData((text) => { if (this.mute) return; if (this.runs.chosen) this.runs.drop(); this.typing.sent(text); opts.onKeys(text); });
    this.term.onResize(({ rows, cols }) => opts.onSize(rows, cols));
    this.term.onRender(() => { if (this.finding) this.fade(); });
    this.term.onRender(() => { if (this.last) requestAnimationFrame(() => { if (this.last) this.toEnd(); }); });
    this.term.open(box);
    new ResizeObserver(() => this.fit()).observe(box);
    let light = isLight();
    new MutationObserver(() => { if (light !== isLight()) { light = !light; this.term.options.theme = theme(); if (this.sought) this.find(this.sought); } }).observe(document.body, { attributeFilter: ["class"] });
    this.fit();
  }

  get rows(): number { return this.term.rows; }
  get cols(): number { return this.term.cols; }
  /** Lines that are pasted wait for Enter: the program said that it can tell pasting from typing, or it fills the screen itself. */
  get holds(): boolean { return this.term.modes.bracketedPasteMode || this.term.buffer.active === this.term.buffer.alternate; }
  fit(): void {
    if (!this.box.offsetWidth || !this.box.offsetHeight) return;
    const { rows, cols } = this, end = this.last || this.atEnd();
    this.fitter.fit();
    if (rows !== this.rows || cols !== this.cols) this.last = end;
  }
  focus(): void { this.term.focus(); }
  /** old: from before, drawn again. */
  write(text: string, done: () => void, old = false): void {
    if (old) this.mute++;
    this.term.write(text, () => { if (old) this.mute--; done(); });
  }
  clear(): void { this.runs.clear(); this.typing.stop(); this.term.reset(); }
  /** What could come next in this line. */
  next(line: string, rows: readonly Row[]): void { this.typing.heard(line, rows); }
  press(row: number): void { this.typing.press(row); }
  /** Without signs that aren't text: one of them could end the pasting early, and the rest would count as typed. */
  paste(text: string): void { this.term.paste(text.replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]/g, "")); }

  // ---- finding ----
  /** The chosen text when it is within one line. */
  get chosen(): string { const text = this.term.getSelection(); return text.includes("\n") ? "" : text; }
  /** The newest place with this text, or with `by` the one before (-1) or after (1) the present one. "": no longer. */
  find(text: string, by = 0): void {
    this.sought = text; this.finding = true;
    this.runs.drop();
    if (!by) this.finder.clearDecorations();
    if (!text) { this.found(""); this.fade(); return; }
    if (!by) this.term.clearSelection();
    const own = "var(--vscode-foreground)", back = hexOf(`color-mix(in srgb, ${own} 22%, var(--vscode-sideBar-background))`), edge = hexOf("var(--mode-accent)");
    const decorations = { matchBackground: back, activeMatchBackground: back, activeMatchBorder: edge, matchOverviewRuler: back, activeMatchColorOverviewRuler: edge };
    if (by > 0) this.finder.findNext(text, { decorations }); else this.finder.findPrevious(text, { decorations });
  }
  /** The lines in view without the text go faint. Each render does it, before the browser paints, so new output never shows bright first. */
  private fade(): void {
    const buf = this.term.buffer.active, text = buf === this.term.buffer.normal && this.any ? this.sought.toLowerCase() : "";
    const has = (row: number): boolean => {  // a wrapped line is one line
      while (row > 0 && buf.getLine(row)?.isWrapped) row--;
      let line = buf.getLine(row)?.translateToString() ?? "";
      while (buf.getLine(++row)?.isWrapped) line += buf.getLine(row)?.translateToString() ?? "";
      return line.toLowerCase().includes(text);
    };
    let faint = false;
    for (const [y, el] of [...this.box.querySelectorAll(".xterm-rows > div")].entries()) {
      if (!y || !buf.getLine(buf.viewportY + y)?.isWrapped) faint = Boolean(text) && !has(buf.viewportY + y);
      el.classList.toggle("tm-faint", faint);
    }
  }

  stopFind(): void { this.sought = ""; this.finding = false; this.finder.clearDecorations(); this.fade(); }

  // ---- commands ----
  over(y: number | null, atOnce = false): void { this.runs.over(y, atOnce); }
  stay(): void { this.runs.stay(); }
  /** The output of the marked command. */
  copy(): void {
    const text = this.runs.text();
    if (text) void navigator.clipboard.writeText(text).then(this.copied, () => {});
  }
  private goes(e: KeyboardEvent): boolean {
    if (e.shiftKey || e.altKey || !e.type.endsWith("down")) return false;
    if (e.key === "Escape" && !e.ctrlKey && !e.metaKey) return this.runs.chosen && this.runs.drop();
    const by = e.key === "ArrowUp" ? -1 : e.key === "ArrowDown" ? 1 : 0;
    if (!by || (MAC ? !e.metaKey || e.ctrlKey : !e.ctrlKey || e.metaKey) || !this.runs.go(by)) return false;
    e.preventDefault();
    return true;
  }

  private atEnd(): boolean { const { active } = this.term.buffer; return active.viewportY >= active.baseY; }
  /** xterm's scroll bar keeps its old place over a change of size, and what it shows then goes there. One step makes both agree again. */
  private toEnd(): void {
    this.last = false;
    this.term.scrollLines(-1);
    for (let n = 0; n < 3 && !this.atEnd(); n++) this.term.scrollToBottom();
  }
  private copies(e: KeyboardEvent): boolean {
    const own = MAC && e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey && isKey(e, "c") && !this.term.hasSelection();  // else the browser copies there
    if (!own && (!e.ctrlKey || !e.shiftKey || e.altKey || e.metaKey)) return false;
    if (isKey(e, "v")) return true;  // the browser pastes
    if (!isKey(e, "c")) return false;
    e.preventDefault();  // the browser's own tools
    if (!e.type.endsWith("down")) return true;
    if (this.term.hasSelection()) void navigator.clipboard.writeText(this.term.getSelection()).catch(() => {});
    else if (this.runs.chosen) this.copy();  // not for the mouse's: it may lie there by chance
    return true;
  }
  /** The web addresses in line y, also those that go over several rows. */
  private links(y: number, open: Opts["onLink"]): ILink[] {
    const { active } = this.term.buffer, { cols } = this.term;
    const spots: { x: number; y: number }[] = [];  // of each character: some take two cells
    let from = y - 1, text = "";
    while (from > 0 && active.getLine(from)?.isWrapped) from--;
    for (let i = from, line = active.getLine(i); line && (i === from || line.isWrapped) && i - from < 50; line = active.getLine(++i)) {
      for (let x = 0; x < cols; x++) {
        const cell = line.getCell(x);
        if (cell?.getWidth() === 0) continue;
        const sign = cell?.getChars() || " ";
        text += sign;
        for (let n = 0; n < sign.length; n++) spots.push({ x: x + 1, y: i + 1 });
      }
    }
    const spot = (n: number): { x: number; y: number } => spots[n] ?? { x: 1, y };
    return [...text.matchAll(URL_IN)].map((m) => {
      const url = m[0].replace(ENDS, "");
      return { text: url, range: { start: spot(m.index), end: spot(m.index + url.length - 1) }, activate: (e) => { open(url, e.ctrlKey || e.metaKey); } };
    });
  }
}
