// A file, to type in (Editor.tsx), or a change in the column beside the chat.
// It lies over what is open there (a worker, the Overview, the context), so closing it brings that back.
import { createSignal, flush, Show } from "solid-js";
import { render } from "@solidjs/web";
import type { JSX } from "@solidjs/web";
import { notice } from "./Dialogs";
import { asked, calm, Dot, drop, editing, give, gone, mark, savesOf, Text } from "./Editor";
import type { Got, Mark } from "./Editor";
import { parseDiff } from "./filediff";
import type { DiffRow } from "./filediff";
import { FileIcon } from "./fileicons";
import type { FileIconName } from "./fileicons";
import { clearList, FileFind, FileList, focusList, folderOf, keepPick, nameOf, startList, Stats } from "./FileList";
import type { Change } from "./FileList";
import { diffSheet } from "./filesheet";
import type { Sheet } from "./filesheet";
import { closeFind, FileText, focusText, inView, openFind, startAt, stayAt, topLine } from "./FileText";
import { ask, hear, local, post, tell } from "./host";
import type { Msg } from "./host";

type View = "file" | "change" | "list";
/** line: the asked one, marked. near: only where to look. card: the approval whose change this is, still to be allowed. listed: opened from the list. */
interface At { view: View; path: string; line: number; near: number; card: string; listed: boolean }
/** What is drawn: it stays until the next one is here, so nothing flashes. */
interface Body { key: string; file?: { path: string; got: Got }; sheet?: Sheet; picture?: string; why?: string; more?: boolean }

const [at, setAt] = createSignal<At | null>(null), [body, setBody] = createSignal<Body | null>(null);
const [changes, setChanges] = createSignal<readonly Change[]>([]), [where, setWhere] = createSignal("");
const waiting = new Set<string>();  // cards without an answer yet
const cards = new Map<string, { id: unknown; path: string; diff: string }>();  // the last changes that asked first
const root = document.createElement("div"), page = document.body.classList;
let folder = "", worktree = "";  // the open project's, and the copy that the chat works in
let turn = 0, before: Element | null = null;

const str = (x: unknown): string => (typeof x === "string" ? x : "");
const card = (m: Msg): string => (m.id === undefined ? "" : String(m.id));  // mentat numbers them
const num = (x: unknown): number => (typeof x === "number" && x > 0 ? Math.floor(x) : 0);
const obj = (x: unknown): Record<string, unknown> => (typeof x === "object" && x ? Object.fromEntries(Object.entries(x)) : {});

/** As mentat names it: in the project without the folder before it. */
function short(path: string): string {
  const home = [worktree, folder].find((f) => f && path.startsWith(f + "/"));
  return home ? path.slice(home.length + 1) : path;
}
const changeOf = (path: string): Change | undefined => changes().find((c) => c.path === short(path));

// ---- What is open ----

function go(next: Partial<At> & { view: View }): void {
  if (!at()) {
    before = document.activeElement;
    page.add("fv-open");
    window.dispatchEvent(new Event("mentat-side"));
  }
  if (page.contains("set-open")) tell({ type: "chats_act", act: "open", id: "" });  // Settings lies over everything
  if ((at()?.card ?? "") !== (next.card ?? "")) tell({ type: "diff_shown", id: cards.get(next.card ?? "")?.id ?? "" });  // the card hides its own button
  setAt({ path: "", line: 0, near: 0, card: "", listed: false, ...next });
  if (next.view === "list") { setBody(null); startList(changes().findIndex((c) => c.path === short(next.path ?? ""))); }
  flush();
  if (body()?.file && body()?.key === "file " + next.path && (next.line || next.near)) editing()?.show(next.line || next.near || 0, Boolean(next.line));
  focusView();
  void load();
  if (next.path) tell({ type: "file_shown", path: short(next.path) });
}
const focusView = (): void => { if (at()?.view === "list") focusList(); else if (body()?.file) editing()?.focus(); else if (body()?.sheet) focusText(); else root.querySelector<HTMLElement>(".fv-body")?.focus(); };
/** back: false when the panel has put something else here, which has the keyboard then. */
function close(back = true): void {
  if (!at()) return;
  if (at()?.card) tell({ type: "diff_shown", id: "" });
  turn++;
  setAt(null); setBody(null);
  page.remove("fv-open");
  flush();
  window.dispatchEvent(new Event("mentat-side"));
  if (back) (before instanceof HTMLElement && before !== document.body && before.isConnected && before.offsetParent ? before : document.getElementById("input"))?.focus({ preventScroll: true });
}
/** line: marked and brought into view. */
export function openFile(path: string, line = 0): void { if (path) go({ view: "file", path, line, near: line }); }
export function openChange(path: string): void { go({ view: "change", path }); }
/** The open file, as the project names it. "" when there is none. */
export const openPath = (): string => (at() && at()?.view !== "list" ? short(at()?.path ?? "") : "");
/** One line back: from a file to the list it came from, from there to the chat. */
function back(): void { const now = at(); if (now?.listed && now.view !== "list") go({ view: "list", path: now.path }); else close(); }
/** The change of the open file, or all of it, at the same place. */
function turnTo(view: "file" | "change", line = 0): void {
  const now = at(), sheet = body()?.sheet;
  if (now && now.view !== view) go({ ...now, view, line: 0, near: line || (sheet ? topLine(sheet) : editing()?.top() ?? 0) });
}
function toEditor(): void { const now = at(); if (now) post({ type: "editor_open", path: now.path }); }

