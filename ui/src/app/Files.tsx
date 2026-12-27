// A file or a change, read-only, in the column beside the chat. One click opens it in the person's own editor.
// It lies over what is open there (a worker, the Overview, the context), so closing it brings that back.
import { createSignal, flush, Show } from "solid-js";
import { render } from "@solidjs/web";
import type { JSX } from "@solidjs/web";
import { notice } from "./Dialogs";
import { parseDiff } from "./filediff";
import type { DiffRow } from "./filediff";
import { FileIcon } from "./fileicons";
import type { FileIconName } from "./fileicons";
import { clearList, FileFind, FileList, focusList, folderOf, keepPick, nameOf, startList, Stats } from "./FileList";
import type { Change } from "./FileList";
import { diffSheet, fileSheet, moved } from "./filesheet";
import type { Sheet } from "./filesheet";
import { closeFind, FileText, focusText, inView, openFind, startAt, stayAt, topLine } from "./FileText";
import type { Mark } from "./FileText";
import { ask, hear, local, post, tell } from "./host";
import type { Msg } from "./host";

type View = "file" | "change" | "list";
/** line: the asked one, marked. near: only where to look. card: the approval whose change this is, still to be allowed. listed: opened from the list. */
interface At { view: View; path: string; line: number; near: number; card: string; listed: boolean }
/** What is drawn: it stays until the next one is here, so nothing flashes. */
interface Body { key: string; sheet?: Sheet; picture?: string; why?: string; more?: boolean }

const [at, setAt] = createSignal<At | null>(null), [body, setBody] = createSignal<Body | null>(null);
const [changes, setChanges] = createSignal<readonly Change[]>([]), [where, setWhere] = createSignal("");
const [marks, setMarks] = createSignal<ReadonlyMap<number, Mark>>(new Map());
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
  focusView();
  void load();
}
const focusView = (): void => { if (at()?.view === "list") focusList(); else if (body()?.sheet) focusText(); else root.querySelector<HTMLElement>(".fv-body")?.focus(); };
/** back: false when the panel has put something else here, which has the keyboard then. */
function close(back = true): void {
  if (!at()) return;
  if (at()?.card) tell({ type: "diff_shown", id: "" });
  turn++;
  setAt(null); setBody(null); setMarks(new Map());
  page.remove("fv-open");
  flush();
  window.dispatchEvent(new Event("mentat-side"));
  if (back) (before instanceof HTMLElement && before !== document.body && before.isConnected && before.offsetParent ? before : document.getElementById("input"))?.focus({ preventScroll: true });
}
/** line: marked and brought into view. */
export function openFile(path: string, line = 0): void { if (path) go({ view: "file", path, line, near: line }); }
export function openChanges(): void { go({ view: "list" }); }
/** One line back: from a file to the list it came from, from there to the chat. */
function back(): void { const now = at(); if (now?.listed && now.view !== "list") go({ view: "list", path: now.path }); else close(); }
/** The change of the open file, or all of it, at the same place. */
function turnTo(view: "file" | "change", line = 0): void {
  const now = at(), sheet = body()?.sheet;
  if (now && now.view !== view) go({ ...now, view, line: 0, near: line || (sheet ? topLine(sheet) : 0) });
}
function step(by: number): void {
  const all = changes(), now = at();
  if (!all.length || !now || now.view === "list") return;
  const i = all.findIndex((c) => c.path === short(now.path)), next = all[i < 0 ? 0 : (i + by + all.length) % all.length];
  if (next) go({ view: "change", path: next.path, listed: now.listed });
}
function toEditor(): void {
  const now = at(), sheet = body()?.sheet;
  if (!now) return;
  const line = !sheet ? 0 : now.line && inView(sheet.row(now.line)) ? now.line : topLine(sheet);
  post({ type: "editor_open", path: now.path, ...(line > 1 ? { line } : {}) });
}

// ---- What it shows ----

