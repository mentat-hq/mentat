// A file, to type in (Editor.tsx), or a change in the column beside the chat.
// It lies over what is open there (a worker, the Overview, the context), so closing it brings that back.
import { createMemo, createSignal, flush, Show } from "solid-js";
import { render } from "@solidjs/web";
import type { JSX } from "@solidjs/web";
import { chartOf } from "../shared/charts";
import type { Chart } from "../shared/charts";
import { analysisName, onlyOpen } from "./analyses";
import { AnalysisView, RunIt } from "./Analysis";
import { ChartTab, forget, forgetAll } from "./ChartTab";
import { DataTable, focusTable, forgetTable, readAgain, sizeOf } from "./DataTable";
import { COPY, CopyPage, copying } from "./Copying";
import { notice } from "./Dialogs";
import { asked, calm, drop, editing, give, gone, left, mark, savesOf, Text, typedIn } from "./Editor";
import type { Got, Mark } from "./Editor";
import { parseDiff } from "../shared/filediff";
import { isKey } from "../shared/keys";
import type { Change, DiffRow } from "../shared/filediff";
import { FileIcon } from "./fileicons";
import type { FileIconName } from "./fileicons";
import { diffSheet } from "./filesheet";
import type { Sheet } from "./filesheet";
import { closeFind, FileText, focusText, openFind, startAt, stayAt, topLine } from "./FileText";
import { ask, hear, local, post, tell } from "./host";
import type { Msg } from "./host";
import { closeRun, mountRun, runOpen, RunPage } from "./RunPage";
import { coversFile, hideTerminal, inTerminal, terminalOn, TerminalPane, terminalRuns, turnTerminal } from "./Terminal";
import { NewsSign } from "./dialogNotices";
import { beside, chartKey, discard, keep, lastUsed, openTabs, setAll, show as showTab, tabOf, Tabs, take, takeBack, usedBefore } from "./Tabs";
import type { Tab, View } from "./Tabs";

/** line: the asked one, marked. near: only where to look. card: the approval whose change this is, still to be allowed. */
interface At { view: View; path: string; line: number; near: number; card: string; chart?: Chart }
/** What is drawn: it stays until the next one is here, so nothing flashes. */
interface Body { key: string; file?: { path: string; got: Got }; sheet?: Sheet; picture?: string; why?: string; more?: boolean; chart?: boolean; analysis?: boolean }

const [at, setAt] = createSignal<At | null>(null), [body, setBody] = createSignal<Body | null>(null);
/** Data files that show their text and not the table, and analyses that do and not their charts. */
const [texts, setTexts] = createSignal<ReadonlySet<string>>(new Set());
const asText = (path: string, on: boolean): void => { setTexts((was) => { const all = new Set(was); if (on) all.add(path); else all.delete(path); return all; }); flush(); };
/** The file whose table is drawn. */
const tabled = (): string => { const b = body(), path = b?.chart && b.key.startsWith("file ") ? b.key.slice(5) : ""; return texts().has(path) ? "" : path; };
/** The saved analysis that is drawn, and not its text. */
const analysed = (): string => { const b = body(), path = b?.analysis && b.key.startsWith("file ") ? b.key.slice(5) : ""; return texts().has(path) ? "" : path; };
let openAgain = (): void => {};  // its file, or its data, may be another by now
const [changes, setChanges] = createSignal<readonly Change[]>([]);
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