// ---- What it shows ----

async function load(): Promise<void> {
  const now = at(), mine = ++turn;
  if (!now) return;
  if (now.view === "list") { await loadChanges(); return; }
  const key = now.view + " " + now.path;
  const show = (b: Omit<Body, "key">): void => {
    if (mine !== turn) return;
    const was = body(), same = was?.key === key ? was : undefined, held = root.contains(document.activeElement) || document.activeElement === document.body;
    if (same?.file && b.file) { give(now.path, b.file.got); return; }
    if (same?.sheet && b.sheet && same.sheet.texts.join("\n") === b.sheet.texts.join("\n")) return;
    if (!same) lines = new Map();
    setBody({ ...b, key });
    flush();
    if (b.sheet && same?.sheet) stayAt(same.sheet, b.sheet); else if (b.sheet) startAt(now.near ? b.sheet.row(now.near) : 0);
    if (held && !same) focusView();
  };
  if (now.view === "file") {
    await calm(now.path);
    const saves = savesOf(now.path), wait = ask<{ text?: string; more?: boolean; picture?: string; rev?: string; locked?: string }>({ type: "file", path: now.path }), list = loadChanges(), got = await wait;
    if (mine !== turn) return;
    if (saves !== savesOf(now.path)) { void load(); return; }  // from before a save
    if (got.text !== undefined) show({ file: { path: now.path, got: { ...got, text: got.text } }, more: got.more ?? false });
    else if (got.picture?.startsWith("data:image/")) show({ picture: got.picture });
    else if (!gone(now.path, got.why ?? "")) show({ why: got.why || "That file can't be shown here." });
    await list;
    await loadMarks();
  } else {
    const wait = now.card ? { diff: cards.get(now.card)?.diff, why: "" } : ask<{ diff?: string }>({ type: "change", path: now.path });
    void loadChanges();
    const got = await wait;
    const rows = parseDiff(got.diff ?? "");
    show(rows.length ? { sheet: diffSheet(rows, now.path) } : { why: got.why || (/^(Binary files|GIT binary)/m.test(got.diff ?? "") ? "This change isn't text." : got.diff ? "No line changed, only the file's name or rights." : "Nothing changed in this file.") });
  }
}
/** Where the open file differs from the last commit. */
async function loadMarks(): Promise<void> {
  const now = at(), mine = turn;
  if (now?.view !== "file") return;
  const diff = changeOf(now.path) ? (await ask<{ diff?: string }>({ type: "change", path: now.path })).diff : "";
  if (mine === turn) { lines = marksOf(parseDiff(diff ?? "")); mark(now.path, lines); }
}
let lines: ReadonlyMap<number, Mark> = new Map();
let listed = 0;
async function loadChanges(): Promise<void> {
  const mine = ++listed, got = await ask<{ files?: Change[]; where?: string }>({ type: "changes" });
  if (mine !== listed) return;  // a newer answer came first
  keepPick(changes(), got.files ?? []);
  setChanges(got.files ?? []); setWhere(got.where ?? "");
  flush();
}
/** The lines of the file that are new, and those that something was taken out before. */
function marksOf(rows: readonly DiffRow[]): Map<number, Mark> {
  const out = new Map<number, Mark>();
  rows.forEach((r, i) => {
    if (r.kind === "add") out.set(r.now, "new");
    else if (r.kind === "del" && rows[i + 1]?.kind !== "del" && !out.has(r.now)) out.set(i + 1 < rows.length ? r.now : Math.max(1, r.now - 1), "gone");  // an added line next takes its place
  });
  return out;
}

