// Files that are dropped on the page. While they hang over it there are two places: the open project, and a new one of their own. Where
// they are let go is the answer. mentat copies them in pieces (src/mentat/webdrop.py), and then the first one opens.
import { createSignal, flush, Show } from "solid-js";
import { render } from "@solidjs/web";
import type { JSX } from "@solidjs/web";
import { copying, setCopying } from "./Copying";
import { notice } from "./Dialogs";
import { FileIcon } from "./fileicons";
import type { FileIconName } from "./fileicons";
import { endCopy, openFile, showCopy } from "./Files";
import { ask, hear, piece, post, tell } from "./host";
import { leftBusy } from "./Left";
import { BUSY, openProject, projectName } from "./leftProjects";
import { showTree, treeMode } from "./Tree";

const PIECE = 4 * 1024 * 1024;  // MAX_PIECE in web.py
const SOON = 400, GONE = 700, FADE = 150;  // ms that a copy may take before it shows, without a word from files that hang over the page, and for a look to go
type Place = "here" | "new" | "";
const [hangs, setHangs] = createSignal(false), [over, setOver] = createSignal<Place>(""), [look, setLook] = createSignal<"" | "look" | "leave">("");
let away = 0, own = false;  // own: something of the page itself is dragged

const hide = (): void => { clearTimeout(away); setHangs(false); setOver(""); setLook(""); flush(); };
/** What's new shows the places for a moment, with nothing in hand (places.ts). */
export function showPlaces(on: boolean): void {
  if (!on && look() !== "look") return;  // real files hang over the page by now
  clearTimeout(away);
  if (on) setHangs(true); else away = window.setTimeout(hide, FADE);
  setOver(""); setLook(on ? "look" : "leave"); flush();
}
const placeAt = (e: DragEvent): Place => {
  if (!projectName()) return "new";
  const at = e.target instanceof Element ? e.target.closest<HTMLElement>("[data-place]")?.dataset.place : undefined;
  return at === "new" ? (leftBusy() ? "" : "new") : at === "here" ? "here" : "";
};
/** Files, and nothing that waits for an answer lies over the page. What's new that stepped aside doesn't. */
const mine = (e: DragEvent): boolean => !own && Boolean(e.dataTransfer?.types.includes("Files")) && !document.querySelector("#dialogs:not(.aside) .dl-over, .l-trust") && !document.body.inert;

function dragover(e: DragEvent): void {
  if (!mine(e) || !e.dataTransfer) return;
  clearTimeout(away); away = window.setTimeout(hide, GONE);
  setHangs(true); setLook(""); setOver(placeAt(e)); flush();
  e.dataTransfer.dropEffect = over() ? "copy" : "none";
}
function drop(e: DragEvent): void {
  const place = mine(e) && hangs() ? placeAt(e) : "", items = [...(e.dataTransfer?.items ?? [])].filter((i) => i.kind === "file");
  const folder = items.some((i) => i.webkitGetAsEntry()?.isDirectory), files = items.flatMap((i) => i.getAsFile() ?? []);  // both only now: later the browser has emptied it
  hide();
  if (!place) return;
  if (folder) notice({ text: "Drop files, not folders. A folder opens as a project on the left.", level: "warn" });
  else if (files.length) void add(files, place === "new");
}

// ---------- copying ----------

interface Added { folder?: string; paths?: string[]; cleaned?: string[]; apart?: boolean }
const isData = (name: string): boolean => /\.(csv|tsv|parquet|jmp)$/i.test(name);
let cleared = (): void => {};

async function add(files: readonly File[], fresh: boolean): Promise<void> {
  const warn = (text: string): void => notice({ text, level: "warn" });
  if (copying()) { warn("Wait until the files before are added."); return; }
  const first = Math.max(0, files.findIndex((f) => isData(f.name))), name = files[first]?.name ?? "", size = files.reduce((n, f) => n + f.size, 0);
  let stopped = false, drop = "", shown = false, late = false;
  const show = (): void => { if (late && drop) { shown = true; showCopy(name); } };
  const stop = (): void => { stopped = true; post({ type: "drop_stop", drop }); end(); };
  const end = (): void => { clearTimeout(soon); setCopying(null); if (shown) shown = endCopy(name); };
  setCopying({ name, files: files.length, size, done: 0, stop });
  const soon = window.setTimeout(() => { late = true; show(); }, SOON);
  const began = await ask<{ drop?: string }>({ type: "drop_begin", new: fresh, files: files.map((f) => ({ name: f.name, size: f.size })) });
  if (!began.drop) { end(); warn(began.why ?? "The files couldn't be added."); return; }
  drop = began.drop; show();
  let done = 0;
  for (const [n, f] of files.entries()) for (let at = 0; at < f.size && !stopped; at += PIECE) {
    let data: ArrayBuffer;
    try { data = await f.slice(at, at + PIECE).arrayBuffer(); } catch { stop(); warn(`${f.name} can't be read, or it changed meanwhile. Nothing was added.`); return; }
    if (stopped) return;
    if (!await piece(`${drop} ${n} ${at}`, data)) break;  // the answer to drop_end says why
    done += data.byteLength;
    const now = copying(); if (now && !stopped) setCopying({ ...now, done });
  }
  if (stopped) return;
  const got = await ask<Added>({ type: "drop_end", drop });
  if (stopped) return;
  const path = got.paths?.[first];
  if (got.why || !path || !got.folder) { end(); warn(got.why ?? "The files couldn't be added."); return; }
  const looked = !shown || endCopy(name, true);
  shown = false; end();
  if (got.cleaned?.length) warn(`Password removed from ${got.cleaned.join(", ")}. Have it changed.`);
  if (fresh || !projectName()) {
    const ready = new Promise<void>((ok) => { cleared = ok; }), how = await openProject(got.folder);  // the last project's files close first
    if (!how) { warn(`${name} is in ${got.folder}.`); return; }
    if (how === "opened") await ready;
  } else {
    tell({ type: "files_added" });
    if (got.apart) warn("This chat works in its own copy, without the new files.");
  }
  if (files.length > 1 && treeMode() !== "files") showTree("files");
  if (looked) openFile(path); else notice({ text: `${name} is added.` });
}

// ---------- the two places ----------

const Spot = (p: { place: Place; icon: FileIconName; head: string; say?: string }): JSX.Element =>
  <div class={{ on: over() === p.place }} data-place={p.place}><p><FileIcon name={p.icon} /><b>{p.head}</b><span>{p.say}</span></p></div>;
const Places = (): JSX.Element => <Show when={hangs()}><div class={["drop-all", look(), { two: Boolean(projectName()) }]}>
  <Show when={projectName()} fallback={<Spot place="new" icon="fresh" head="Drop data files or scripts" say="They become a new project" />}>
    <Spot place="here" icon="into" head={"Add to " + projectName()} /><Spot place="new" icon="fresh" head="New project" say={leftBusy() ? BUSY : ""} /></Show></div></Show>;

export function mountDrop(): void {
  const root = document.createElement("div");
  root.id = "drop";
  document.body.append(root);
  render(Places, root);
  window.addEventListener("dragstart", () => { own = true; }, true);
  for (const type of ["dragend", "pointerdown"]) window.addEventListener(type, () => { own = false; }, true);  // what was dragged can be gone before its end
  window.addEventListener("dragover", dragover, true);
  window.addEventListener("drop", drop, true);
  hear("cleared", (m) => { if (!m.fresh) { cleared(); cleared = () => {}; } });  // mentat works in the new project; "fresh" is the page's own word (Left.tsx)
}
