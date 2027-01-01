// The project part of the left side: which folder is open, the ones before it, and the question before a new one is read.
import { createSignal, For, flush, Show } from "solid-js";
import { closest } from "../shared/dom";
import { FolderIcon } from "./filetypes";
import { LineIcon } from "../shared/chat/icons";
import { notice, pick, pickFolder } from "./Dialogs";
import { mayLeave } from "./Editor";
import { ask, hear, post, tell } from "./host";
import { keySays, YesNo } from "./YesNo";

interface Project { path: string; name: string; last: number }
interface Trust { path: string; name: string; answer: (yes: boolean) => void }

export const BUSY = "Stop the run first";  // on what would leave the open chat
const TICK = "M3.5 8.6 6.6 11.5 12.6 5", CROSS = "M4 4l8 8M12 4l-8 8";
const ROW = 30, PAD = 13, MOST = 8;  // a row's height, what the popup has around its rows, and its most projects

const last = (path: string): string => path.split("/").filter(Boolean).at(-1) ?? path;
const parent = (path: string): string => last(path.slice(0, path.lastIndexOf("/")) || "/");

const [now, setNow] = createSignal({ path: "", name: "" });
const [items, setItems] = createSignal<Project[]>([]);
const [known, setKnown] = createSignal(false);  // mentat has said which project is open, or that none is
const [room, setRoom] = createSignal(0);  // how many projects the open popup shows; 0: it is closed
const [trust, setTrust] = createSignal<Trust | null>(null);
let row: HTMLButtonElement | undefined, popup: HTMLDivElement | undefined, box: HTMLDivElement | undefined, opening = false;
let asked = 0;  // when the question came: the second click of a double-click before it is no yes

export const projectName = (): string => now().name;

interface Projects { now?: string; items?: Project[] }
function take(got: Projects): void {
  if (got.items) { setItems(got.items); setKnown(true); }
  if (got.now) setNow({ path: got.now, name: got.items?.find((p) => p.path === got.now)?.name || last(got.now) });
}
const load = (): void => { void ask<Projects>({ type: "projects" }).then(take); };

// ---------- opening one ----------

interface Opened { type?: string; path?: string; name?: string }
/** Opens a project. One that mentat doesn't trust yet comes back as a question first; until the yes nothing of it is read. "": it stays shut. */
export async function openProject(path: string): Promise<"opened" | "same" | ""> {
  if (path === now().path) return "same";
  if (opening) return "";
  opening = true;
  try {
    if (!(await mayLeave())) return "";
    let got = await ask<Opened>({ type: "project_open", path });
    if (got.type === "project_ask") {
      const at = got.path ?? path, yes = await question(at, got.name || last(at));
      if (!yes) { post({ type: "project_trust", path: at, yes }); return ""; }  // no answer comes to a no
      got = await ask<Opened>({ type: "project_trust", path: at, yes });
    }
    if (got.why) { notice({ text: got.why, level: "warn" }); return ""; }
    if (got.path === now().path) return "same";  // the open one, under another path
    tell({ type: "project", path: got.path ?? path, name: got.name || last(got.path ?? path) });  // without the id, so that every part of the page hears it
    return "opened";
  } finally { opening = false; }
}
async function openFolder(): Promise<void> {
  const path = await pickFolder({ title: "Open a folder", yes: "Open" });
  if (path) await openProject(path);
}
async function openOther(): Promise<void> {
  const got = await pick({ title: "Open a project", items: [...items().map((p) => ({ value: p.path, icon: "project", label: p.name, about: parent(p.path), on: p.path === now().path })), { value: "", icon: "folder", label: "Open a folder" }] });
  if (got?.[0]) await openProject(got[0]); else if (got) await openFolder();
}
function question(path: string, name: string): Promise<boolean> {
  return new Promise((done) => {
    asked = performance.now();
    setTrust({ path, name, answer: (yes) => { setTrust(null); flush(); tell({ type: "keyboard" }); done(yes); } });
    flush();
    box?.focus();  // on the box, not on a button: an Enter meant for the list must not be the yes (keySays)
  });
}

// ---------- the popup ----------

export const popupOpen = (): boolean => room() > 0;
export function closePopup(back = false): void {
  if (!popupOpen()) return;
  setRoom(0);
  flush();
  if (back) row?.focus();
}
function openPopup(): void {
  const top = row?.getBoundingClientRect().bottom ?? 0;
  setRoom(Math.max(2, Math.min(MOST, Math.floor((innerHeight - top - 2 * PAD) / ROW) - 2)));  // - 2: "Open a folder", and "more"
  flush();
  (popup?.querySelector<HTMLElement>("[aria-current]") ?? popup?.querySelector<HTMLElement>("[role=menuitem]"))?.focus();
}
/** The newest ones. The open one always shows, if need be as the last. */
const shown = (): Project[] => {
  const all = items(), some = all.slice(0, room()), on = all.find((p) => p.path === now().path);
  return !on || some.includes(on) ? some : [...some.slice(0, -1), on];
};
const more = (): number => items().length - shown().length;

async function forget(path: string): Promise<void> {
  take(await ask<Projects>({ type: "project_forget", path }));
  flush();
  if (popupOpen() && !popup?.contains(document.activeElement)) popup?.querySelector<HTMLElement>("[role=menuitem]")?.focus();
}
/** go: what a click on a project or a folder does first (the left side closes where it lies over the chat). */
function press(e: Event, p: Project, busy: boolean, go: () => void): void {
  if (closest(e, ".l-x")) { void forget(p.path); return; }
  if (busy && p.path !== now().path) return;
  go(); void openProject(p.path);
}