// ---- The page ----

const Button = (p: { icon: FileIconName; tip: string; on?: boolean; word?: string; cls?: string; press: () => void }): JSX.Element =>
  <button type="button" class={["fv-btn", p.cls]} aria-label={p.word ?? p.tip.split(/\n| \(/)[0]} aria-pressed={p.on === undefined ? undefined : p.on ? "true" : "false"} data-tip={p.tip} onClick={() => p.press()}>
    <FileIcon name={p.icon} /><Show when={p.word}><span>{p.word}</span></Show></button>;

const Total = (): JSX.Element => <Stats added={changes().reduce((n, c) => n + c.added, 0)} removed={changes().reduce((n, c) => n + c.removed, 0)} />;

function FileHead(p: { at: At }): JSX.Element {
  const change = () => {
    const asks = cards.get(p.at.card);
    if (!asks) return changeOf(p.at.path);
    const rows = parseDiff(asks.diff), n = (kind: string) => rows.filter((r) => r.kind === kind).length;
    return { state: /^@@ -0,0 /m.test(asks.diff) ? "new" as const : "edited" as const, added: n("add"), removed: n("del") };
  };
  return <><span class="fv-title" data-tip={short(p.at.path)}><b>{nameOf(p.at.path)}</b><Dot /><span>{folderOf(short(p.at.path))}</span></span>
    <Show when={change()}>{(c) => <><Stats added={c().added} removed={c().removed} />
      <Show when={c().state !== "deleted" && !(p.at.card && c().state === "new")}><span class="fv-turn" role="group" aria-label="What to show">
        <Button icon="change" tip="Change" on={p.at.view === "change"} press={() => turnTo("change")} />
        <Button icon="whole" tip="Whole file" on={p.at.view === "file"} press={() => turnTo("file")} /></span></Show></>}</Show>
  </>;
}

const Page = (): JSX.Element => <Show when={at()}>{(now) => <>
  <div class="fv-head">
    <Show when={now().view !== "list"} fallback={<><FileFind files={changes()} onOpen={openListed} /><Show when={where()}><span class="fv-where" data-tip="mentat's own copy">{where()}</span></Show><Total /></>}>
      <Button icon="list" tip="All changes" press={() => tell({ type: "tree", mode: "changes" })} />
      <FileHead at={now()} />
    </Show>
    <Button icon="close" tip={now().view === "file" ? "Close" : "Close (Esc)"} press={close} />
  </div>
  <div class="fv-body" tabindex="-1">
    <Show when={now().view !== "list"} fallback={<FileList files={changes()} onOpen={openListed} />}>
      <Show when={body()?.file} keyed>{(file) => <Text path={file.path} got={file.got} line={now().line} near={now().near} more={body()?.more ?? false}
        ready={() => { mark(file.path, lines); hold(); if (root.contains(document.activeElement) || document.activeElement === document.body) focusView(); }} onMark={(line) => turnTo("change", line)} />}</Show>
      <Show when={body()?.sheet}>{(sheet) => <FileText sheet={sheet()} name={nameOf(now().path)} />}</Show>
      <Show when={body()?.picture}>{(src) => <div class="fv-picture"><img src={src()} alt={nameOf(now().path)} /></div>}</Show>
      <Show when={body()?.why}>{(why) => <div class="fv-why"><p>{why()}</p><Show when={!body()?.sheet}><Button icon="editor" tip="Opens this file there" word="Open in my editor" cls="fv-edit" press={toEditor} /></Show></div>}</Show>
    </Show>
  </div></>}</Show>;
const openListed = (path: string): void => go({ view: "change", path, listed: true });

function key(e: KeyboardEvent): void {
  const now = at(), mine = e.target instanceof Node && root.contains(e.target);
  if (!now || e.defaultPrevented || page.contains("set-open") || !(mine || e.target === document.body)) return;
  let used = true;
  // In a file Esc closes only what lies over the text: hands that know vi press it all the time.
  if (e.key === "Escape") { if (now.view === "file") used = editing()?.escape() || mine; else if (closeFind()) { /* it did it */ } else if (!(now.view === "list" && clearList())) back(); }
  else if (!mine) used = false;
  else if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "f") { if (now.view === "list") focusList(); else if (body()?.sheet) openFind(); else if (editing()) editing()?.find(); else used = false; }
  else used = false;
  if (used) { e.preventDefault(); e.stopImmediatePropagation(); }
}

