// The open file, to type in. What the person types is saved by itself, a second after the last key and before mentat gets
// its next message. mentat writes nothing over a file that something else changed meanwhile (filesave.py): then the person
// picks one of the two, and until then nothing is lost and nothing is saved.
import { createSignal, flush, onCleanup, onSettled, Show } from "solid-js";
import type { JSX } from "@solidjs/web";
import type { Editor } from "../editor/editor";
import { confirm, notice } from "./Dialogs";
import { ask, hear, local, post, tell } from "./host";
import type { Msg } from "./host";

export type Mark = "new" | "gone";  // on a line: it is new or changed, or lines before it are gone
/** A file as mentat gives it. locked: why it can't be changed here. rev: which version this is. */
export interface Got { text: string; rev?: string; locked?: string }
interface Doc {
  path: string; rev: string; locked: string;
  asks: boolean;  // mentat waits for a yes to a change of it
  ed: Editor | null;
  open: boolean; left: boolean;  // left: its tab is closed
  busy: Promise<void> | null;  // a save under way
  sent: string; slow: boolean;  // its text; it got no answer so far
  timer: number; saves: number;
  later: number;  // a newer file waits until the letters being put together are done
  clash: Got | null;  // the file as something else made it, while there is typing that isn't saved
  why: string;  // the last save didn't work
}
const PAUSE = 1000, PATIENCE = 2000, SILENCE = 5000;  // ms after the last key; ms that a message to mentat waits for a save at most; ms until a save without an answer is said

const docs = new Map<string, Doc>();
const [seen, setSeen] = createSignal({ path: "", typed: "", clash: "" as "" | "changed" | "copy", foot: "", away: false });  // away: to be changed only in the person's own editor; of the open one
let now: Doc | null = null, loading: Promise<void> | null = null;

function show(): void {
  const d = now;
  setSeen({ path: d?.path ?? "", typed: unsaved().map((x) => x.path).join("\n"), clash: d?.clash ? other(d, d.clash) ? "copy" : "changed" : "", foot: d ? d.clash ? "" : wrong(d) || d.locked || (d.asks ? "mentat asks to change this file, so it waits for your answer." : "") : "", away: Boolean(d?.locked && !d.clash && !wrong(d)) });
  flush();
}
const locks = (d: Doc): void => d.ed?.lock(Boolean(d.locked) || d.asks);

/** The packed editor comes with the first file. Its tag carries the mark that the page's policy asks for. */
function code(): Promise<void> {
  return loading ??= new Promise((done) => {
    const tag = document.createElement("script");
    tag.nonce = document.querySelector<HTMLScriptElement>("script[nonce]")?.nonce ?? "";
    tag.src = "/media/editor.min.js";
    tag.onload = () => done();
    tag.onerror = () => { loading = null; tag.remove(); done(); };
    document.head.append(tag);
  });
}

// ---------- saving ----------

const waits = (d: Doc): boolean => Boolean(d.ed?.unsaved());
/** Why it isn't saved, as far as that is known. */
const wrong = (d: Doc): string => (d.slow && waits(d) ? "mentat hasn't answered, so this waits to be saved." : d.why);
/** The same path is another file by now, as after a chat change: what was typed is about the one before. A rev names its file first (webfiles.py). */
const other = (d: Doc, got: Partial<Got>): boolean => Boolean(d.rev && got.rev) && d.rev.split("-")[0] !== got.rev?.split("-")[0];
/** Files with typing that isn't on the disk. */
const unsaved = (): Doc[] => [...docs.values()].filter(waits);

