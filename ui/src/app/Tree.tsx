// The project's files as a tree, on the left in the place of the chats: all of them ("Files") or the changed ones
// ("Changes"). A click opens a file beside the chat, and the tree stays. mentat may change files meanwhile: the row under
// the mouse, or the one with the keyboard, keeps its place.
import { createMemo, createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import { LineIcon } from "../shared/chat/icons";
import type { Change } from "./FileList";
import { openChange, openFile, openPath } from "./Files";
import { FolderIcon, TypeIcon } from "./filetypes";
import { ask, hear, post, tell } from "./host";
import { above, hold, matching, treeRows } from "./treeRows";
import type { State, TreeRow } from "./treeRows";

export type Mode = "files" | "changes";
interface Listing { files: readonly string[]; changed: readonly string[] }  // files: with the deleted ones
interface Kept { mode: Mode | ""; folders: [string, boolean][]; from: number }

const ROW = matchMedia("(pointer: coarse)").matches ? 30 : 24, DEEP = 5, STEP = 12, KEEP = "mentat-tree";  // a row's height and the indent of a level (tree.css)
const TIP: Record<State, string> = { new: "New", edited: "Edited", deleted: "Deleted", renamed: "Renamed" };

const [mode, setMode] = createSignal<Mode | "">("");
const [listing, setListing] = createSignal<Listing | null>(null);  // what the rows are made of. null: not answered yet
const [states, setStates] = createSignal<ReadonlyMap<string, State>>(new Map());  // the changed files, always the newest answer
const [cut, setCut] = createSignal(false), [where, setWhere] = createSignal(""), [why, setWhy] = createSignal("");
const [turned, setTurned] = createSignal<ReadonlyMap<string, boolean>>(new Map());  // folders that were opened or closed by hand
const [typed, setTyped] = createSignal("");
const [from, setFrom] = createSignal(0), [high, setHigh] = createSignal(0);  // the first row, and the room for rows in px
const [at, setAt] = createSignal("");  // the row that has or had the keyboard
let box: HTMLDivElement | undefined, find: HTMLInputElement | undefined, leave: () => void = () => {};
let start = 0;  // where the list stood before a reload
let over = "", before = 0;  // the row under the mouse, and where the list stood before typing
let late: Listing | null = null, want = "";  // files and an opened file that wait until the mouse has left, since they would move that row

export const treeMode = mode;
/** How many files differ from the last commit. */
export const changedCount = (): number => states().size;
const pathsOf = (l: Listing | null): readonly string[] => (mode() === "changes" ? l?.changed : l?.files) ?? [];
const rowsOf = (l: Listing | null): TreeRow[] => {
  if (!mode()) return [];
  const hand = turned(), usual = mode() === "changes";
  return typed().trim() ? treeRows(matching(pathsOf(l), typed()), () => true) : treeRows(pathsOf(l), (p) => hand.get(p) ?? usual);
};
const rows = createMemo(() => rowsOf(listing()));
const marked = createMemo(() => (mode() === "files" ? above(states().keys()) : new Set<string>()));  // in Changes it would be every folder
const fits = createMemo(() => Math.max(1, Math.floor(high() / ROW) - (cut() && mode() === "files" ? 1 : 0)));
const most = (): number => Math.max(0, rows().length - fits());
const shown = createMemo(() => { const a = Math.min(from(), most()); return rows().slice(a, a + fits()).map((r, i) => ({ r, i: a + i })); });
/** The folder of what is on top, when its own row is out of view: it lies over the first row. */
const roof = createMemo(() => {
  const first = shown()[1];
  if (!first || !shown()[0]?.i || first.r.parent < 0 || first.r.parent >= first.i - 1) return undefined;
  return rows()[first.r.parent];
});
/** The row that Tab goes to: one that is in view. */
const tab = createMemo(() => { const its = shown(); return (its.find(({ r }) => r.path === at()) ?? its[roof() ? 1 : 0])?.r.path; });
/** The folder of the open file: its line is stronger. */
const near = createMemo(() => { const p = openPath(), f = rows().find((r) => r.path === p && !r.folder); return f && f.parent >= 0 ? rows()[f.parent] : undefined; });
const first = (): string => rows().find((r) => !r.folder)?.path ?? "";  // what Enter opens while a name is typed

// ---------- moving ----------

const keep = (): void => { sessionStorage.setItem(KEEP, JSON.stringify({ mode: mode(), folders: [...turned()], from: typed() ? before : from() } satisfies Kept)); };
function scroll(to: number): void { still(() => setFrom(Math.max(0, Math.min(to, most())))); keep(); }
/** The keyboard stays in the tree when a change takes its row out of view. */
function still(change: () => void): void {
  const had = box?.contains(document.activeElement);
  change(); flush();
  if (!had || (document.activeElement !== box && box?.contains(document.activeElement))) return;
  (box?.querySelector<HTMLElement>(`[data-path="${CSS.escape(at())}"]`) ?? box)?.focus({ preventScroll: true });
}
/** Into view, and no further than needed. middle: from elsewhere, so with something around it. */
function see(path: string, middle = false): void {
  const i = rows().findIndex((r) => r.path === path), a = Math.min(from(), most()), top = a + (roof() ? 1 : 0);
  if (i < 0 || (i >= top && i < a + fits())) return;
  scroll(middle ? i - Math.floor(fits() / 2) : i < top ? i - (i && (rows()[i]?.parent ?? -1) >= 0 ? 1 : 0) : i - fits() + 1);
}
function focus(path: string): void {
  setAt(path); flush(); see(path);
  box?.querySelector<HTMLElement>(`[data-path="${CSS.escape(path)}"]`)?.focus({ preventScroll: true });
}
const under = (): string => (box?.matches(":hover") ? over : "");
/** New files. The row that the person is at stays where it is; if it can't, they wait for the mouse to leave. */
function calmly(next: Listing): void {
  const held = under() || (box?.contains(document.activeElement) ? at() : "") || shown()[0]?.r.path || "";
  const slot = shown().findIndex(({ r }) => r.path === held), was = Math.min(from(), most()), its = untrack(() => rowsOf(next));
  const to = slot < 0 ? was : hold(its, held, slot, fits(), was);
  if (under() && slot >= 0 && its[to + slot]?.path !== held) { late = next; return; }
  late = null;
  still(() => { setListing(next); setFrom(to); });
}
/** A row of several folders turns all of them, so that it stays as it is when mentat adds a file beside one. */
function turn(r: TreeRow): void {
  const its = r.path.split("/"), n = r.name.split("/").length;
  setTurned((was) => { const now = new Map(was); for (let i = 0; i < n; i++) now.set(its.slice(0, its.length - i).join("/"), !r.open); return now; });
  setAt(r.path); flush();
  scroll(from());
}
function type(text: string): void {
  if (text && !typed()) before = from();
  setTyped(text); flush();
  setFrom(text ? 0 : Math.min(before, most())); flush();
}

// ---------- what a click or a key does ----------

export function showTree(to: Mode | ""): void {
  setMode(to); setTyped(""); if (late) setListing(late); late = null; over = want = ""; flush();
  setFrom(0); flush(); keep();
  if (!to) return;
  busy = load();
  reveal(openPath());
}
function press(r: TreeRow): void {
  if (r.folder) { if (!typed()) turn(r); return; }
  setAt(r.path); flush();
  leave();
  if (mode() === "changes" || states().get(r.path) === "deleted") openChange(r.path); else openFile(r.path);
}
/** The open file, wherever it was opened from. With the mouse in the tree it waits: the rows would move away under it. */
function reveal(path: string): void {
  want = "";
  if (!mode() || typed() || !path || !pathsOf(listing()).includes(path)) return;
  if (under()) { if (path !== at()) want = path; return; }
  const its = above([path]), hand = new Map(turned());
  for (const f of its) if (!(hand.get(f) ?? mode() === "changes")) hand.set(f, true);
  setTurned(hand); setAt(path); flush();
  see(path, true);
}
/** Keys on the left side: true when the tree took it. */
export function treeKey(e: KeyboardEvent): boolean {
  if (!mode() || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return false;
  const its = e.target instanceof HTMLElement && box?.contains(e.target) ? e.target.closest<HTMLElement>("[data-path]")?.dataset.path ?? at() : at();
  const list = rows(), i = list.findIndex((r) => r.path === its), now = list[i], page = Math.max(1, fits() - 1);
  const top = (): number => Math.min(from(), most()) + (roof() ? 1 : 0);
  const go = (to: number): true => { const r = list[Math.max(0, Math.min(to, list.length - 1))]; if (r) focus(r.path); return true; };
  if (e.target === find) {
    if (e.key === "Escape" && typed()) { type(""); if (find) find.value = ""; return true; }
    if (e.key === "ArrowUp") { document.querySelector<HTMLElement>("#left .l-acts [aria-pressed=true]")?.focus(); return true; }
    if (e.key === "ArrowDown") return go(typed() ? list.findIndex((r) => !r.folder) : top());
    if (e.key === "Enter") { const r = list.find((x) => !x.folder); if (typed() && r) press(r); return true; }
    return false;
  }
  if (!(e.target instanceof Node) || !box?.contains(e.target)) return false;
  if (!now) return e.key.startsWith("Arrow") && go(top());  // its row has gone
  switch (e.key) {
    case "ArrowDown": return go(i + 1);
    case "ArrowUp": if (i) return go(i - 1); find?.focus(); return true;
    case "PageDown": return go(i + page);
    case "PageUp": return go(i - page);
    case "Home": return go(0);
    case "End": return go(list.length - 1);
    case "ArrowRight": if (now.folder && !now.open) { press(now); return go(i); } return now.folder ? go(i + 1) : true;
    case "ArrowLeft": if (now.folder && now.open && !typed()) { press(now); return go(i); } return now.parent < 0 || go(now.parent);
    case "Enter": case " ": if (!e.repeat) { press(now); if (now.folder) go(i); } return true;
  }
  if (e.key.length !== 1 || !find) return false;
  find.focus(); find.value = typed() + e.key; type(find.value);  // a letter goes on with the name
  return true;
}

// ---------- from mentat ----------

let turnNo = 0, soon = 0, busy: Promise<void> = Promise.resolve();
async function load(): Promise<void> {
  const mine = ++turnNo;  // with no tree on the screen only the number beside "Changes" is needed
  const [f, c] = await Promise.all([mode() ? ask<{ paths?: string[]; more?: boolean }>({ type: "files" }) : null, ask<{ files?: Change[]; where?: string }>({ type: "changes" })]);
  if (mine !== turnNo) return;
  const its = c.files ?? [], gone = its.filter((x) => x.state === "deleted").map((x) => x.path);
  setStates(new Map(its.map((x) => [x.path, x.state]))); setWhere(c.where ?? ""); flush();
  if (!f) return;
  setCut(f.more ?? false); setWhy(f.why ?? c.why ?? ""); flush();
  const had = listing() !== null;
  calmly({ files: [...new Set([...(f.paths ?? []), ...gone])], changed: its.map((x) => x.path) });
  if (!had) { scroll(start); start = 0; reveal(openPath()); }
}
/** One question at a time: with files that change without a pause, a newer one would else drop every answer. One that gets none is given up. */
function again(): void {
  if (soon) return;
  const given = new Promise<void>((done) => { window.setTimeout(done, 5000); });
  soon = window.setTimeout(() => void Promise.race([busy.catch(() => {}), given]).then(() => { soon = 0; busy = load(); }), 120);
}
function kept(): Kept | null {
  try { const k: Kept = JSON.parse(sessionStorage.getItem(KEEP) ?? "null"); return k; } catch { return null; }
}

// ---------- drawing ----------

const MARK: Record<State, string> = { new: "M8 4v8M4 8h8", edited: "", deleted: "M4 8h8", renamed: "M8 4v8M4 8h8" };  // at the end of the row; an edited file has a dot

const Row = (p: { r: TreeRow; i: number; roof?: boolean }): JSX.Element => {
  const state = (): State | undefined => (p.r.folder ? undefined : states().get(p.r.path));
  const long = (): boolean => p.r.name.includes("/") || Boolean(p.roof);
  const label = (): string => (p.roof ? p.r.path : p.r.name);
  const dot = (): boolean => p.r.folder && marked().has(p.r.path);
  const on = (): boolean => !p.r.folder && p.r.path === openPath();
  const deep = (): number => (p.roof ? 0 : Math.min(p.r.depth, DEEP));
  const lit = (): number => { const f = near(); return f && !p.roof && f.depth < DEEP && p.r.path.startsWith(f.path + "/") ? 15 + f.depth * STEP : -9; };
  return <div class={["row", state(), { roof: p.roof, pick: Boolean(typed()) && p.r.path === first() }]} role="treeitem" aria-hidden={p.roof ? "true" : undefined} data-path={p.roof ? undefined : p.r.path} tabindex={p.roof ? undefined : p.r.path === tab() ? "0" : "-1"}
    aria-level={p.r.depth + 1} aria-expanded={p.r.folder ? (p.r.open ? "true" : "false") : undefined} aria-current={on() ? "true" : undefined}
    aria-label={[p.r.name, state() && TIP[state() ?? "new"], dot() && "has changes"].filter(Boolean).join(", ")} style={{ "padding-left": 8 + deep() * STEP + "px", "--deep": deep() * STEP + "px", "--lit": lit() + "px" }}
    onPointerEnter={() => { over = p.roof ? "" : p.r.path; }} onFocus={() => { if (!p.roof) setAt(p.r.path); }}
    onClick={() => { if (p.roof) { scroll(p.i); focus(p.r.path); } else press(p.r); }}>
    <Show when={!p.r.folder} fallback={<FolderIcon open={p.r.open} />}><TypeIcon path={p.r.path} /></Show>
    <span class={long() ? "t-long" : undefined}><bdi>{label()}</bdi></span>
    <i class={["t-dot", { on: dot() || state() === "edited" }]}><Show when={MARK[state() ?? "edited"]}>{(d) => <LineIcon d={d()} w={1.8} />}</Show></i>
  </div>;
};

/** go: what opening a file does first (the left side closes where it lies over the chat). */
export const Tree = (p: { go: () => void }): JSX.Element => {
  leave = () => p.go();
  let rest = 0, finger = 0;
  const by = (px: number): void => { rest += px; const n = Math.trunc(rest / ROW); rest -= n * ROW; if (n) { over = want = ""; scroll(Math.min(from(), most()) + n); } };
  const count = () => (mode() === "changes" ? changedCount() : pathsOf(listing()).length);
  const hint = () => (listing() === null ? "Reading files" : mode() === "changes" ? `${count()} changed ${count() === 1 ? "file" : "files"}` : `Filter ${count().toLocaleString("en")} ${count() === 1 ? "file" : "files"}`);
  const empty = () => (listing() === null || rows().length ? "" : why() || (typed() ? "No file has that name." : mode() === "changes" ? "No changes." : "No files in this project yet."));
  onSettled(() => {
    if (!box) return;
    const el = box, size = new ResizeObserver(() => { setHigh(el.clientHeight); flush(); });
    size.observe(el);
    return () => size.disconnect();
  });
  return <div class={["tree", { on: Boolean(mode()) }]}>
    <label class="t-find"><LineIcon d="M11.4 7A4.4 4.4 0 1 1 2.6 7a4.4 4.4 0 0 1 8.8 0zM10.3 10.3l3.2 3.2" w={1.4} />
      <input ref={(e) => { find = e; }} type="text" spellcheck="false" autocomplete="off" placeholder={hint()} aria-label={mode() === "changes" ? "Find a changed file" : "Find a file"} value={typed()} onInput={(e) => type(e.currentTarget.value)} />
      <Show when={where()}><small data-tip="mentat's own copy">{where()}</small></Show></label>
    <div ref={(e) => { box = e; }} class={["t-rows", { more: from() < most() }]} style={{ "--end": fits() * ROW + "px" }} tabindex="-1"
      onPointerLeave={() => { over = ""; if (late) calmly(late); if (want) reveal(want); }}
      onWheel={(e) => by(e.deltaMode ? e.deltaY * ROW : e.deltaY)}
      onTouchStart={(e) => { finger = e.touches[0]?.clientY ?? 0; rest = 0; }} onTouchMove={(e) => { const y = e.touches[0]?.clientY ?? finger; by(finger - y); finger = y; }}>
      <div role="tree" aria-label={mode() === "changes" ? "Changed files" : "Files"}>
        <Show when={roof()}>{(r) => <Row r={r()} i={rows().indexOf(r())} roof />}</Show>
        <For each={shown()} keyed={(x) => x.r.path}>{(x, n) => <Show when={n() || !roof()}><Row r={x().r} i={x().i} /></Show>}</For>
      </div>
      <Show when={empty()}><p>{empty()}</p></Show>
      <Show when={cut() && mode() === "files" && from() >= most()}><p>First 5,000 files only</p></Show>
    </div>
  </div>;
};

export function mountTree(): void {
  const k = kept(), mac = navigator.platform.startsWith("Mac");  // there Ctrl+P is a line up
  if (k?.mode) { setTurned(new Map(k.folders)); start = k.from; showTree(k.mode); } else busy = load();
  for (const type of ["done", "cancelled", "error", "restored", "cleared", "worktree"]) hear(type, again);
  for (const type of ["edit", "file_saved"]) hear(type, () => { if (mode()) again(); });
  window.addEventListener("focus", again);
  hear("project", () => { ++turnNo; clearTimeout(soon); soon = 0; busy = Promise.resolve(); late = null; over = want = ""; start = 0; setListing(null); setStates(new Map()); setTurned(new Map()); setTyped(""); setAt(""); setFrom(0); flush(); keep(); again(); });
  hear("tree", (m) => { showTree(m.mode === "changes" ? "changes" : "files"); tell({ type: "left_open" }); });
  hear("file_shown", (m) => { if (typeof m.path === "string") reveal(m.path); });
  window.addEventListener("keydown", (e) => {  // the browser would print
    if ((mac ? e.metaKey && !e.ctrlKey : e.ctrlKey && !e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "p") { e.preventDefault(); e.stopImmediatePropagation(); if (!e.repeat) post({ type: "open_file_pick" }); }
  }, true);
}