/** The files with a change that waits for a yes. */
const hold = (): void => { const its = new Set([...waiting].map((id) => short(cards.get(id)?.path ?? ""))); asked((path) => its.has(short(path))); };
let soon = 0;
const again = (): void => { clearTimeout(soon); if (at()) soon = window.setTimeout(() => void load(), 120); };
async function askFolder(): Promise<void> {
  const now = str((await ask<{ now?: string }>({ type: "projects" })).now);
  if (folder && now !== folder) { cards.clear(); worktree = ""; drop(); close(); drop(); }
  folder = now;
}

export function mountFiles(): void {
  root.id = "fileView";
  root.className = "ov";  // the column's own frame and place (panel.css)
  root.role = "region";
  root.ariaLabel = "File";
  document.body.append(root);
  render(Page, root);
  document.addEventListener("keydown", key, true);
  // Whatever the panel opens in the column takes it over (Side.ts, showRight).
  new MutationObserver(() => { if (at() && !page.contains("fv-open")) close(false); }).observe(document.body, { attributeFilter: ["class"] });
  window.addEventListener("focus", again);  // back from the editor, where the file may have changed

  local("open_file", (m) => openFile(str(m.path), num(m.line) > 1 ? num(m.line) : 0));  // a link without a line says 1
  local("show_diff", (m) => { const c = cards.get(card(m)); if (c) go({ view: "change", path: c.path, card: card(m) }); });
  local("approval", (m) => {  // only looked at: yes, and the change is about to be the file's; no, and it is nothing
    waiting.delete(card(m)); hold();
    if (at()?.card && at()?.card === card(m)) { if (m.approved) setAt((x) => x && { ...x, card: "" }); else close(false); flush(); }
    return false;
  });
  const answered = (m: Msg): void => { if (m.id === undefined) waiting.clear(); else waiting.delete(card(m)); hold(); };
  const keep: Record<string, (m: Msg) => void> = {
    approve_edit: (m) => { cards.set(card(m), { id: m.id, path: str(m.path), diff: str(m.diff) }); waiting.add(card(m)); hold(); for (const id of [...cards.keys()].slice(0, -20)) cards.delete(id); },
    worktree: (m) => { worktree = str(m.path); again(); },
  };
  for (const [type, on] of Object.entries(keep)) hear(type, on);
  hear("restored", (m) => { waiting.clear(); hold(); for (const e of Array.isArray(m.run) ? m.run.map(obj) : []) keep[str(e.type)]?.({ ...e, type: str(e.type) }); again(); });  // after a reload the run comes in one piece
  for (const type of ["done", "error", "cancelled", "skipped", "card_answered"]) hear(type, answered);
  for (const type of ["cancelled", "skipped", "card_answered"]) hear(type, (m) => { if (at()?.card && (m.id === undefined || card(m) === at()?.card)) close(false); });
  for (const type of ["open_path", "rules_file", "presets_file"]) hear(type, (m) => { openFile(str(m.path), num(m.line)); if (m.reset) notice({ text: "mentat's rules are the built-in ones again." }); });
  hear("file_saved", () => void loadChanges().then(loadMarks));
  hear("edit", again); hear("done", again); hear("cancelled", again);
  hear("ready", () => void askFolder());
  hear("project", (m) => { listed++; cards.clear(); worktree = ""; folder = str(m.path); waiting.clear(); drop(); close(); drop(); });
}