async function save(d: Doc): Promise<void> {
  clearTimeout(d.timer);
  while (d.busy) await d.busy;
  const ed = d.ed;
  if (!ed || !waits(d) || d.clash || d.locked) return;
  const text = ed.text(), silent = window.setTimeout(() => { d.slow = true; closed(d); show(); }, SILENCE);
  d.sent = text;
  d.busy = ask<{ rev?: string; changed?: boolean }>({ type: "file_save", path: d.path, text, rev: d.rev }).then(async (got) => {
    clearTimeout(silent); d.slow = false;
    d.saves++;
    d.why = got.rev ? "" : got.why ?? "";
    if (got.rev) { d.rev = got.rev; d.ed?.saved(text); tell({ type: "file_saved", path: d.path }); }
    else if (got.changed) {
      const is = await ask<Partial<Got>>({ type: "file", path: d.path });
      if (is.text !== undefined) give(d.path, { ...is, text: is.text }); else d.why = is.why ?? d.why;
    }
    d.busy = null;
    closed(d);
    show();
  });
  await d.busy;
}
const hush = (d: Doc): void => notice({ notice: "unsaved " + d.path, text: "", gone: true });
/** After each save, and when one gets no answer. Of a file that is closed already: what couldn't be saved isn't given up in silence. */
function closed(d: Doc): void {
  if (docs.get(d.path) !== d) return;
  if (!waits(d)) { hush(d); if (!d.open) docs.delete(d.path); return; }
  if (d.open) return;
  const name = d.path.split(/[\\/]/).pop() ?? d.path;
  notice({ notice: "unsaved " + d.path, level: "warn", text: `${name} isn't saved. ${d.clash ? "It changed while you typed." : wrong(d) || d.locked}`, act: { label: "Open it", press: () => tell({ type: "open_path", path: d.path }) } });
}
/** Before another project opens: false when the person would rather look after what can't be saved. asks: before the question. */
export async function mayLeave(asks = (): void => {}): Promise<boolean> {
  await Promise.race([saveAll(), late()]);
  const left = names();
  if (!left) return true;
  asks();
  return confirm(`${left} can't be saved. Open the other project and lose what you typed there?`, "Lose it and open", "trash");
}
/** Of the files with something unsaved, "" for none. */
function names(): string {
  const left = unsaved().map((d) => d.path.split(/[\\/]/).pop());
  return left.slice(0, 3).join(", ") + (left.length > 3 ? " and more" : "");
}
const late = (): Promise<void> => new Promise((done) => { window.setTimeout(done, PATIENCE); });
/** Everything typed, now. */
export async function saveAll(): Promise<void> { await Promise.all(unsaved().map(save)); }
/** Before a file is read, so that the answer isn't older than the last save. One without an answer doesn't keep the file from opening. */
export async function calm(path: string): Promise<void> {
  const d = docs.get(path), rest = async (): Promise<void> => { while (d?.busy) await d.busy; };
  if (d?.busy && !d.slow) await Promise.race([rest(), late()]);
}
/** Changes with each save: an answer from before one is old. */
export const savesOf = (path: string): number => docs.get(path)?.saves ?? 0;

