// What one run changed, all files on one page beside the chat, a tick on each: the ticked ones go back to what they were, or
// come again. It opens from the button behind "Done" (panel/views/Notes.tsx) and lies over what is open there. mentat reads and
// moves the files (runundo.py); each answer is the whole list as it is then.
import { createMemo, createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import { parseDiff } from "../shared/filediff";
import { isChord } from "../shared/Keycap";
import { FileIcon } from "./fileicons";
import { diffSheet } from "./filesheet";
import { Row, SHORT } from "./FileText";
import { TypeIcon } from "./filetypes";
import { hear, local, post, tell } from "./host";
import type { Msg } from "./host";
import { No, Yes } from "./YesNo";

/** at: as the run left it, as it was before, changed by someone since, or never kept. */
interface Its { path: string; state: string; at: "now" | "was" | "other" | "big"; diff: string; added: number; removed: number; sizes: readonly number[]; hidden: boolean }

const FEW = 10;  // more files than this come folded
const PIECE = 60, LINE = 19;  // lines drawn at once, and px of one (files.css)
const [run, setRun] = createSignal(""), [again, setAgain] = createSignal(false);  // the message that began it; again: bring back what was undone
const [files, setFiles] = createSignal<readonly Its[] | null>(null), [gap, setGap] = createSignal(false), [why, setWhy] = createSignal("");
const [off, setOff] = createSignal<ReadonlySet<string>>(new Set()), [turned, setTurned] = createSignal<ReadonlySet<string>>(new Set());  // unticked; folded or unfolded by hand
const [waits, setWaits] = createSignal<readonly string[]>([]);  // asked to go back, no answer yet
let box: HTMLElement | undefined, page: HTMLDivElement | undefined, before: Element | null = null, moved = (): void => {}, column = (): void => {};

export const runOpen = (): boolean => Boolean(run());
const can = (f: Its): boolean => f.at === (again() ? "was" : "now");
const ticked = (f: Its): boolean => can(f) && !off().has(f.path);
const chosen = (): readonly Its[] => (files() ?? []).filter(ticked);
const either = (): boolean => { const all = files() ?? []; return all.some((f) => f.at === "now") && all.some((f) => f.at === "was"); };
const verb = (): string => (again() ? "Redo" : "Undo");
const count = (n: number): string => (n === 1 ? "1 file" : n + " files");

// ---- Open, answered, closed ----

const ask = (): void => post({ type: "run_changes", mid: run() });
function open(mid: string): void {
  if (!mid || mid === run()) { closeRun(); return; }  // its button again
  if (!run()) before = document.activeElement;
  setRun(mid); setFiles(null); setGap(false); setWhy(""); setOff(new Set<string>()); setTurned(new Set<string>()); setWaits([]);
  flush();
  column();
  tell({ type: "run_shown", mid });
  page?.focus({ preventScroll: true });
  ask();
}
/** back: the keyboard goes where it was. */
export function closeRun(back = true): void {
  if (!run()) return;
  setRun(""); setFiles(null); flush();
  column();
  tell({ type: "run_shown", mid: "" });
  if (back) (before instanceof HTMLElement && before !== document.body && before.isConnected && before.offsetParent ? before : document.getElementById("input"))?.focus({ preventScroll: true });
}
const str = (x: unknown): string => (typeof x === "string" ? x : ""), num = (x: unknown): number => (typeof x === "number" ? x : 0), list = (x: unknown): readonly unknown[] => (Array.isArray(x) ? x : []);
function fileOf(x: unknown): Its {
  const f = Object.fromEntries(Object.entries(typeof x === "object" && x ? x : {})), at = str(f.at);
  return { path: str(f.path), state: str(f.state), at: at === "now" || at === "was" || at === "big" ? at : "other", diff: str(f.diff), added: num(f.added), removed: num(f.removed), sizes: list(f.sizes).map(num), hidden: f.hidden === true };
}
function answered(m: Msg): void {
  if (m.done) moved();
  if (!run() || m.mid !== run() || m.brief) return;
  const is = list(m.files).map(fileOf), asked = waits(), first = !files();
  if (asked.length && !m.why && asked.every((p) => list(m.done).includes(p))) { closeRun(); return; }
  if (asked.length && !m.done && !m.why) return;  // the list as it was before: the answer to the undo is still to come
  if (first) setAgain(is.some((f) => f.at === "was"));
  setFiles(is); setGap(m.gap === true); setWhy(str(m.why)); setWaits([]);
  flush();
}
function move(): void {
  const paths = chosen().map((f) => f.path);
  if (!paths.length || waits().length) return;
  setWaits(paths); setWhy(""); flush();
  post({ type: "run_undo", mid: run(), paths, forward: again() });
}
function turn(): void { setAgain((x) => !x); setOff(new Set<string>()); flush(); }

// ---- One file ----

const flip = (all: ReadonlySet<string>, path: string): ReadonlySet<string> => { const to = new Set(all); if (!to.delete(path)) to.add(path); return to; };
const nameOf = (path: string): string => path.split("/").pop() || path;
const folderOf = (path: string): string => path.split("/").slice(0, -1).join("/");
const size = (n: number): string => (n < 1000 ? n + " B" : n < 1e6 ? (n / 1e3).toFixed(1) + " KB" : (n / 1e6).toFixed(1) + " MB");
/** Instead of how much changed: why it stays, or what there is to say about a file without lines. */
function says(f: Its): string {
  if (f.at === "big") return "Too big";
  if (f.at === "other") return "Changed after the run";
  if (!can(f)) return again() ? "Not undone" : "Undone already";
  if (f.hidden) return "Holds keys";
  return f.diff || !f.sizes.some(Boolean) ? "" : f.state === "new" ? size(f.sizes[1] ?? 0) : f.state === "deleted" ? size(f.sizes[0] ?? 0) : f.sizes.map(size).join(" → ");
}

const Tick = (p: { is: "on" | "off" | "some"; name: string; can: boolean; press: () => void }): JSX.Element =>
  <button type="button" class={["pc-tick", p.is, { none: !p.can }]} role="checkbox" aria-checked={p.is === "on" ? "true" : p.is === "some" ? "mixed" : "false"} aria-label={p.name} disabled={!p.can} onClick={() => p.press()}>
    <FileIcon name={p.is === "some" ? "some" : "tick"} /></button>;
const Stats = (p: { added: number; removed: number }): JSX.Element =>
  <span class="fv-stats"><Show when={p.added}><span class="stat-add">+{p.added}</span></Show><Show when={p.removed}><span class="stat-del">−{p.removed}</span></Show></span>;

/** Its lines, in pieces: one that is far from the view only keeps its place, so a page of 100 files opens at once. */
const Lines = (p: { f: Its }): JSX.Element => {
  const sheet = createMemo(() => diffSheet(parseDiff(p.f.diff), p.f.path));
  const pieces = createMemo(() => Array.from({ length: Math.ceil(sheet().texts.length / PIECE) }, (_, i) => i));
  return <div class="pc-rows" style={{ "--digits": sheet().digits + "ch", "min-width": `calc(${2 * sheet().digits + Math.min(sheet().wide, SHORT)}ch + 72px)` }}>
    <For each={pieces()}>{(i) => {
      let el: HTMLDivElement | undefined;
      const [near, setNear] = createSignal(i === 0), from = i * PIECE, to = () => Math.min(from + PIECE, sheet().texts.length);
      onSettled(() => {
        if (!el || untrack(near)) return undefined;
        const seen = new IntersectionObserver((all) => { if (all.some((e) => e.isIntersecting)) { seen.disconnect(); setNear(true); flush(); } }, { root: page ?? null, rootMargin: "800px" });
        seen.observe(el);
        return () => seen.disconnect();
      });
      return <div ref={(e) => { el = e; }} style={{ height: (to() - from) * LINE + "px" }}><Show when={near()}>
        <For each={Array.from({ length: to() - from }, (_, n) => from + n)}>{(n) => <Row i={n} hits={[]} now={undefined} breaks={[]} fit={0} flat sheet={sheet()} name={p.f.path} />}</For></Show></div>;
    }}</For></div>;
};

const File = (p: { f: Its }): JSX.Element => {
  const lines = () => Boolean(p.f.diff) && p.f.at !== "big" && p.f.added + p.f.removed > 0;
  const shown = () => lines() && (can(p.f) && (files()?.length ?? 0) <= FEW) !== turned().has(p.f.path);
  const fold = (): void => { setTurned((x) => flip(x, p.f.path)); flush(); };
  return <><div class={["pc-file", { stays: !can(p.f) }]}>
    <Tick is={ticked(p.f) ? "on" : "off"} can={can(p.f)} name={p.f.path} press={() => { setOff((x) => flip(x, p.f.path)); flush(); }} />
    <button type="button" class="pc-name" disabled={!lines()} aria-expanded={lines() ? (shown() ? "true" : "false") : undefined} onClick={fold}>
      <TypeIcon path={p.f.path} /><span class={["pc-file-name", p.f.state]}>{nameOf(p.f.path)}</span><em><bdi>{folderOf(p.f.path)}</bdi></em>
      <Show when={says(p.f)} fallback={<Stats added={p.f.added} removed={p.f.removed} />}>{(it) => <span class="pc-says">{it()}</span>}</Show>
      <i class="pc-fold"><Show when={lines()}><FileIcon name={shown() ? "fold" : "folded"} /></Show></i></button>
  </div><Show when={shown()}><Lines f={p.f} /></Show></>;
};

// ---- The page ----

/** In the column (Files.tsx), whose size button is its child. */
export const RunPage = (p: { children: JSX.Element }): JSX.Element => <Show when={run()}><section class="pc" ref={(el) => { box = el; }} aria-label={verb() + " a run"}>
  <div class="fv-head"><div class="fv-tabs"><h2 class="fv-tab" aria-selected="true"><FileIcon name={again() ? "redo" : "undo"} /><span>{verb()} run</span></h2></div>
    <button type="button" class={["fv-btn pc-turn", { none: !either() }]} disabled={!either()} aria-label={again() ? "Undo instead" : "Redo instead"} data-tip={again() ? "Undo the others" : "Redo what is undone"} onClick={turn}><FileIcon name={again() ? "undo" : "redo"} /></button>
    {p.children}
    <button type="button" class="fv-btn" aria-label="Close" data-tip="Close (Esc)" onClick={() => closeRun()}><FileIcon name="close" /></button></div>
  <div class="pc-top"><Show when={files()}>{(all) => {
    const some = () => all().some(can), full = () => all().filter(can).length === chosen().length;
    return <><Tick is={!chosen().length ? "off" : chosen().length === all().length ? "on" : "some"} can={some()} name="All files" press={() => { setOff(full() ? new Set(all().map((f) => f.path)) : new Set<string>()); flush(); }} />
      <span>{verb()} {chosen().length} of {count(all().length)}</span><Stats added={chosen().reduce((n, f) => n + f.added, 0)} removed={chosen().reduce((n, f) => n + f.removed, 0)} /></>;
  }}</Show></div>
  <div class="pc-page" tabindex="0" role="region" aria-label="Changed files" ref={(el) => { page = el; }}><div class="pc-all">
    <Show when={gap()}><div class="pc-file stays"><span class="pc-says">Some changes by commands weren't kept</span></div></Show>
    <For each={files() ?? []} keyed={(f) => f.path}>{(f) => <File f={f()} />}</For></div></div>
  <div class="pc-foot"><span class="pc-why" role="alert">{why()}</span><span class="yns"><No tip="Close" press={closeRun} />
    <Yes tip={`${verb()} the ticked files`} icon={again() ? "redo" : "undo"} chord word={count(chosen().length)} disabled={!chosen().length || waits().length > 0} press={move} /></span></div>
</section></Show>;

function key(e: KeyboardEvent): void {
  const mine = e.target instanceof Node && Boolean(box?.isConnected && box.contains(e.target)), css = document.body.classList;
  if (!run() || e.defaultPrevented || css.contains("set-open") || !(mine || e.target === document.body)) return;
  if (e.key === "Escape") closeRun(); else if (mine && isChord(e)) { if (!e.repeat) move(); } else return;
  e.preventDefault(); e.stopImmediatePropagation();
}

/** on.moved: files on the disk are others now. on.column: whether the column is open has changed. */
export function mountRun(on: { moved: () => void; column: () => void }): void {
  moved = on.moved; column = on.column;
  document.addEventListener("keydown", key, true);
  local("open_run", (m) => open(str(m.mid)));
  hear("run_changes", answered);
  for (const type of ["restored", "cleared", "rewound", "project"]) hear(type, () => closeRun(false));
  const fresh = (): void => { if (run() && files() && !waits().length) ask(); };  // a file may have changed meanwhile
  for (const type of ["done", "cancelled", "file_saved"]) hear(type, fresh);
  window.addEventListener("focus", fresh);
}
