// The person's own shell in the column beside the chat (src/mentat/terminal.py), under the open file or as all of the column.
// Hiding it leaves the shell running, the x ends it. The screen itself is in ../term, loaded with the first shell.
import { createSignal, flush, For, onSettled, Show } from "solid-js";
import type { JSX } from "@solidjs/web";
import { isKey } from "../shared/keys";
import type { List, Mark, Row, Screen } from "../term/term";
import { confirm, show } from "./Dialogs";
import { GhBox, isGhCard } from "./GhBox";
import { FileIcon } from "./fileicons";
import { column } from "./Files";
import { hear, packed, post } from "./host";
import { closeRun } from "./RunPage";

const PIECE = 64_000, UNSEEN = 64_000;  // characters in one message; characters drawn that mentat isn't told about yet
const SHOWN = "mentat-terminal";
const MAC = navigator.platform.startsWith("Mac");
const covers = matchMedia("(max-width: 599px), (max-height: 460px)");  // no room for a file above it (terminal.css)

const [shown, setShown] = createSignal(false);
const [runs, setRuns] = createSignal(false);  // a shell, seen or not
const [says, setSays] = createSignal({ folder: "", own: false, push: false, note: "", why: "" });  // note: until the next key. why: no shell is there
const [mark, setMark] = createSignal<Mark | null>(null);  // beside a command
const [copied, setCopied] = createSignal(false);
const [sought, setSought] = createSignal<string | null>(null);  // null: no find line
const [list, setList] = createSignal<List | null>(null);  // what could come next in the command that is typed
const [found, setFound] = createSignal("");
let pane: HTMLElement | undefined, box: HTMLDivElement | undefined, screen: Screen | null = null;
let typed = 0, seen = 0, asking = false, ticks = 0;
let its = 0, early = "";  // the number of this shell in this tab, which all messages for it carry; typed before it is known

export const terminalOn = shown, terminalRuns = runs;
export const coversFile = (): boolean => shown() && covers.matches;
export const inTerminal = (): boolean => Boolean(pane?.contains(document.activeElement));
export function focusTerminal(): void { if (says().why) pane?.querySelector<HTMLElement>(".fv-why button")?.focus(); else screen?.focus(); }
const say = (now: Partial<ReturnType<typeof says>>): void => { setSays((was) => ({ ...was, ...now })); flush(); };

function turn(on: boolean): void {
  const had = inTerminal();
  if (on) closeRun(false);
  setShown(on); flush();
  sessionStorage.setItem(SHOWN, on ? "1" : "0");
  column();
  if (!on && had) document.getElementById("input")?.focus({ preventScroll: true });
}
export function hideTerminal(): void { if (shown()) turn(false); }
/** away: it goes when it is there. Else only when the keyboard is in it. */
export function turnTerminal(away = false): void {
  if (shown() && (away || inTerminal())) { hideTerminal(); return; }
  openTerminal();
}
/** keys: the keyboard goes there too. */
export function openTerminal(keys = true): void {
  if (!shown()) turn(true);
  void open().then(() => { if (keys) focusTerminal(); });
}

async function open(): Promise<void> {
  if (!screen) {
    await packed("term");
    if (!box || !shown()) return;
    if (!window.mentatTerm) { say({ why: "The terminal didn't load." }); return; }
    screen ??= new window.mentatTerm.Screen(box, { onKeys: type, onSize: (rows, cols) => { if (runs()) post({ type: "term_size", turn: its, rows, cols }); }, onLink: link,
      onMark: (now) => { setMark(now); flush(); }, onFound: (now) => { setFound(now); flush(); }, onAsk: (line) => post({ type: "term_ask", turn: its, line }), onList: (now) => { setList(now); flush(); }, onCopied: () => { tick(true); clearTimeout(ticks); ticks = window.setTimeout(() => tick(false), 1200); } });
  } else if (runs()) { screen.fit(); return; }
  say({ why: "" });
  screen.fit();
  post({ type: "term_open", rows: screen.rows, cols: screen.cols });
}

/** Any program can print an address over all of the pane, so the click that only gives it the keyboard opens none. */
function link(url: string, meant: boolean): void {
  if (meant) window.mentatLink?.(url); else say({ note: `${MAC ? "Cmd" : "Ctrl"}+click opens the address.` });
}
const tick = (on: boolean): void => { setCopied(on); flush(); };