/** The file as it is on the disk now. */
export function give(path: string, got: Got): void {
  const d = docs.get(path);
  if (!d) return;
  clearTimeout(d.later);
  // Neither the text nor its version moves on under letters that are being put together: a save now would undo the newer file.
  if (d.ed?.composing()) { const { rev } = d; d.later = window.setTimeout(() => { if (docs.get(path) === d && d.rev === rev) give(path, got); }, 100); return; }
  d.locked = got.locked ?? "";
  const { ed } = d, rev = got.rev ?? "";
  if (d.locked && waits(d)) { /* what was typed stays as it is until the file can be written again */ }
  else if (ed && waits(d) && d.busy && got.text === d.sent && !other(d, got)) { ed.saved(got.text); d.rev = rev; }  // the save under way worked, only its answer isn't here yet
  else if (ed && waits(d) && (ed.text() !== got.text || other(d, got))) {
    if (rev !== d.rev) d.clash = got;
    else if (d.clash) { d.clash = null; d.timer = window.setTimeout(() => void save(d), PAUSE); }  // it is again what the typing began on
  } else {
    if (ed && ed.text() === got.text) ed.saved(got.text); else ed?.setText(got.text);
    d.rev = rev; d.clash = null; d.why = "";
  }
  locks(d);
  show();
}
/** mentat can't give the file any more, as when it was deleted: its text stays to read. "open": it is on the page. null: there is none here. */
export function gone(path: string, why: string): Got | "open" | null {
  const d = docs.get(path);
  if (!d?.ed) return null;
  clearTimeout(d.later);
  if (!d.open) return { text: d.ed.text(), rev: d.rev, locked: why };
  d.why = why;
  if (!waits(d)) { d.locked = why; locks(d); }
  show();
  return "open";
}
/** Its tab is closed. A save under way says itself when it fails; what can't even be tried, or got no answer so far, is said here. */
export function left(path: string): void {
  const d = docs.get(path);
  if (!d) return;
  if (d.open) d.left = true;  // it is drawn until the next one is here
  else if (waits(d) && (d.clash || d.locked || d.slow)) closed(d);
}
async function pick(mine: boolean): Promise<void> {
  const d = now;
  if (!d?.clash) return;
  const is = await ask<Partial<Got>>({ type: "file", path: d.path }), theirs = d.clash && is.text !== undefined ? { ...is, text: is.text } : d.clash;  // it may have changed again
  if (!d.ed || !theirs || docs.get(d.path) !== d) return;
  if (mine && other(d, theirs) && seen().clash !== "copy") { give(d.path, theirs); return; }  // the button said nothing of another file yet
  clearTimeout(d.later);
  d.locked = theirs.locked ?? ""; locks(d);
  d.clash = null; d.rev = theirs.rev ?? d.rev;
  if (mine) { d.ed.saved(theirs.text); void save(d); } else { d.ed.setText(theirs.text, true); hush(d); tell({ type: "file_saved", path: d.path }); }
  if (!d.open && !mine) closed(d);  // its tab was closed meanwhile
  show(); if (now === d) d.ed.focus();
}

// ---------- the open one ----------

export const editing = (): Editor | null => now?.ed ?? null;
/** Something typed there isn't saved. */
export const typedIn = (path: string): boolean => seen().typed.split("\n").includes(path);

/** line: marked and brought into view. near: only brought into view. */
export const Text = (p: { path: string; got: Got; line: number; near: number; more: boolean; ready: () => void; onType: () => void; onMark: (line: number) => void }): JSX.Element => {
  let box: HTMLDivElement | undefined;
  const { path } = p;
  const d: Doc = docs.get(path) ?? { path, rev: "", locked: "", asks: false, ed: null, open: true, left: false, busy: null, sent: "", slow: false, timer: 0, saves: 0, later: 0, clash: null, why: "" };
  docs.set(path, d); d.open = true; d.left = false; now = d;
  let off = false;
  onSettled(() => {
    const { saves } = d;
    void Promise.all([code(), calm(path)]).then(async () => {
      let { got } = p;
      if (saves !== d.saves) { const is = await ask<Partial<Got>>({ type: "file", path }); if (is.text !== undefined) got = { ...is, text: is.text }; }  // from before a save
      if (off || !box) return;
      if (!window.mentatEditor) { d.why = "The editor didn't load. Open the file again."; show(); return; }
      if (!waits(d)) d.rev = got.rev ?? "";
      d.ed = new window.mentatEditor.Editor(box, { text: got.text, name: path, onSave: () => void save(d), onMark: (line) => p.onMark(line),
        onType: () => { clearTimeout(d.timer); d.timer = window.setTimeout(() => void save(d), PAUSE); d.why = ""; show(); p.onType(); } });
      give(path, got);
      if (p.line || p.near) d.ed.show(p.line || p.near, Boolean(p.line));
      p.ready();
      void save(d);  // typing from before that couldn't be saved then
    });
  });
  onCleanup(() => {
    off = true; d.open = false;
    if (now === d) now = null;
    d.ed?.close();
    if (docs.get(path) !== d) return;  // another project is open
    if (waits(d)) void save(d); else docs.delete(path);
    queueMicrotask(() => { if (d.left) left(path); show(); });  // Solid takes no writes while it clears a part away
  });
  return <><div class="ed" ref={(el) => { box = el; }} />
    <Show when={seen().clash} fallback={<Show when={seen().foot || (p.more ? "Only the first part is shown: this file is too big." : "")}>{(foot) => <Show when={seen().away} fallback={<p class="fv-foot">{foot()}</p>}>
      <div class="fv-foot fv-clash"><span>{foot()}</span><button type="button" onClick={() => post({ type: "editor_open", path: seen().path })}>Open in my editor</button></div></Show>}</Show>}>
      <div class="fv-foot fv-clash" role="alert"><span>{seen().clash === "copy" ? "You typed this in another copy of this file." : "This file changed while you typed."}</span><button type="button" onClick={() => void pick(true)}>{seen().clash === "copy" ? "Save mine here" : "Keep mine"}</button><button type="button" onClick={() => void pick(false)}>Take theirs</button></div>
    </Show></>;
};
export function mark(path: string, lines: ReadonlyMap<number, Mark>): void { docs.get(path)?.ed?.mark(lines); }
/** The files that mentat asks to change: no typing there until the answer, which is about the text as it is. */
export function asked(about: (path: string) => boolean): void {
  for (const d of docs.values()) if (d.asks !== about(d.path)) { d.asks = !d.asks; locks(d); }
  show();
}
/** Another project: the same names are other files there. Before the file is closed, and after. */
export function drop(): void {
  for (const d of docs.values()) { clearTimeout(d.timer); hush(d); }
  docs.clear(); now = null;
  window.mentatEditor?.forget();
}