async function load(): Promise<void> {
  const now = at(), mine = ++turn;
  if (!now) return;
  if (now.view === "list") { await loadChanges(); return; }
  const key = now.view + " " + now.path;
  const show = (b: Omit<Body, "key">): void => {
    if (mine !== turn) return;
    const was = body(), same = was?.key === key ? was.sheet : undefined, held = root.contains(document.activeElement) || document.activeElement === document.body;
    if (same && b.sheet && same.diff === b.sheet.diff && same.texts.join("\n") === b.sheet.texts.join("\n")) return;
    if (!same) setMarks(new Map());
    if (same && b.sheet && now.line) { const line = moved(same, b.sheet, now.line - 1) + 1; setAt((x) => x && { ...x, line }); }  // the mark stays on its text
    setBody({ ...b, key });
    flush();
    if (b.sheet && same) stayAt(same, b.sheet); else if (b.sheet) startAt(now.near ? b.sheet.row(now.near) : 0);
    if (held && !same) focusView();
  };
  if (now.view === "file") {
    const wait = ask<{ text?: string; more?: boolean; picture?: string }>({ type: "file", path: now.path }), list = loadChanges(), got = await wait;
    if (got.text !== undefined) show({ sheet: fileSheet(got.text, now.path), more: got.more ?? false, ...(got.text ? {} : { why: "This file is empty." }) });
    else show(got.picture?.startsWith("data:image/") ? { picture: got.picture } : { why: got.why || "That file can't be shown here." });
    await list;
    const diff = changeOf(now.path) ? (await ask<{ diff?: string }>({ type: "change", path: now.path })).diff : "";
    if (mine === turn) { setMarks(marksOf(parseDiff(diff ?? ""))); flush(); }
  } else {
    const wait = now.card ? { diff: cards.get(now.card)?.diff, why: "" } : ask<{ diff?: string }>({ type: "change", path: now.path });
    void loadChanges();
    const got = await wait;
    const rows = parseDiff(got.diff ?? "");
    show(rows.length ? { sheet: diffSheet(rows, now.path) } : { why: got.why || (/^(Binary files|GIT binary)/m.test(got.diff ?? "") ? "This change isn't text." : got.diff ? "No line changed, only the file's name or rights." : "Nothing changed in this file.") });
  }
}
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
  return <><span class="fv-title" data-tip={short(p.at.path)}><b>{nameOf(p.at.path)}</b><span>{folderOf(short(p.at.path))}</span></span>
    <Show when={change()}>{(c) => <><Stats added={c().added} removed={c().removed} />
      <Show when={c().state !== "deleted" && !(p.at.card && c().state === "new")}><span class="fv-turn" role="group" aria-label="What to show">
        <Button icon="change" tip="Change" on={p.at.view === "change"} press={() => turnTo("change")} />
        <Button icon="whole" tip="Whole file" on={p.at.view === "file"} press={() => turnTo("file")} /></span></Show></>}</Show>
    <Show when={change()?.state !== "deleted"}><Button icon="editor" tip="Read-only here, edit there" word="Open in my editor" cls="fv-edit" press={toEditor} /></Show></>;
}

const Page = (): JSX.Element => <Show when={at()}>{(now) => <>
  <div class="fv-head">
    <Show when={now().view !== "list"} fallback={<><FileFind files={changes()} onOpen={openListed} /><Show when={where()}><span class="fv-where" data-tip="mentat's own copy">{where()}</span></Show><Total /></>}>
      <Button icon="list" tip={"All changes\nAlt+Up, Alt+Down: other files"} press={() => go({ view: "list", path: now().path })} />
      <FileHead at={now()} />
    </Show>
    <Button icon="close" tip={now().view === "file" ? "Close" : "Close (Esc)"} press={close} />
  </div>
  <div class="fv-body" tabindex="-1">
    <Show when={now().view !== "list"} fallback={<FileList files={changes()} onOpen={openListed} />}>
      <Show when={body()?.sheet}>{(sheet) => <FileText sheet={sheet()} name={nameOf(now().path)} asked={now().line} marks={marks()} onMark={(line) => turnTo("change", line)} />}</Show>
      <Show when={body()?.picture}>{(src) => <div class="fv-picture"><img src={src()} alt={nameOf(now().path)} /></div>}</Show>
      <Show when={body()?.why}>{(why) => <div class="fv-why"><p>{why()}</p><Show when={!body()?.sheet}><Button icon="editor" tip="Opens this file there" word="Open in my editor" cls="fv-edit" press={toEditor} /></Show></div>}</Show>
      <Show when={body()?.more}><p class="fv-foot">Only the first part is shown: this file is too big.</p></Show>
    </Show>
  </div></>}</Show>;