function seek(text: string): void { setSought(text); flush(); screen?.find(text); }
function openFind(): void {
  if (!runs() || !screen) return;
  if (sought() === null) seek(screen.chosen);
  const input = pane?.querySelector<HTMLInputElement>(".fv-find input");
  input?.focus(); input?.select();
}
/** What was found last stays chosen, to be copied. */
function closeFind(): void { if (sought() === null) return; setSought(null); setFound(""); flush(); screen?.stopFind(); screen?.focus(); }
function findKeys(e: KeyboardEvent): void {
  if (e.isComposing) return;
  if (e.key === "Enter") screen?.find(sought() ?? "", e.shiftKey ? 1 : -1); else if (e.key === "Escape") closeFind(); else return;
  e.preventDefault();
}
function type(text: string): void {
  if (says().why) return;  // no shell is there: only one that is still starting gets it later
  if (says().note) say({ note: "" });
  if (!runs()) { early = (early + text).slice(0, PIECE); return; }
  for (let at = 0; at < text.length; at += PIECE) post({ type: "term_keys", turn: its, n: ++typed, text: text.slice(at, at + PIECE) });
}
async function paste(e: ClipboardEvent): Promise<void> {
  if (e.target instanceof HTMLInputElement) return;  // the find line's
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
  setRuns(false); setSought(null); setFound(""); screen?.stopFind();
  if (why) say({ why, note: "" });  // no new shell by itself: what is being typed was meant for the old one
  else { say({ note: "" }); hideTerminal(); }
}
async function end(): Promise<void> {
  if (runs()) post({ type: "term_close", turn: its }); else hideTerminal();
}

const onCopy = (e: Event): boolean => e.target instanceof Element && e.target.closest(".tm-copy") !== null;
/** On the copy button the line stays, however the mouse moves there: it reaches over the row above, too. */
function moved(e: PointerEvent): void {
  if (e.pointerType === "touch") return;
  if (onCopy(e)) screen?.stay(); else screen?.over(e.buttons ? null : e.clientY);
}
const Button = (p: { icon: "out" | "push" | "close" | "again" | "hide" | "find" | "copy" | "done"; tip: string; cls?: string; press: () => void }): JSX.Element =>
  <button type="button" class={["fv-btn", p.cls]} aria-label={p.tip} data-tip={p.tip} onClick={() => p.press()}><FileIcon name={p.icon} /></button>;

const isRow = (r: unknown): r is Row => Array.isArray(r) && r.length === 3 && r.every((x) => typeof x === "string");
/** What could come next. Its texts come from the lists of tools and from the project: they are only text here. */
const Next = (p: { its: List }): JSX.Element =>
  <div class="tm-next" role="listbox" aria-label="Suggestions" style={{ top: p.its.top + "px", left: `max(8px, min(${p.its.left - 1}px, 100% - 408px))` }} onPointerDown={(e) => e.preventDefault()}>
    <For each={p.its.rows}>{(row, i) => <div role="option" aria-selected={i() === p.its.lit ? "true" : "false"} onClick={() => { screen?.press(i()); screen?.focus(); }}>
      <span><Name name={row[1]} word={p.its.word} /></span><i>{row[2]}</i><Show when={i() === p.its.lit}><kbd>Tab</kbd></Show></div>}</For></div>;
const Name = (p: { name: string; word: string }): JSX.Element => {
  const at = (): number => p.word ? p.name.indexOf(p.word) : -1;
  return <Show when={at() >= 0} fallback={p.name}>{p.name.slice(0, at())}<b>{p.word}</b>{p.name.slice(at() + p.word.length)}</Show>;
};

