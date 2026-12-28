// The person's own shell in the column beside the chat (src/mentat/terminal.py), under the open file or as all of the column.
// Hiding it leaves the shell running, the x ends it. The screen itself is in ../term, loaded with the first shell.
import { createSignal, flush, onSettled, Show } from "solid-js";
import type { JSX } from "@solidjs/web";
import type { Screen } from "../term/term";
import { confirm } from "./Dialogs";
import { FileIcon } from "./fileicons";
import { column } from "./Files";
import { hear, packed, post } from "./host";

const PIECE = 64_000, UNSEEN = 64_000;  // characters in one message; characters drawn that mentat isn't told about yet
const SHOWN = "mentat-terminal";
const MAC = navigator.platform.startsWith("Mac");
const covers = matchMedia("(max-width: 599px), (max-height: 460px)");  // no room for a file above it (terminal.css)

const [shown, setShown] = createSignal(false);
const [runs, setRuns] = createSignal(false);  // a shell, seen or not
const [says, setSays] = createSignal({ folder: "", own: false, note: "", why: "" });  // note: until the next key. why: no shell is there
let pane: HTMLElement | undefined, box: HTMLDivElement | undefined, screen: Screen | null = null;
let typed = 0, seen = 0, asking = false;
let its = 0, early = "";  // the number of this shell in this tab, which all messages for it carry; typed before it is known

export const terminalOn = shown, terminalRuns = runs;
export const coversFile = (): boolean => shown() && covers.matches;
export const inTerminal = (): boolean => Boolean(pane?.contains(document.activeElement));
export function focusTerminal(): void { if (says().why) pane?.querySelector<HTMLElement>(".fv-why button")?.focus(); else screen?.focus(); }
const say = (now: Partial<ReturnType<typeof says>>): void => { setSays((was) => ({ ...was, ...now })); flush(); };

function turn(on: boolean): void {
  const had = inTerminal();
  setShown(on); flush();
  sessionStorage.setItem(SHOWN, on ? "1" : "0");
  column();
  if (!on && had) document.getElementById("input")?.focus({ preventScroll: true });
}
export function hideTerminal(): void { if (shown()) turn(false); }
/** away: it goes when it is there. Else only when the keyboard is in it. */
export function turnTerminal(away = false): void {
  if (shown() && (away || inTerminal())) { hideTerminal(); return; }
  if (!shown()) turn(true);
  void open().then(focusTerminal);
}

async function open(): Promise<void> {
  if (!screen) {
    await packed("term");
    if (!box || !shown()) return;
    if (!window.mentatTerm) { say({ why: "The terminal didn't load." }); return; }
    screen ??= new window.mentatTerm.Screen(box, { onKeys: type, onSize: (rows, cols) => { if (runs()) post({ type: "term_size", turn: its, rows, cols }); }, onLink: link });
  } else if (runs()) { screen.fit(); return; }
  say({ why: "" });
  screen.fit();
  post({ type: "term_open", rows: screen.rows, cols: screen.cols });
}

/** Any program can print an address over all of the pane, so the click that only gives it the keyboard opens none. */
function link(url: string, meant: boolean): void {
  if (meant) window.mentatLink?.(url); else say({ note: `${MAC ? "Cmd" : "Ctrl"}+click opens the address.` });
}
function type(text: string): void {
  if (says().why) return;  // no shell is there: only one that is still starting gets it later
  if (says().note) say({ note: "" });
  if (!runs()) { early = (early + text).slice(0, PIECE); return; }
  for (let at = 0; at < text.length; at += PIECE) post({ type: "term_keys", turn: its, n: ++typed, text: text.slice(at, at + PIECE) });
}
async function paste(e: ClipboardEvent): Promise<void> {
  const text = e.clipboardData?.getData("text/plain") ?? "";
  e.preventDefault(); e.stopPropagation();
  if (!text || !screen || !runs()) return;
  const lines = text.replace(/(\r\n?|\n)$/, "").split(/\r\n?|\n/).length;
  if (/[\r\n]/.test(text) && !screen.holds && !await confirm(lines > 1 ? `Paste ${lines} lines? This shell runs each one at once.` : "Paste this line? This shell runs it at once.", "Paste", "tick")) return;
  screen.paste(text);
}