/** still: the keyboard stays where it is. */
function go(next: Partial<At> & { view: View }, still = false): void {
  const same = openTabs().find((t) => short(t.path) === short(next.path ?? ""));
  if (same) next = { ...next, path: same.path };  // by its full path or a short one: one tab
  if (coversFile()) hideTerminal();
  closeRun(false);
  if (!at()) {
    before = document.activeElement;
    page.add("fv-open");
    window.dispatchEvent(new Event("mentat-side"));
  }
  if (page.contains("set-open")) tell({ type: "chats_act", act: "open", id: "" });  // Settings lies over everything
  if ((at()?.card ?? "") !== (next.card ?? "")) tell({ type: "diff_shown", id: cards.get(next.card ?? "")?.id ?? "" });  // the card hides its own button
  setAt({ path: "", line: 0, near: 0, card: "", ...next });
  if (next.path) showTab(next.path, next.view, next.card ?? "", Boolean(next.chart) || next.view === "copy" || typedIn(next.path), next.chart);  // with typing that waits it stays
  onlyOpen(openTabs().map((t) => t.path));
  if (next.view === "file" && (next.line || typedIn(next.path ?? ""))) asText(next.path ?? "", true);
  flush();
  remember();
  if (body()?.file && body()?.key === "file " + next.path && (next.line || next.near)) editing()?.show(next.line || next.near || 0, Boolean(next.line));
  if (!still) focusView();
  if (next.chart) { turn++; setBody(null); flush(); return; }
  if (next.view === "copy") { turn++; setBody(null); flush(); return; }
  void load();
  if (next.path) tell({ type: "file_shown", path: short(next.path) });
}
const focusView = (): void => {
  const now = at();
  // What is still drawn may be the file before: its keys would go there.
  if (!now || body()?.key !== now.view + " " + now.path) root.querySelector<HTMLElement>(".fv-body")?.focus(); else focusBody();
};
const focusBody = (): void => { if (tabled()) focusTable(); else if (!analysed() && body()?.file) editing()?.focus(); else if (body()?.sheet) focusText(); else root.querySelector<HTMLElement>(".fv-body")?.focus(); };
/** The keyboard is in the file, or nowhere. Not on a tab, where the arrow keys go along. */
const holds = (): boolean => { const el = document.activeElement; return el === document.body || (root.contains(el) && !el?.closest(".fv-tabs")); };
/** back: false when the panel has put something else here, which has the keyboard then. */
/** The column is open for a file or for the terminal. */
export function column(): void {
  page.toggle("fv-open", Boolean(at()) || terminalOn() || runOpen());
  window.dispatchEvent(new Event("mentat-side"));
}
export const focusFile = (): void => focusView();
function close(back = true): void {
  const path = at()?.path;
  if (path === undefined) return;
  if (at()?.card) tell({ type: "diff_shown", id: "" });
  turn++;
  setAt(null); setBody(null);
  flush();
  column();
  remember();
  left(path);
  if (back) (before instanceof HTMLElement && before !== document.body && before.isConnected && before.offsetParent ? before : document.getElementById("input"))?.focus({ preventScroll: true });
}
// ---- Its tabs ----

const toTab = (t: Tab | undefined, still = false): void => { if (t && t.path !== at()?.path) go({ view: t.view, path: t.path, card: its(t), ...(t.chart ? { chart: t.chart } : {}) }, still); };
/** Its card, while that waits. The numbers start again with mentat, so the file counts too. */
const its = (t: Tab): string => (waiting.has(t.card) && short(cards.get(t.card)?.path ?? "") === short(t.path) ? t.card : "");
/** Without a path: the shown one. With the last one the column closes. */
export function closeTab(path = at()?.path ?? ""): void {
  if (!tabOf(path)) return;
  if (path.startsWith(COPY)) { copying()?.stop(); return; }
  const shown = at()?.path === path, next = take(path);
  forget(path); forgetTable(short(path)); asText(path, false); onlyOpen(openTabs().map((t) => t.path));
  if (shown) { if (next) toTab(next); else close(); } else focusView();
  left(path);
  remember();
}
/** Dropped files that take a while have a tab until they are here. */
export function showCopy(name: string): void { go({ view: "copy", path: COPY + name }, true); }
/** It goes. Whether it was looked at. stays: the next one in its place is on the way. */
export function endCopy(name: string, stays = false): boolean {
  const path = COPY + name, shown = at()?.path === path, next = discard(path);
  if (shown && !stays) { if (next) toTab(next); else close(); }
  return shown;
}
/** A new chart is done: nothing opens its tab again, what was made of it has one of its own. */
function endTab(path: string): void {
  const shown = at()?.path === path, next = discard(path);
  forget(path, true); unsaved.delete(path);
  if (shown) { if (next) toTab(next); else close(); }
  remember();
}
export const nextTab = (step: number): void => { const now = at(); if (now) toTab(beside(now.path, step)); };
export const tabAt = (n: number): void => { if (at()) toTab(openTabs()[n]); };
export const tabBefore = (): void => { if (at()) toTab(usedBefore()); };
export const tabBack = (): void => toTab(takeBack());
export const keepTab = (): void => { keep(at()?.path ?? ""); remember(); };
/** The column away and, with its tabs, back. */
export function turnColumn(): void {
  if (at() || terminalOn() || runOpen()) { closeRun(); hideTerminal(); close(); } else if (lastUsed()) toTab(lastUsed()); else if (terminalRuns()) turnTerminal();
}