const openListed = (path: string): void => go({ view: "change", path, listed: true });

/** An item of the Context page (extension.js, _contextMsg). ctx: mentat's last list of them. */
let ctx: Record<string, unknown> = {};
function openContextItem(m: Msg): void {
  const list = (x: unknown): Record<string, unknown>[] => (Array.isArray(x) ? x.map(obj) : []);
  if (m.what === "rules") {
    const r = list(ctx.rules)[Number(m.index)];
    if (r?.path) openFile(str(r.path)); else if (r) post({ type: "open_rules" });
  } else if (m.what === "pin") {
    const p = list(ctx.pins)[Number(m.index)], path = str(ctx.root) + "/" + str(p?.path);
    if (p?.kind === "folder") post({ type: "editor_open", path }); else if (p) openFile(path, num(p.start));
  } else if (m.what === "saved") {
    const it = list(ctx.saved).find((x) => x.name === m.name);
    if (it) openFile(str(ctx.dir) + "/saved/" + nameOf(str(it.name)));
  }
}

function key(e: KeyboardEvent): void {
  const now = at(), mine = e.target instanceof Node && root.contains(e.target);
  if (!now || e.defaultPrevented || page.contains("set-open") || !(mine || e.target === document.body)) return;
  let used = true;
  // Esc and Alt with the arrows belong to the list and the change. In a whole file they are left for the editor to come.
  if (e.key === "Escape") { if (closeFind()) { /* it did it */ } else if (now.view === "file") used = false; else if (!(now.view === "list" && clearList())) back(); }
  else if (!mine) used = false;
  else if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "f") { if (now.view === "list") focusList(); else if (body()?.sheet) openFind(); else used = false; }
  else if (e.altKey && (e.key === "ArrowDown" || e.key === "ArrowUp") && now.view === "change") step(e.key === "ArrowDown" ? 1 : -1);
  else used = false;
  if (used) { e.preventDefault(); e.stopImmediatePropagation(); }
}

let soon = 0;
const again = (): void => { clearTimeout(soon); if (at()) soon = window.setTimeout(() => void load(), 120); };
async function askFolder(): Promise<void> {
  const now = str((await ask<{ now?: string }>({ type: "projects" })).now);
  if (folder && now !== folder) { cards.clear(); worktree = ""; close(); }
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
  local("context", (m) => { if (m.op !== "open") return false; openContextItem(m); });
  local("approval", (m) => {  // only looked at: yes, and the change is about to be the file's; no, and it is nothing
    if (at()?.card && at()?.card === card(m)) { if (m.approved) setAt((x) => x && { ...x, card: "" }); else close(false); flush(); }
    return false;
  });
  hear("approve_edit", (m) => { cards.set(card(m), { id: m.id, path: str(m.path), diff: str(m.diff) }); for (const id of [...cards.keys()].slice(0, -20)) cards.delete(id); });
  for (const type of ["cancelled", "skipped", "card_answered"]) hear(type, (m) => { if (at()?.card && (m.id === undefined || card(m) === at()?.card)) close(false); });
  hear("context", (m) => { if (m.context) ctx = obj(m.context); });
  for (const type of ["open_path", "rules_file", "presets_file"]) hear(type, (m) => { openFile(str(m.path)); if (m.reset) notice({ text: "mentat's rules are the built-in ones again." }); });
  hear("worktree", (m) => { worktree = str(m.path); again(); });
  hear("edit", again); hear("done", again); hear("cancelled", again); hear("restored", again);
  hear("ready", () => void askFolder());
  hear("project", (m) => { cards.clear(); worktree = ""; folder = str(m.path); close(); });
}