export function mountEditor(): void {
  const held = new WeakSet<Msg>();
  if (window.mentatPage) window.mentatPage.unsaved = () => unsaved().map((d) => ({ path: d.path, text: d.ed?.text() ?? "" }));  // when mentat has stopped (page/host.js)
  let before: Promise<void> | null = null;  // what waits for a save goes out in its order
  // After the second row the chat's own copy of the project is another one, or none: the same path is another file then.
  for (const type of ["task", "steer", "answer", "approval", "retry", "edit_message", "project_open", "project_trust",
    "load_session", "clear", "set_incognito", "delete_sessions", "clear_history"]) local(type, (m) => {
    if (held.has(m) || (!before && !unsaved().some((d) => !d.clash && !d.locked && !wrong(d)))) return false;
    held.add(m);
    const mine: Promise<void> = Promise.race([Promise.all([before, saveAll()]), late()]).then(() => { if (before === mine) before = null; post(m); });
    before = mine;
    return true;
  });
  // An update can start the page again: first everything typed is saved, and what can't be stops it.
  for (const type of ["update", "update_back"]) local(type, (m) => {
    if (held.has(m) || !unsaved().length) return false;
    held.add(m);
    void Promise.race([saveAll(), late()]).then(() => {
      const left = names();
      if (left) notice({ notice: "update", level: "warn", text: `${left} can't be saved, so mentat stays as it is.` }); else post(m);
    });
    return true;
  });
  local("settings", ({ msg }) => {  // Settings' own buttons for it
    const action = typeof msg === "object" && msg !== null && "action" in msg ? msg.action : "";
    if (action !== "update" && action !== "update_back") return false;
    post(action === "update" ? { type: "update" } : { type: "update_back" });
    return true;
  });
  let asking = false;
  const says = (say: "yes" | "no" | "asks"): void => post({ type: "project_leave", say });
  hear("project_leave", (m) => {  // `mentat web --dir` in a terminal wants another project here
    if (m.again) return;  // only to see whether anybody is here
    if (asking) { says("asks"); return; }  // one question is enough: its yes opens what was wanted last
    void mayLeave(() => { asking = true; says("asks"); }).then((yes) => { asking = false; says(yes ? "yes" : "no"); });
  });
  for (const type of ["blur", "pagehide"]) window.addEventListener(type, () => void saveAll());
  document.addEventListener("visibilitychange", () => { if (document.hidden) void saveAll(); });
  window.addEventListener("beforeunload", (e) => { if (unsaved().length) { void saveAll(); e.preventDefault(); } });
}