/** For a reload of the page. */
const TABS = "mentat-tabs";
let ghost = false;
const unsaved = new Set<string>();  // charts of a ghost chat: they go with it
function setGhost(on: boolean): void {
  ghost = on;
  if (!on) for (const path of unsaved) { const shown = at()?.path === path, next = discard(path); forget(path, true); if (shown) { if (next) toTab(next); else close(); } }
  if (!on) { unsaved.clear(); remember(); }
}
let owed: Tab | null = null;  // its card isn't here yet
function remember(): void { if (folder) sessionStorage.setItem(TABS, JSON.stringify({ folder, on: unsaved.has(at()?.path ?? "") ? "" : at()?.path ?? "", tabs: openTabs().filter((t) => !unsaved.has(t.path) && t.view !== "copy") })); }
function backAgain(): void {
  let was: { folder?: unknown; on?: unknown; tabs?: unknown };
  try { was = obj(JSON.parse(sessionStorage.getItem(TABS) ?? "")); } catch { return; }
  if (was.folder !== folder || !Array.isArray(was.tabs) || openTabs().length) return;
  setAll(was.tabs.map(obj).flatMap((t): Tab[] => {
    const chart = chartOf(t.chart);
    if (t.view === "chart") return chart ? [{ path: chartKey(chart), view: "chart", card: "", keep: true, chart }] : [];
    return [{ path: str(t.path), view: t.view === "change" ? "change" : "file", card: str(t.card), keep: t.keep === true }];
  }));
  const shown = tabOf(str(was.on));
  if (!shown || (page.contains("side-open") && !terminalOn())) return;
  if (shown.card && !its(shown)) owed = shown; else toTab(shown, true);
}

/** line: marked and brought into view. */
export function openFile(path: string, line = 0): void { if (path) go({ view: "file", path, line, near: line }); }
export function openChange(path: string): void { go({ view: "change", path }); }
/** The open file, as the project names it. "" when there is none. */
export const openPath = (): string => { const now = at(); return now && !now.chart ? short(now.path) : ""; };
/** A file or a chart is open. */
export const columnUsed = (): boolean => Boolean(at());
/** The change of the open file, or all of it, at the same place. */
function turnTo(view: "file" | "change", line = 0): void {
  const now = at(), sheet = body()?.sheet;
  if (now && now.view !== view) go({ ...now, view, line: 0, near: line || (sheet ? topLine(sheet) : editing()?.top() ?? 0) });
}
function toEditor(): void { const now = at(); if (now) post({ type: "editor_open", path: now.path }); }

// ---- What it shows ----