/** What was drawn, so that mentat goes on reading. Not after each letter: that would double what goes back and forth. */
function drawn(n: number): void {
  if (n - seen < UNSEEN) return;
  seen = n;
  post({ type: "term_seen", turn: its, n });
}

function started(text: string, n: number): void {
  setRuns(true);
  seen = n;
  if (!screen) { if (shown()) void open(); return; }  // after a reload: asked again, now with a screen
  screen.clear();
  if (!text) return;
  const { rows, cols } = screen;
  screen.write(text, () => { post({ type: "term_size", turn: its, rows: rows - 1, cols }); post({ type: "term_size", turn: its, rows, cols }); }, true);  // a program that fills the screen draws it anew
}
function ended(said: string): void {
  const why = said.replace(/[^.!?]$/, "$&.");
  early = "";
  if (!why && !runs()) return;
  setRuns(false);
  if (why) say({ why, note: "" });  // no new shell by itself: what is being typed was meant for the old one
  else { say({ note: "" }); hideTerminal(); }
}
async function end(): Promise<void> {
  if (runs()) post({ type: "term_close", turn: its }); else hideTerminal();
}

const Button = (p: { icon: "out" | "close" | "again" | "hide"; tip: string; cls?: string; press: () => void }): JSX.Element =>
  <button type="button" class={["fv-btn", p.cls]} aria-label={p.tip} data-tip={p.tip} onClick={() => p.press()}><FileIcon name={p.icon} /></button>;

/** children: what else belongs in its head. */
export const TerminalPane = (p: { children: JSX.Element }): JSX.Element => {
  onSettled(() => {
    pane?.addEventListener("paste", (e) => void paste(e), true);
    pane?.addEventListener("keydown", (e) => e.stopPropagation());  // Escape is the shell's: it stops no run
  });
  return <section id="term" class={{ on: shown() }} aria-label="Terminal" ref={(el) => { pane = el; }}>
    <div class="tm-head"><FileIcon name="terminal" /><span class="tm-where">{says().folder}</span>
      {p.children}
      <Show when={says().own}><Button icon="out" tip="Own terminal, outside Sietch" press={() => post({ type: "term_own" })} /></Show>
      <Button icon="hide" tip="Hide" cls="tm-hide" press={hideTerminal} />
      <Button icon="close" tip={runs() ? "End shell" : "Close"} press={() => void end()} /></div>
    <div class="tm-body"><div class="tm-in" ref={(el) => { box = el; }} />
      <Show when={says().why}>{(why) => <div class="fv-why"><p>{why()}</p><Button icon="again" tip="New shell" press={() => void open().then(focusTerminal)} /></div>}</Show>
      <Show when={says().note}>{(note) => <p class="fv-foot" role="status">{note()}</p>}</Show></div>
  </section>;
};

export function mountTerminal(): void {
  hear("term", (m) => {
    if (m.on !== true) { ended(typeof m.why === "string" ? m.why : ""); return; }
    say({ folder: typeof m.folder === "string" ? m.folder : "", own: m.own === true, why: "" });
    if (!runs() && !shown() && sessionStorage.getItem(SHOWN) === "1") turn(true);  // as before the reload
    its = typeof m.turn === "number" ? m.turn : 0;
    started(typeof m.text === "string" ? m.text : "", typeof m.n === "number" ? m.n : 0);
    flush();
    if (early) { const text = early; early = ""; type(text); }
  });
  hear("term_out", (m) => {
    const n = typeof m.n === "number" ? m.n : 0;
    if (screen && typeof m.text === "string") screen.write(m.text, () => drawn(n)); else drawn(n);
  });
  hear("term_runs", (m) => {
    if (asking || typeof m.text !== "string") return;
    asking = true;
    void confirm(`${m.text} End the shell with it?`, "End it", "trash").then((yes) => { asking = false; if (yes) post({ type: "term_close", turn: its, sure: true }); else focusTerminal(); });
  });
}