/** children: what else belongs in its head. */
export const TerminalPane = (p: { children: JSX.Element }): JSX.Element => {
  onSettled(() => {
    pane?.addEventListener("paste", (e) => void paste(e), true);
    pane?.addEventListener("keydown", (e) => {
      if (!isKey(e, "f") || e.altKey || (MAC ? !e.metaKey || e.ctrlKey || e.shiftKey : !e.ctrlKey || !e.shiftKey || e.metaKey)) return;
      e.preventDefault(); e.stopPropagation();
      openFind();
    }, true);
    pane?.addEventListener("keydown", (e) => e.stopPropagation());  // Escape is the shell's: it stops no run
  });
  return <section id="term" class={{ on: shown() }} aria-label="Terminal" ref={(el) => { pane = el; }}>
    <div class="tm-head"><FileIcon name="terminal" /><span class="tm-where">{says().folder}</span>
      {p.children}
      <Show when={sought() !== null}><div class="fv-find">
        <input type="text" spellcheck="false" autocomplete="off" placeholder="Find in terminal" aria-label="Find in the terminal" value={sought() ?? ""} onInput={(e) => seek(e.currentTarget.value)} onKeyDown={findKeys} />
        <span data-tip="Enter: older, Shift+Enter: newer" aria-live="polite">{found()}</span></div></Show>
      <Show when={runs()}><Button icon="find" tip={`Find (${MAC ? "⌘F" : "Ctrl+Shift+F"})`} press={openFind} /></Show>
      <Show when={runs() && says().push}><Button icon="push" tip="Push commits" press={() => post({ type: "term_push", turn: its })} /></Show>
      <Show when={says().own}><Button icon="out" tip="Own terminal, outside Sietch" press={() => post({ type: "term_own" })} /></Show>
      <Button icon="hide" tip="Hide" cls="tm-hide" press={hideTerminal} />
      <Button icon="close" tip={runs() ? "End shell" : "Close"} press={() => void end()} /></div>
    <div class="tm-body" onPointerMove={moved} onPointerLeave={(e) => { if (e.pointerType !== "touch") screen?.over(null); }}
      onPointerUp={(e) => { if (e.pointerType === "touch" && !onCopy(e)) screen?.over(e.clientY, true); }}><div class="tm-in" ref={(el) => { box = el; }} />
      <Show when={mark()}>{(its) => <><i class="tm-run" style={{ top: its().top + "px", height: its().height + "px" }} />
        <Show when={its().copies}><div class="tm-copy" style={{ top: its().top + "px" }}><Button icon={copied() ? "done" : "copy"} tip={copied() ? "Copied" : "Copy output"} press={() => { screen?.copy(); screen?.focus(); }} /></div></Show></>}</Show>
      <Show when={list()}>{(now) => <Next its={now()} />}</Show>
      <Show when={says().why}>{(why) => <div class="fv-why"><p>{why()}</p><Button icon="again" tip="New shell" press={() => void open().then(focusTerminal)} /></div>}</Show>
      <Show when={says().note}>{(note) => <p class="fv-foot" role="status">{note()}</p>}</Show></div>
  </section>;
};

export function mountTerminal(): void {
  hear("term", (m) => {
    if (m.on !== true) { ended(typeof m.why === "string" ? m.why : ""); return; }
    say({ folder: typeof m.folder === "string" ? m.folder : "", own: m.own === true, push: m.push === true, why: "" });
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
  hear("term_rows", (m) => {
    if (typeof m.line === "string" && Array.isArray(m.rows)) screen?.next(m.line, m.rows.filter(isRow));
  });
  hear("term_note", (m) => { if (typeof m.text === "string") say({ note: m.text }); });
  hear("term_push", (m) => {
    const answer = (yes: boolean): void => post({ type: "term_push", turn: its, yes: yes ? m.id : "" });  // a typed push waits for the no, too
    if (asking || typeof m.text !== "string") { answer(false); return; }
    asking = true;
    void confirm(m.text, "Push", "tick", m.calm === true).then((yes) => { asking = false; answer(yes); focusTerminal(); });
  });
  hear("term_gh", (m) => {
    if (asking || !isGhCard(m)) { post({ type: "term_push", turn: its, yes: "" }); return; }
    asking = true;
    void show<true>((done) => <GhBox o={m} done={done} />).then((yes) => { asking = false; post({ type: "term_push", turn: its, yes: yes ? m.id : "" }); focusTerminal(); });
  });
  hear("term_runs", (m) => {
    if (asking || typeof m.text !== "string") return;
    asking = true;
    void confirm(`${m.text} End the shell with it?`, "End it", "trash").then((yes) => { asking = false; if (yes) post({ type: "term_close", turn: its, sure: true }); else focusTerminal(); });
  });
}
