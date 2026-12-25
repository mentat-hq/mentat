// Full screen's left side, turned to files by the button above it: the changes that wait for a yes, what changed since the
// last commit, and the project, one folder at a time. Read only: a click opens the file in the right side (FilePage.tsx).
import { createSignal, flush, For, Show } from "solid-js";
import { render } from "@solidjs/web";
import type { JSX } from "@solidjs/web";
import { byId, watch } from "../../shared/dom";
import type { Ev } from "../events";
import { post } from "../host";
import { jobOf, ovPending, s } from "../store";
import { showDiff, shownFile } from "./FilePage";
import { fsToggle, fullScreen, leftHidden } from "./FullScreen";
import { closeSettings } from "./Settings";

type Listing = Ev<"files">;
interface Row { path: string; dir: boolean; deep: number; open: boolean }

const body = document.body.classList;
const [got, setGot] = createSignal<Listing | null>(null);
const [open, setOpen] = createSignal<readonly string[]>([]);  // folders
const name = (path: string): string => path.slice(path.lastIndexOf("/") + 1);
const edits = () => ovPending().flatMap((c) => (c.ev.type === "approve_edit" ? [{ id: c.id, ev: c.ev }] : []));
const isOn = (): boolean => body.contains("fs-files");

/** The files of the worker open beside the chat, else the project's own. */
const branch = (): string => jobOf(s.splitJob)?.branch || "";
function ask(of: string = branch(), dirs: readonly string[] = open()): void {
  if (isOn() && fullScreen()) post({ type: "files", op: "list", dirs, branch: of });
}
function press(): void {
  closeSettings();
  const hidden = leftHidden();
  if (hidden) fsToggle("left");
  turn(hidden || !isOn());
}
function turn(on: boolean): void {
  body.toggle("fs-files", on);
  byId("fsFiles").setAttribute("aria-pressed", String(on));
  ask();
}
export function onFiles(ev: Listing): void {
  if (ev.reveal !== undefined) {  // a pinned folder: the list opens at it
    const parts = ev.reveal.split("/");
    setOpen((x) => [...new Set([...x, ...parts.map((_, i) => parts.slice(0, i + 1).join("/"))])]);
    flush();
    if (leftHidden()) fsToggle("left");
    turn(true);
    return;
  }
  setGot(ev);
  flush();
}
function rows(): Row[] {
  const out: Row[] = [];
  const add = (dir: string, deep: number) => {
    for (const r of got()?.dirs[dir] ?? []) {
      const isOpen = r.dir && open().includes(r.path);
      out.push({ ...r, deep, open: isOpen });
      if (isOpen) add(r.path, deep + 1);
    }
  };
  add("", 0);
  return out;
}
function flip(dir: string): void {
  setOpen((x) => (x.includes(dir) ? x.filter((d) => d !== dir) : [...x, dir]));
  flush();
}

const FILE = "M9 1.8H4.2a1 1 0 0 0-1 1v10.4a1 1 0 0 0 1 1h7.6a1 1 0 0 0 1-1V5.6zM9 1.8v3.8h3.8", FOLDER = "M1.8 4.2h4.3l1.5 1.5h6.6v7.5H1.8z",
  OPEN = "M1.8 12.2V4.2a1 1 0 0 1 1-1h3l1.4 1.6h5a1 1 0 0 1 1 1v1.4M1.8 12.2l1.7-4.3a1 1 0 0 1 .9-.7h9.3a.6.6 0 0 1 .6.8l-1.5 4.2a1 1 0 0 1-.9.6H2.6a.8.8 0 0 1-.8-.6z";
const Svg = (p: { d: string }): JSX.Element =>
  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d={p.d} /></svg>;
const FileRow = (p: { path: string; text: string; on: boolean; dot?: "wait" | "done"; go: () => void }): JSX.Element =>
  <button class={["fs-row", { on: p.on }]} data-file={p.path} data-tip={p.text === p.path ? undefined : p.path} aria-current={p.on ? "true" : undefined}
    aria-label={p.text + (p.dot === "wait" ? ", waiting for you" : p.dot ? ", changed" : "")} onClick={() => p.go()}>
    <Svg d={FILE} /><span>{p.text}</span><Show when={p.dot}><i class={["fs-dot", p.dot]} /></Show></button>;

function List(): JSX.Element {
  const read = (path: string, op: "read" | "diff") => post({ type: "files", op, path });
  const at = (path: string) => shownFile() === got()?.root + "/" + path;
  return <>
    <Show when={edits().length}><div class="fs-h">Waiting for you</div></Show>
    <For each={edits()} keyed={(e) => e.id}>{(e) => <FileRow path={e().ev.path} text={name(e().ev.path)} dot="wait" on={shownFile() === e().id} go={() => showDiff(e().id, e().ev)} />}</For>
    <Show when={got()?.changed.length}><div class="fs-h">Changed</div></Show>
    <For each={got()?.changed ?? []}>{(f) => <FileRow path={f} text={name(f)} dot="done" on={at(f)} go={() => read(f, "diff")} />}</For>
    <Show when={got()}><div class="fs-h">Project</div></Show>
    <For each={rows()} keyed={(r) => r.path}>{(r) => <div class="fs-in" style={{ "--deep": String(r().deep) }}>
      <Show when={r().dir} fallback={<FileRow path={r().path} text={name(r().path)} on={at(r().path)} go={() => read(r().path, "read")} />}>
        <button class="fs-row" data-dir={r().path} aria-expanded={r().open ? "true" : "false"} onClick={() => flip(r().path)}>
          <Svg d={r().open ? OPEN : FOLDER} /><span>{name(r().path)}</span></button>
      </Show></div>}</For>
  </>;
}

export function mountFileList(): void {
  render(() => <List />, byId("fsTree"));
  const btn = byId("fsFiles");
  btn.onclick = press;
  watch(() => edits().length > 0, (on) => btn.classList.toggle("needs", on));
  // What changes the files: a run, an answer to an edit, another worker beside the chat, or the person elsewhere.
  watch(() => [branch(), open(), s.busy, edits().length] as const, ([of, dirs]) => ask(of, dirs));
  window.addEventListener("focus", () => ask());
}
