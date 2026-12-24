import { render } from "@solidjs/web";
import { createStore, flush, For, Match, Show, Switch } from "solid-js";
import { byId } from "../../shared/dom";
import type { AutoPreset, Ev, WormFolder } from "../events";
import { post } from "../host";
import { s } from "../store";
import { ctxMenu } from "./Attach";
import { input } from "./Composer";
import { modeBtn } from "./ModeStrip";

// The popover above a mode button (Shai-Hulud folders, Auto presets). The host sends the items.

const pop = byId("modePop");
type Kind = "" | "worm" | "auto";
let asked: Kind = "";  // what a click opened, or is about to when its items come
let home = "";
const [m, setM] = createStore<{ kind: Kind; folders: WormFolder[]; refused: string[]; presets: AutoPreset[]; current: string }>(
  { kind: "", folders: [], refused: [], presets: [], current: "" });
type State = typeof m;
function put(change: (x: State) => void): void { setM((x) => { change(x); }); flush(); }

function close(): void { pop.classList.remove("open", "worm", "auto"); asked = ""; }
export function toggleModePop(kind: "worm" | "auto"): void {
  if (asked === kind && pop.classList.contains("open")) { close(); return; }  // not open yet: ask again
  asked = kind;
  post({ type: kind === "worm" ? "worm_menu" : "auto_menu" });
}
function place(btn: HTMLElement): void {
  const wr = (pop.offsetParent ?? pop.parentElement ?? pop).getBoundingClientRect(), br = btn.getBoundingClientRect();
  const mid = br.left - wr.left + br.width / 2;
  const left = Math.max(8, Math.min(mid - 24, wr.width - pop.offsetWidth - 8));
  pop.style.left = left + "px";
  // Never taller than the room above the composer: the list scrolls instead of the popover leaving the panel.
  pop.style.maxHeight = Math.max(90, wr.top - 12) + "px";
  pop.style.setProperty("--mp-arrow", Math.max(10, mid - left - 4) + "px");
}
/** A menu or popover never leaves the panel: it gets at most the room on its side of the box (panel.css --room). They
 *  open upward, but the + menu goes down on the new chat screen when it fits better there. */
export function fitPop(p: HTMLElement): void {
  p.classList.remove("down");
  let room = p.getBoundingClientRect().bottom - 8;
  if (p === ctxMenu && s.welcome) {
    p.classList.add("down");
    const below = window.innerHeight - 8 - p.getBoundingClientRect().top;
    if (below >= p.scrollHeight || below >= room) room = below; else p.classList.remove("down");
  }
  p.style.setProperty("--room", Math.max(90, room) + "px");
}

export function onWormMenu(ev: Ev<"worm_menu">): void {
  if (ev.home) home = ev.home;
  if (asked !== "worm") return;
  put((x) => { x.kind = "worm"; x.folders = ev.items ?? []; x.refused = []; });
  pop.className = "mode-pop worm open";
  place(modeBtn["shai-hulud"]);
}
export function onWormAdded(ev: Ev<"worm_added">): void {
  if (asked !== "worm") return;
  put((x) => {
    for (const it of ev.items ?? []) {
      const old = x.folders.find((f) => f.path === it.path);
      if (old) old.on = true; else x.folders.push(it);
    }
    x.refused = ev.refused ?? [];
  });
}
export function onAutoMenu(ev: Ev<"auto_menu">): void {
  if (asked !== "auto") return;
  put((x) => { x.kind = "auto"; x.presets = ev.items ?? []; x.current = ev.current || "default"; });
  pop.className = "mode-pop auto strip open";
  place(modeBtn.auto);
}

// Popover icons (16px line icons, codicon-style). Rows show an icon and the short name; details live in tooltips.
const FOLDER = '<path d="M1.5 4.5v8a1 1 0 0 0 1 1h11a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1H7.5L6 3.5H2.5a1 1 0 0 0-1 1z"/>';
const ICONS: Record<string, string> = {
  folder: FOLDER,
  git: '<circle cx="4.5" cy="3.5" r="1.5"/><circle cx="4.5" cy="12.5" r="1.5"/><circle cx="11.5" cy="4.5" r="1.5"/><path d="M4.5 5v6M11.5 6c0 3-7 2.5-7 5"/>',
  download: '<path d="M8 2v8M4.5 6.5 8 10l3.5-3.5M2.5 13.5h11"/>',
  temp: '<circle cx="8" cy="8" r="6"/><path d="M8 5v3l2 1.5"/>',
  cache: '<path d="M2 3h12v3H2zM3 6v7h10V6M6.5 9h3"/>',
  add: '<path d="M1.5 4.5v8a1 1 0 0 0 1 1h6M14.5 8V6a1 1 0 0 0-1-1H7.5L6 3.5H2.5a1 1 0 0 0-1 1M12.5 10v4.5M10.25 12.25h4.5"/>',
  check: '<path d="M3.5 8.5 6.5 11.5 12.5 4.5"/>',
  info: '<circle cx="8" cy="8" r="6.2"/><path d="M8 7.3v4M8 4.9v.1"/>',
  shield: '<path d="M8 1.5 13 3.5v4c0 3.2-2.2 5.5-5 7-2.8-1.5-5-3.8-5-7v-4z"/>',
  flame: '<path d="M8 14.5c-2.5 0-4.5-1.8-4.5-4.3 0-2.8 2.5-4 2.5-7.7 2 1.2 3 3 3 4.5.6-.5 1-1.4 1-2.2 1.6 1.4 2.5 3.2 2.5 5.4 0 2.5-2 4.3-4.5 4.3z"/>',
  person: '<circle cx="8" cy="5.5" r="2.5"/><path d="M3 14c0-2.8 2.2-4.5 5-4.5s5 1.7 5 4.5"/>',
  edit: '<path d="M10.5 2.5l3 3L6 13H3v-3z"/>',
  worm: '<path d="M.8 15h1.4M6.2 15h9" stroke-width="1.3"/><path d="M3.5 15C3.5 8 6 4 10 3.2" stroke-width="3"/><path d="M10 3.2 14.6 1.4M10 3.2l3.8 3" stroke-width="2.2"/>',
};
const Svg = (p: { name: string }) =>
  <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" innerHTML={ICONS[p.name] ?? FOLDER} />;
