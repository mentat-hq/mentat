import { render } from "@solidjs/web";
import { createStore, flush, For, Match, Show, Switch } from "solid-js";
import { byId } from "../../shared/dom";
import { byKeys } from "../../shared/typing";
import type { AutoPreset, Ev, HandsOffFolder } from "../events";
import { post } from "../host";
import { s } from "../store";
import { ctxMenu } from "./Attach";
import { input } from "./Composer";
import { modeBtn } from "./ModeStrip";
import { HandsOffIcon } from "./Notes";

// The popover above a mode button (Hands-off folders, Auto presets). The host sends the items.

const pop = byId("modePop");
type Kind = "" | "hands-off" | "auto";
let asked: Kind = "";  // what a click opened, or is about to when its items come
let opener: HTMLElement | null = null;  // the button a key opened it with: the keyboard goes in, and back there
let home = "";
const [m, setM] = createStore<{ kind: Kind; folders: HandsOffFolder[]; refused: string[]; page: number; per: number; presets: AutoPreset[]; current: string }>(
  { kind: "", folders: [], refused: [], page: 0, per: 8, presets: [], current: "" });
type State = typeof m;
function put(change: (x: State) => void): void { setM((x) => { change(x); }); flush(); }

function close(): void {
  if (byKeys() && pop.contains(document.activeElement)) modeBtn[asked || "auto"].focus();
  pop.classList.remove("open", "hands-off", "auto"); asked = ""; opener = null;
}
/** Opened with a key from its button: the keyboard goes to the preset in use, or to the first thing there. */
function enter(): void {
  if (opener && opener === document.activeElement) (pop.querySelector<HTMLElement>(".cur") ?? pop.querySelector<HTMLElement>(".mp-row, .mp-add"))?.focus();
  opener = null;
}
export function toggleModePop(kind: "hands-off" | "auto"): void {
  if (asked === kind && pop.classList.contains("open")) { close(); return; }  // not open yet: ask again
  asked = kind;
  opener = byKeys() ? modeBtn[kind] : null;
  post({ type: kind === "hands-off" ? "hands_off_menu" : "auto_menu" });
}
function place(btn: HTMLElement): void {
  const wr = (pop.offsetParent ?? pop.parentElement ?? pop).getBoundingClientRect(), br = btn.getBoundingClientRect();
  const mid = br.left - wr.left + br.width / 2;
  const left = Math.max(8, Math.min(mid - 24, wr.width - pop.offsetWidth - 8));
  pop.style.left = left + "px";
  // Never taller than the room above the composer.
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

export function onHandsOffMenu(ev: Ev<"hands_off_menu">): void {
  if (ev.home) home = ev.home;
  if (asked !== "hands-off") return;
  // At most 8 folders at once, fewer in a low panel (a row is 24 px, the rest of the popover up to 110): the others are a page away.
  const room = (pop.parentElement ?? pop).getBoundingClientRect().top - 12;
  put((x) => { x.kind = "hands-off"; x.folders = ev.items ?? []; x.refused = []; x.page = 0; x.per = Math.max(1, Math.min(8, Math.floor((room - 110) / 24))); });
  pop.className = "mode-pop hands-off open";
  place(modeBtn["hands-off"]);
  enter();
}
export function onHandsOffAdded(ev: Ev<"hands_off_added">): void {
  if (asked !== "hands-off") return;
  put((x) => {
    for (const it of ev.items ?? []) {
      const old = x.folders.find((f) => f.path === it.path);
      if (old) old.on = true; else x.folders.push(it);
      x.page = Math.floor(x.folders.findIndex((f) => f.path === it.path) / x.per);
    }
    x.refused = ev.refused ?? [];
  });
}
export function onAutoMenu(ev: Ev<"auto_menu">): void {
  if (asked !== "auto") return;
  put((x) => { x.kind = "auto"; x.presets = ev.items ?? []; x.current = ev.current || "default"; });
  pop.className = "mode-pop auto strip open";
  place(modeBtn.auto);
  enter();
}

// Popover icons (16px line icons, codicon-style). Rows show an icon and the short name; details live in tooltips.
const FOLDER = '<path d="M1.5 4.5v8a1 1 0 0 0 1 1h11a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1H7.5L6 3.5H2.5a1 1 0 0 0-1 1z"/>';
const ICONS: Record<string, string> = {
  folder: FOLDER,
  git: '<circle cx="4.5" cy="3.5" r="1.5"/><circle cx="4.5" cy="12.5" r="1.5"/><circle cx="11.5" cy="4.5" r="1.5"/><path d="M4.5 5v6M11.5 6c0 3-7 2.5-7 5"/>',
  download: '<path d="M8 2v8M4.5 6.5 8 10l3.5-3.5M2.5 13.5h11"/>',
  add: '<path d="M1.5 4.5v8a1 1 0 0 0 1 1h6M14.5 8V6a1 1 0 0 0-1-1H7.5L6 3.5H2.5a1 1 0 0 0-1 1M12.5 10v4.5M10.25 12.25h4.5"/>',
  check: '<path d="M3.5 8.5 6.5 11.5 12.5 4.5"/>',
  info: '<circle cx="8" cy="8" r="6.2"/><path d="M8 7.3v4M8 4.9v.1"/>',
  shield: '<path d="M8 1.5 13 3.5v4c0 3.2-2.2 5.5-5 7-2.8-1.5-5-3.8-5-7v-4z"/>',
  flame: '<path d="M8 14.5c-2.5 0-4.5-1.8-4.5-4.3 0-2.8 2.5-4 2.5-7.7 2 1.2 3 3 3 4.5.6-.5 1-1.4 1-2.2 1.6 1.4 2.5 3.2 2.5 5.4 0 2.5-2 4.3-4.5 4.3z"/>',
  person: '<circle cx="8" cy="5.5" r="2.5"/><path d="M3 14c0-2.8 2.2-4.5 5-4.5s5 1.7 5 4.5"/>',
  edit: '<path d="M10.5 2.5l3 3L6 13H3v-3z"/>',
};
const Svg = (p: { name: string }) =>
  <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" innerHTML={ICONS[p.name] ?? FOLDER} />;
const Ico = (p: { name: string; cls?: string }) => <span class={p.cls ?? "mp-ico"}><Svg name={p.name} /></span>;
const IconBtn = (p: { icon: string; label: string; onGo: () => void }) =>
  <button class="mp-add" data-tip={p.label} aria-label={p.label} onClick={() => p.onGo()}><Ico name={p.icon} cls="mp-bico" /></button>;

/** A path in two parts, ~ for home: where the folder is, which gives way when it's long, and its own name. */
function parts(p: string): [string, string] {
  const t = home && p.startsWith(home + "/") ? "~" + p.slice(home.length) : p, cut = t.lastIndexOf("/");
  return [t.slice(0, cut), t.slice(cut)];
}
const flip = (path: string) => put((x) => { for (const f of x.folders) if (f.path === path) f.on = !f.on; });
const Folder = (p: { it: HandsOffFolder }) => (
  <div class="mp-row" role="checkbox" tabindex="0" data-path={p.it.path} aria-checked={p.it.on ? "true" : "false"} data-tip={p.it.path + (p.it.why ? "\n" + p.it.why : "")}
    onClick={() => flip(p.it.path)} onKeyDown={(e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); if (!e.repeat) flip(p.it.path); } }}>
    <Ico name="check" cls="mp-check" /><Ico name={p.it.kind || "folder"} /><span class="mp-path"><span>{parts(p.it.path)[0]}</span><b>{parts(p.it.path)[1]}</b></span>
  </div>
);
const Folders = () => {
  const picked = () => m.folders.filter((f) => f.on).map((f) => f.path);
  const pages = () => Math.ceil(m.folders.length / m.per);
  const start = () => {
    const folders = picked();
    if (!folders.length) return;
    close();
    post({ type: "set_mode", mode: "hands-off", folders });
  };
  return <>
    <div class="mp-title"><span class="mp-title-t">Hands-off</span>
      <span class="mp-ico mp-info" role="img" data-tip="Works without asking in ticked folders" aria-label="Works without asking in ticked folders"><Svg name="info" /></span></div>
    <div class="mp-list" role="group" style={{ "min-height": pages() > 1 ? m.per * 24 - 1 + "px" : "" }}><For each={m.folders.slice(m.page * m.per, (m.page + 1) * m.per)} keyed={(f) => f.path}>{(f) => <Folder it={f()} />}</For></div>
    <div class="mp-warn" id="mpWarn" data-tip={m.refused.map((r) => r.split(": ")[0]).join("\n") || undefined}>{m.refused.map((r) => "Not allowed: " + r.split(": ").at(-1)).join(" · ")}</div>
    <div class="mp-foot">
      <IconBtn icon="add" label="Add folder" onGo={() => post({ type: "hands_off_add_folder" })} />
      <Show when={pages() > 1}><button class="mp-page" data-tip="More folders" aria-label={`More folders, page ${m.page + 1} of ${pages()}`} onClick={() => put((x) => { x.page = (x.page + 1) % pages(); })}>{m.page + 1} / {pages()}</button></Show>
      <button class="mp-go" data-tip="Start Hands-off" aria-label="Start Hands-off" disabled={!picked().length} onClick={start}><HandsOffIcon /></button>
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
  render(() => <Switch><Match when={m.kind === "hands-off"}><Folders /></Match><Match when={m.kind === "auto"}><Presets /></Match></Switch>, pop);
  pop.addEventListener("click", (e) => e.stopPropagation());
  // A held Enter would go round: open, pick, back to the button, open.
  for (const el of [pop, modeBtn.auto, modeBtn["hands-off"]]) el.addEventListener("keydown", (e) => { if (e.repeat && e.key === "Enter") e.preventDefault(); });
  document.addEventListener("click", () => { if (asked) close(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && asked) { close(); input.focus(); } });
}