/** open: its files hang from it, else the chats stand under it. */
export const ProjectRow = (p: { busy: boolean; go: () => void; open: boolean }) => {
  const off = () => (p.busy ? "true" : undefined), why = () => (p.busy ? BUSY : undefined);
  return <div class="l-project">
    <button ref={(e) => { row = e; }} class={["row", { open: popupOpen() }]} aria-haspopup="menu" aria-expanded={popupOpen() ? "true" : "false"} aria-label={"Project: " + now().name}
      data-tip={popupOpen() ? undefined : now().path || undefined} onClick={() => { if (popupOpen()) closePopup(); else openPopup(); }}>
      <FolderIcon open={p.open} /><span>{now().name || (known() ? "Open a project" : "")}</span></button>
    <Show when={popupOpen()}><div ref={(e) => { popup = e; }} class="l-pop" role="menu" aria-label="Projects">
      <For each={shown()} keyed={(x) => x.path}>{(x) => {
        const on = () => x().path === now().path;
        return <div class="row" role="menuitem" tabindex="-1" aria-current={on() ? "true" : undefined} aria-disabled={on() ? undefined : off()} data-tip={on() ? x().path : why() ?? x().path}
          onClick={(e) => press(e, x(), p.busy, p.go)}
          onKeyDown={(e) => {
            if (e.target !== e.currentTarget) return;
            if (e.key === "Enter" || e.key === " ") { e.preventDefault(); if (!e.repeat) press(e, x(), p.busy, p.go); }
            else if (e.key === "Delete" && !on()) { e.preventDefault(); void forget(x().path); }
          }}>
          <Show when={on()} fallback={<i class="l-none" />}><LineIcon d={TICK} w={1.4} /></Show><span>{x().name}</span><small>{parent(x().path)}</small>
          <Show when={!on()}><button class="l-x" tabindex="-1" data-tip="Forget this project" aria-label={"Forget " + x().name}><LineIcon d={CROSS} w={1.8} /></button></Show>
        </div>;
      }}</For>
      <Show when={more()}><button class="row" role="menuitem" tabindex="-1" aria-disabled={off()} data-tip={why()} onClick={() => { if (!p.busy) { p.go(); void openOther(); } }}>
        <LineIcon d="M4 8h.01M8 8h.01M12 8h.01" w={1.8} /><span>{more() + " more"}</span></button></Show>
      <button class="row last" role="menuitem" tabindex="-1" aria-disabled={off()} data-tip={why()} onClick={() => { if (!p.busy) { p.go(); void openFolder(); } }}>
        <FolderIcon add /><span>Open a folder</span></button>
    </div></Show>
  </div>;
};

// ---------- the question ----------

export const TrustBox = () => <Show when={trust()}>{(t) => <div class="l-trust" onClick={(e) => { if (e.target === e.currentTarget) t().answer(false); }}>
  <div ref={(e) => { box = e; }} class="l-box" role="alertdialog" aria-modal="true" aria-labelledby="lTrustT" aria-describedby="lTrustP lTrustA" tabindex="-1">
    <h2 id="lTrustT">Do you trust this folder?</h2>
    <p id="lTrustP" class="l-path">{t().path}</p>
    <p id="lTrustA">mentat reads this project's rules and runs commands here only after your yes. Say no if you don't know who wrote it.</p>
    <div class="l-btns"><YesNo yes="Yes, open it" no="No" answer={(yes) => t().answer(yes)} /></div>
  </div></div>}</Show>;

/** Keys while the question or the popup is open. True: it took the key, or nobody else may have it. */
export function projectKey(e: KeyboardEvent): boolean {
  const open = trust();
  if (open) {
    const buttons = [...(box?.querySelectorAll<HTMLElement>("button") ?? [])], at = buttons.findIndex((b) => b === document.activeElement);
    if (e.key === "Escape") open.answer(false);
    else if (e.key === "Enter" || (e.key === " " && at === 1)) { if (at === 0 && !e.repeat) open.answer(false); else if (keySays(e, box, asked)) open.answer(true); }
    else if (e.key === "Tab" || e.key === "ArrowLeft" || e.key === "ArrowRight") buttons[at < 0 ? 1 : 1 - at]?.focus();  // Yes first; the keyboard stays inside
    else return false;
    return true;
  }
  if (!popupOpen()) return false;
  if (e.key === "Escape" || e.key === "Tab") closePopup(true);
  else if (e.key === "ArrowDown" || e.key === "ArrowUp") step(popup, e.key === "ArrowDown" ? 1 : -1);
  else return false;
  return true;
}
/** The keyboard goes one row on, round at the ends. */
export function step(where: HTMLElement | undefined, by: number): void {
  const rows = [...(where?.querySelectorAll<HTMLElement>(".row:not(.roof)") ?? [])].filter((r) => r.checkVisibility());  // the chats are hidden under the file tree
  const at = rows.findIndex((r) => r === document.activeElement);
  rows[(at < 0 ? (by > 0 ? 0 : -1) : at + by + rows.length) % rows.length]?.focus();
}

export function mountProjects(onNew: () => void): void {
  load();
  hear("project_needed", () => { void (items().length ? openOther() : openFolder()); });  // a message came while no project is open
  hear("project", (m) => {
    if (typeof m.path === "string") setNow({ path: m.path, name: typeof m.name === "string" ? m.name : last(m.path) });
    onNew();
    load();
  });
  window.addEventListener("pointerdown", (e) => { if (popupOpen() && !closest(e, ".l-project")) closePopup(); }, true);
  window.addEventListener("resize", () => closePopup());
}