const Ico = (p: { name: string; cls?: string }) => <span class={p.cls ?? "mp-ico"}><Svg name={p.name} /></span>;
const IconBtn = (p: { icon: string; label: string; onGo: () => void }) =>
  <button class="mp-add" data-tip={p.label} aria-label={p.label} onClick={() => p.onGo()}><Ico name={p.icon} cls="mp-bico" /></button>;

/** ~/ for home, and the end of a long path (the part that names the folder). */
function shortPath(p: string): string {
  const t = home && (p === home || p.startsWith(home + "/")) ? "~" + p.slice(home.length) : p;
  return t.length > 38 ? "…" + t.slice(-37) : t;
}
const flip = (path: string) => put((x) => { for (const f of x.folders) if (f.path === path) f.on = !f.on; });
const Folder = (p: { it: WormFolder }) => (
  <div class="mp-row" role="checkbox" tabindex="0" data-path={p.it.path} aria-checked={p.it.on ? "true" : "false"} data-tip={p.it.path + (p.it.why ? "\n" + p.it.why : "")}
    onClick={() => flip(p.it.path)} onKeyDown={(e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); flip(p.it.path); } }}>
    <Ico name="check" cls="mp-check" /><Ico name={p.it.kind || "folder"} /><span class="mp-path">{shortPath(p.it.path)}</span>
  </div>
);
const Worm = () => {
  const picked = () => m.folders.filter((f) => f.on).map((f) => f.path);
  const release = () => {
    const folders = picked();
    if (!folders.length) return;
    close();
    post({ type: "set_mode", mode: "shai-hulud", folders });
  };
  return <>
    <div class="mp-title"><Ico name="worm" /><span class="mp-title-t">Acts without asking in</span>
      <span class="mp-ico mp-info" role="img" data-tip="Elsewhere, everything still asks" aria-label="Elsewhere, everything still asks"><Svg name="info" /></span></div>
    <div class="mp-list" role="group"><For each={m.folders} keyed={(f) => f.path}>{(f) => <Folder it={f()} />}</For></div>
    <div class="mp-warn" id="mpWarn">{m.refused.map((r) => "Not allowed: " + r).join(" · ")}</div>
    <div class="mp-foot">
      <IconBtn icon="add" label="Add folder" onGo={() => post({ type: "worm_add_folder" })} />
      <button class="mp-go" data-tip="Release the worm" aria-label="Release the worm" disabled={!picked().length} onClick={release}><Ico name="worm" cls="mp-bico" /><span>Release</span></button>
    </div>
  </>;
};

// One compact strip of icons, as wide as its buttons: Default (shield), Aggressive (flame), then your own presets
// (person icon + their short name, the only way to tell them apart), then the edit pencil. Names live in tooltips.
const choose = (id: string) => { close(); post({ type: "set_auto_preset", id }); };
const PresetBtn = (p: { it: AutoPreset }) => {
  const own = () => p.it.id !== "default" && !p.it.hot, cur = () => p.it.id === m.current;
  return <button class={["mp-row mp-chip", { cur: cur(), hot: !!p.it.hot, own: own() }]} data-tip={p.it.detail || p.it.label} aria-label={p.it.label}
    aria-current={cur() ? "true" : undefined} onClick={() => choose(p.it.id)}>
    <Ico name={p.it.id === "default" ? "shield" : p.it.hot ? "flame" : "person"} /><Show when={own()}><span class="mp-name">{p.it.label}</span></Show>
  </button>;
};
const Presets = () => <div class="mp-strip">
  <For each={m.presets} keyed={(x) => x.id}>{(x) => <PresetBtn it={x()} />}</For>
  <span class="mp-sep" /><IconBtn icon="edit" label="Add or edit presets" onGo={() => choose("__edit")} />
</div>;

export function mountModePop(): void {
  render(() => <Switch><Match when={m.kind === "worm"}><Worm /></Match><Match when={m.kind === "auto"}><Presets /></Match></Switch>, pop);
  pop.addEventListener("click", (e) => e.stopPropagation());
  document.addEventListener("click", () => { if (asked) close(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && asked) { close(); input.focus(); } });
}