async function load(): Promise<void> {
  const now = at(), mine = ++turn;
  if (!now || now.chart || now.view === "copy") return;
  const key = now.view + " " + now.path;
  const show = (b: Omit<Body, "key">): void => {
    if (mine !== turn) return;
    const was = body(), same = was?.key === key ? was : undefined, held = holds();
    if (same && tabled()) { setBody({ ...b, key }); flush(); readAgain(); return; }
    if (same && analysed()) { setBody({ ...b, key }); flush(); openAgain(); return; }
    if (same?.file && b.file) { give(now.path, b.file.got); return; }
    if (same?.sheet && b.sheet && same.sheet.texts.join("\n") === b.sheet.texts.join("\n")) return;
    if (!same) lines = new Map();
    setBody({ ...b, key });
    flush();
    if (b.sheet && same?.sheet) stayAt(same.sheet, b.sheet); else if (b.sheet) startAt(b.sheet, now.near ? b.sheet.row(now.near) : 0);
    if (held && !same) focusView();
  };
  if (now.view === "file") {
    await calm(now.path);
    const saves = savesOf(now.path), wait = ask<{ text?: string; more?: boolean; chart?: boolean; analysis?: boolean; picture?: string; rev?: string; locked?: string }>({ type: "file", path: now.path }), list = loadChanges(), got = await wait;
    await calm(now.path);  // a save that this answer already shows
    if (mine !== turn) return;
    if (saves !== savesOf(now.path)) { void load(); return; }  // from before a save
    if (got.text !== undefined) show({ file: { path: now.path, got: { ...got, text: got.text } }, more: got.more ?? false, chart: got.chart, analysis: got.analysis });
    else if (got.picture?.startsWith("data:image/")) show({ picture: got.picture });
    else {
      const kept = gone(now.path, got.why ?? "");
      await list;
      if (mine !== turn) return;
      if (kept && kept !== "open") show({ file: { path: now.path, got: kept } });
      else if (!kept && changeOf(now.path)?.state === "deleted") { turnTo("change"); return; }  // what it was
      else if (!kept) show({ why: got.why || "That file can't be shown here.", chart: got.chart });
    }
    await list;
    await loadMarks();
  } else {
    const wait = now.card ? { diff: cards.get(now.card)?.diff, why: "" } : ask<{ diff?: string }>({ type: "change", path: now.path });
    void loadChanges();
    const got = await wait;
    const rows = parseDiff(got.diff ?? "");
    show(rows.length ? { sheet: diffSheet(rows, now.path) } : { why: got.why || (/^(Binary files|GIT binary)/m.test(got.diff ?? "") ? "This change isn't text." : /^((new|deleted) file mode |@@ -0,0 \+1,0 @@)/m.test(got.diff ?? "") ? "An empty file." : got.diff ? "No line changed, only the file's name or rights." : "Nothing changed in this file.") });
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
  const mine = ++listed, got = await ask<{ files?: Change[] }>({ type: "changes" });
  if (mine !== listed) return;  // a newer answer came first
  setChanges(got.files ?? []);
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

/** Large: the chat beside it is only as wide as it needs (left.css). It lasts for a reload, as the sides do (Left.tsx). */
const LARGE = "mentat-large";
const [large, setLarge] = createSignal(false);
function setSize(on: boolean): void {
  setLarge(on); flush();
  page.toggle("fv-large", on);
  sessionStorage.setItem(LARGE, on ? "1" : "0");
  window.dispatchEvent(new Event("resize"));  // the rail beside the chat goes along
}

/** The same file as a table or as its text. */
function turnText(path: string, on: boolean): void { asText(path, on); pressed = on ? "" : path; if (on) void load(); focusView(); }
let pressed = "";  // the person asked for this table
/** It can't be read as a table, or as an analysis: its text, or why when it has none. */
function noTable(path: string, why: string): void {
  if (body()?.key !== "file " + path) return;
  if (!body()?.file) setBody((b) => b && { ...b, why }); else if (pressed === path) notice({ text: why, level: "warn" });
  pressed = "";
  asText(path, true);
  if (holds()) focusView();
}

const nameOf = (path: string): string => path.split(/[\\/]/).pop() || path;
const folderOf = (path: string): string => path.split(/[\\/]/).slice(0, -1).join("/") || (path.startsWith("/") ? "/" : "");
const Stats = (p: { added: number; removed: number }): JSX.Element =>
  <span class="fv-stats"><span class="stat-add">{p.added ? "+" + p.added : ""}</span><span class="stat-del">{p.removed ? "−" + p.removed : ""}</span></span>;

const Button = (p: { icon: FileIconName; tip: string; on?: boolean; word?: string; cls?: string; press: () => void }): JSX.Element =>
  <button type="button" class={["fv-btn", p.cls]} aria-label={p.word ?? p.tip.split(/\n| \(/)[0]} aria-pressed={p.on === undefined ? undefined : p.on ? "true" : "false"} data-tip={p.tip} onClick={() => p.press()}>
    <FileIcon name={p.icon} /><Show when={p.word}><span>{p.word}</span></Show></button>;

/** What is different in the file on screen: what a card asks for, or what git says. */
function change(at: At) {
  const asks = cards.get(at.card);
  if (!asks) return changeOf(at.path);
  const rows = parseDiff(asks.diff), n = (kind: string) => rows.filter((r) => r.kind === kind).length;
  return { state: /^@@ -0,0 /m.test(asks.diff) ? "new" as const : "edited" as const, added: n("add"), removed: n("del") };
}
/** Its change or the whole file. Without a choice it is out of sight and keeps its place, so the tabs stay where they are. */
const Turn = (p: { at: At }): JSX.Element => {
  const choice = createMemo(() => { const c = change(p.at); return Boolean(c && c.state !== "deleted" && !(p.at.card && c.state === "new")); });
  return <span class={["fv-turn", { none: !choice() }]} inert={!choice()} role="group" aria-label="What to show">
    <Button icon="change" tip="Change" on={p.at.view === "change"} press={() => turnTo("change")} />
    <Button icon="whole" tip="Whole file" on={p.at.view === "file"} press={() => turnTo("file")} /></span>;
};
/** Where the file is, and how much is different. */
function PathRow(p: { at: At }): JSX.Element {
  const folders = () => folderOf(short(p.at.path)).split("/").filter(Boolean).join(" / ");
  return <div class="fv-path"><span class="fv-title"><Show when={analysed() !== p.at.path && folders()}><span><bdi>{folders()} /</bdi></span></Show><b>{(analysed() === p.at.path && analysisName(p.at.path)) || nameOf(p.at.path)}</b></span>
    <Show when={change(p.at)}>{(c) => <Stats added={c().added} removed={c().removed} />}</Show>
    <Show when={tabled() === p.at.path && sizeOf(short(p.at.path))}>{(size) => <span class="fv-many">{size()}</span>}</Show>
    <Show when={analysed() === p.at.path && p.at.path} keyed>{(tab) => <RunIt tab={tab} path={short(tab)} keep={keepTab} />}</Show>
    <Show when={(body()?.chart || body()?.analysis) && (body()?.file || texts().has(p.at.path)) && body()?.key === "file " + p.at.path}><span class="fv-turn" role="group" aria-label="How to show it">
      <Button icon={body()?.analysis ? "histogram" : "table"} tip={body()?.analysis ? "Charts" : "Table"} on={!texts().has(p.at.path)} press={() => turnText(p.at.path, false)} />
      <Button icon="text" tip="Text" on={texts().has(p.at.path)} press={() => turnText(p.at.path, true)} /></span></Show>
    <Show when={body()?.chart && body()?.key === "file " + p.at.path}><Button icon="chart" tip="Chart this file" press={() => post({ type: "chart_show", chart: { path: short(p.at.path), what: {}, head: "New chart" } })} /></Show>
  </div>;
}

const Large = (p: { tip: string }): JSX.Element => <Button icon="large" tip={p.tip} on={large()} cls="fv-big" press={() => setSize(!large())} />;
const Page = (): JSX.Element => <><Show when={at()}>{(now) => <>
  <Tabs on={now().path} gone={(path) => changeOf(path)?.state === "deleted"} tip={(path) => (path.startsWith(COPY) ? nameOf(path) : short(path))} go={toTab} close={closeTab}>
    <NewsSign cls="fv-btn tm-sign" lit />
    <Turn at={now()} />
    <Large tip="More room for the file" />
    <Button icon="close" tip={now().view === "file" ? "Close" : "Close (Esc)"} press={close} />
  </Tabs>
  <Show when={now().view !== "copy"} fallback={<CopyPage />}><Show when={!now().chart}><PathRow at={now()} /></Show>
  <div class="fv-body" tabindex="-1">
    <Show when={now().chart} keyed>{(c) => <ChartTab id={chartKey(c)} chart={c} end={() => endTab(chartKey(c))} />}</Show>
    <Show when={tabled()} keyed>{(path) => <DataTable path={short(path)} name={nameOf(path)} fails={(why) => noTable(path, why)} />}</Show>
    <Show when={analysed()} keyed>{(tab) => <AnalysisView tab={tab} path={short(tab)} fails={(why) => noTable(tab, why)} keep={keepTab} at={(again) => { openAgain = again; }} />}</Show>
    <Show when={!tabled() && !analysed() && body()?.file} keyed>{(file) => <Text path={file.path} got={file.got} line={now().line} near={now().near} more={body()?.more ?? false} onType={keepTab}
      ready={() => { mark(file.path, lines); hold(); if (holds()) focusView(); }} onMark={(line) => turnTo("change", line)} />}</Show>
    <Show when={body()?.sheet}>{(sheet) => <FileText sheet={sheet()} name={nameOf(now().path)} />}</Show>
    <Show when={body()?.picture}>{(src) => <div class="fv-picture"><img src={src()} alt={nameOf(now().path)} /></div>}</Show>
    <Show when={!tabled() && body()?.why}>{(why) => <div class="fv-why"><p>{why()}</p><Show when={!body()?.sheet}><Button icon="editor" tip="Opens this file there" word="Open in my editor" cls="fv-edit" press={toEditor} /></Show></div>}</Show>
  </div></Show></>}</Show><TerminalPane><Show when={!at()}><Large tip="More room" /></Show><NewsSign cls="fv-btn tm-sign" lit /></TerminalPane><RunPage><Large tip="More room for the files" /><NewsSign cls="fv-btn tm-sign" lit /></RunPage></>;

function key(e: KeyboardEvent): void {
  const now = at(), mine = e.target instanceof Node && root.contains(e.target);
  if (!now || e.defaultPrevented || inTerminal() || runOpen() || page.contains("set-open") || !(mine || e.target === document.body)) return;
  let used = true;
  // In a file Esc closes only what lies over the text: hands that know vi press it all the time.
  if (e.key === "Escape") { if (now.view === "file") used = editing()?.escape() || mine; else if (closeFind()) { /* it did it */ } else close(); }
  else if (!mine) used = false;
  else if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && isKey(e, "f")) { if (body()?.sheet) openFind(); else if (editing()) editing()?.find(); else used = false; }
  else used = false;
  if (used) { e.preventDefault(); e.stopImmediatePropagation(); }
}

/** The shown card is over without a yes: its change is nothing to go back to. */
function overCard(): void {
  const path = at()?.path ?? "";
  if (tabOf(path)?.keep) { go({ view: "file", path }, true); return; }
  const next = take(path);
  if (next) toTab(next, true); else close(false);
}
/** The files with a change that waits for a yes. */
const hold = (): void => { const its = new Set([...waiting].map((id) => short(cards.get(id)?.path ?? ""))); asked((path) => its.has(short(path))); };
let soon = 0;
const again = (): void => { clearTimeout(soon); if (at()) soon = window.setTimeout(() => void load(), 120); };
/** Another project. */
function leave(): void { forgetAll(); onlyOpen([]); cards.clear(); worktree = ""; folder = ""; drop(); close(); drop(); setAll([]); setTexts(new Set<string>()); flush(); }
async function askFolder(): Promise<void> {
  const now = str((await ask<{ now?: string }>({ type: "projects" })).now);
  if (folder && now !== folder) leave();
  const first = !folder;
  folder = now;
  if (first) backAgain();
}

export function mountFiles(): void {
  root.id = "fileView";
  root.className = "ov";  // the column's own frame and place (panel.css)
  root.role = "region";
  root.ariaLabel = "File";
  document.body.append(root);
  render(Page, root);
  document.addEventListener("keydown", key, true);
  mountRun({ moved: () => { again(); void loadChanges(); }, column });
  if (sessionStorage.getItem(LARGE) === "1") setSize(true);
  // Whatever the panel opens in the column takes it over (Side.ts, showRight).
  new MutationObserver(() => { if (!page.contains("fv-open") && (at() || terminalOn() || runOpen())) { closeRun(false); hideTerminal(); close(false); } }).observe(document.body, { attributeFilter: ["class"] });
  window.addEventListener("focus", again);  // back from the editor, where the file may have changed

  local("open_file", (m) => openFile(str(m.path), num(m.line) > 1 ? num(m.line) : 0));  // a link without a line says 1
  local("chart_show", (m) => { const chart = chartOf(m.chart); if (!chart) return; const path = chartKey(chart); if (ghost) unsaved.add(path); go({ view: "chart", path, chart }); });  // also the shown one: its file may be another by now
  local("show_diff", (m) => { const c = cards.get(card(m)); if (c) go({ view: "change", path: c.path, card: card(m) }); });
  local("approval", (m) => {  // only looked at: yes, and the change is about to be the file's; no, and it is nothing
    waiting.delete(card(m)); hold();
    if (at()?.card && at()?.card === card(m)) { if (m.approved) setAt((x) => x && { ...x, card: "" }); else overCard(); flush(); }
    return false;
  });
  const answered = (m: Msg): void => { if (m.id === undefined) waiting.clear(); else waiting.delete(card(m)); hold(); };
  const keep: Record<string, (m: Msg) => void> = {
    approve_edit: (m) => { cards.set(card(m), { id: m.id, path: str(m.path), diff: str(m.diff) }); waiting.add(card(m)); hold(); for (const id of [...cards.keys()].slice(0, -20)) cards.delete(id); },
    worktree: (m) => { worktree = str(m.path); again(); },
  };
  for (const [type, on] of Object.entries(keep)) hear(type, on);
  hear("restored", (m) => { waiting.clear(); hold(); for (const e of Array.isArray(m.run) ? m.run.map(obj) : []) keep[str(e.type)]?.({ ...e, type: str(e.type) }); again(); if (owed && !at()) toTab(owed, true); owed = null; });  // after a reload the run comes in one piece
  for (const type of ["done", "error", "cancelled", "skipped", "card_answered"]) hear(type, answered);
  for (const type of ["cancelled", "skipped", "card_answered"]) hear(type, (m) => { if (at()?.card && (m.id === undefined || card(m) === at()?.card)) overCard(); });
  for (const type of ["open_path", "rules_file", "presets_file"]) hear(type, (m) => { openFile(str(m.path), num(m.line)); if (m.reset) notice({ text: "mentat's rules are the built-in ones again." }); });
  hear("file_saved", () => void loadChanges().then(loadMarks));
  hear("edit", again); hear("done", again); hear("cancelled", again);
  hear("ready", (m) => { setGhost(m.incognito === true); void askFolder(); });
  hear("incognito", (m) => setGhost(m.on === true));
  hear("project", (m) => { listed++; waiting.clear(); leave(); folder = str(m.path); });
}
