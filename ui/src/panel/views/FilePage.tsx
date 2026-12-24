// A file, or a change that waits for a yes, read in the right side of full screen (docs/full-screen-dedicated.md). It lies
// over what was open there, so Back shows that again. To edit by hand there is one way out, "Open in editor".
import { createSignal, flush, For, Show, untrack } from "solid-js";
import { render } from "@solidjs/web";
import { byId, watch } from "../../shared/dom";
import type { Ev } from "../events";
import { post } from "../host";
import { all, s } from "../store";
import { answerEdit, CODICON, IconButton } from "./Cards";
import { input } from "./Composer";
import { inTab } from "../place";
import { escFor, fullScreen, showRight, sideSync } from "./FullScreen";
import { closeSettings } from "./Settings";
import { hidePop } from "./StepPop";
import { closeUsage } from "./Usage";

const MOST = 10000;  // lines; a longer change opens in the editor
interface Line { n: number | ""; text: string; cls: string }
interface FileView { title: string; file: string; lines: Line[]; at: number; card: number; edit: () => void }

const [view, setView] = createSignal<FileView | null>(null);
let from: HTMLElement | null = null;  // had the keyboard when the page opened
export const fileOpen = (): boolean => document.body.classList.contains("fl-open") && fullScreen();

/** What the files list marks: the card of a waiting change, or the file's own path. */
export const shownFile = (): string | number => view()?.card || view()?.file || "";

/** The whole new file with the change marked in it: the hunks, and between them the lines the diff leaves out. */
export function wholeDiff(diff: string, text: string): Line[] {
  const file = text ? text.replace(/\n$/, "").split("\n") : [], out: Line[] = [];
  let n = 1, old = 0, now = 0;  // the next line of the file; what is left of the hunk on each side
  const upTo = (end: number) => { for (; n < end && n <= file.length; n++) out.push({ n, text: file[n - 1] ?? "", cls: "" }); };
  for (const l of diff.split("\n")) {
    if (old <= 0 && now <= 0) {
      const [, was, from, is] = /^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@/.exec(l) ?? [];
      if (!from) continue;
      old = Number(was ?? 1); now = Number(is ?? 1);
      upTo(Number(from) + (now ? 0 : 1));  // a hunk that only removes names the line before it
    } else if (l.startsWith("-")) { out.push({ n: "", text: l.slice(1), cls: "diff-del" }); old--; }
    else if (!l.startsWith("\\")) {
      const add = l.startsWith("+");
      out.push({ n: n++, text: l.slice(1), cls: add ? "diff-add" : "" });
      now--; if (!add) old--;
    }
  }
  upTo(file.length + 1);
  return out;
}

const firstChange = (lines: Line[]): number => lines.findIndex((l) => l.cls) + 1;
function show(v: FileView): void {
  const body = byId("flBody"), had = document.activeElement, again = view()?.at === v.at && shownFile() === (v.card || v.file);
  closeSettings(); hidePop(); closeUsage();
  setView(v);
  if (again && fileOpen()) { flush(); return; }  // read once more: the same place
  if (!fileOpen()) from = had instanceof HTMLElement ? had : null;
  showRight("fl-open"); sideSync();
  flush();
  body.scrollTop = body.scrollLeft = 0;
  if (v.at) body.children[v.at - 1]?.scrollIntoView({ block: "center" });
  // The keyboard stays in the files list, for the next one, and in the message box: an answer can come while they type.
  if (!had || !(byId("fsTree").contains(had) || had === input)) byId("flBack").focus();
}
/** The extension's answer to a file link, a pinned file or a log. */
export function onFile(ev: Ev<"file">): void {
  if (ev.again && ev.file !== view()?.file) return;  // read once more, but Back was pressed meanwhile
  const line = ev.line || 0, lines = ev.diff ? wholeDiff(ev.diff, ev.text) : ev.text.split("\n").map((text, i): Line => ({ n: i + 1, text, cls: i + 1 === line ? "at" : "" }));
  show({ title: ev.path, file: ev.file, lines, at: ev.diff ? firstChange(lines) : line, card: 0, edit: () => post({ type: "open_file", path: ev.file, line, editor: true }) });
}
/** "Open diff" on a card. */
export function showDiff(card: number, ev: Ev<"approve_edit">): void {
  const edit = () => post({ type: "show_diff", id: ev.id });
  const lines = fullScreen() && !inTab ? wholeDiff(ev.diff || "", ev.new || "") : [];
  if (!lines.length || lines.length > MOST) { edit(); return; }
  show({ title: ev.path, file: "", lines, at: firstChange(lines), card, edit });
}
/** The next change to answer takes the place of one that was answered there. */
export function nextDiff(card: number, ev: Ev<"approve_edit">): void {
  const shown = untrack(() => all("card").find((c) => c.id === view()?.card));
  const fits = () => { const n = wholeDiff(ev.diff || "", ev.new || "").length; return n > 0 && n <= MOST; };  // else VS Code's own diff would open unasked
  if (fullScreen() && fileOpen() && shown && shown.state !== "open" && fits()) showDiff(card, ev);
}
/** Another page takes its place. */
export function fileHide(): void { document.body.classList.remove("fl-open"); setView(null); }
export function fileClose(): void {
  if (!document.body.classList.contains("fl-open")) return;
  fileHide();
  sideSync();
  flush();
  if (from?.isConnected && from.checkVisibility({ visibilityProperty: true })) from.focus(); else input.focus();
}

export function mountFilePage(): void {
  const card = () => all("card").find((c) => c.id === view()?.card);
  const count = (cls: string) => view()?.lines.filter((l) => l.cls === cls).length ?? 0;
  const answer = (yes: boolean) => { const c = card(); if (c?.ev.type === "approve_edit") answerEdit(c.id, c.ev.id, yes); input.focus(); };
  render(() => <Show when={view()}>{(v) => <>
    <span class="ov-title"><bdi>{v().title}</bdi></span>
    <Show when={count("diff-add") + count("diff-del")}><span class="stats"><Show when={count("diff-add")}><span class="stat-add">{"+" + count("diff-add")}</span></Show>{" "}<Show when={count("diff-del")}><span class="stat-del">{"-" + count("diff-del")}</span></Show></span></Show>
    <Show when={card()?.state === "open"}><span class="card-actions">
      <IconButton kind="primary" name="Accept" path={CODICON.check} onPress={() => answer(true)} />
      <IconButton kind="outline" name="Reject" path={CODICON.close} onPress={() => answer(false)} /></span></Show>
    <button class="fl-out" data-tip="Open in editor" aria-label="Open in editor" onClick={() => v().edit()}>
      <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M9.5 2.8h3.7v3.7M13.2 2.8 7.8 8.2M11.5 9.8v3.4H2.8V4.5h3.4" /></svg></button>
  </>}</Show>, byId("flHead"));
  render(() => <For each={view()?.lines ?? []} keyed={false}>{(l) => <div class={["fl-l", l().cls]}><span class="fl-n" aria-hidden="true">{l().n}</span><span>{l().text || " "}</span></div>}</For>, byId("flBody"));
  // The chat with that change was left: nothing to read or answer any more.
  watch(() => !!view()?.card && !card(), (gone) => { if (gone) fileClose(); });
  watch(() => view()?.title, (t) => byId("filePage").setAttribute("aria-label", t ? "File " + t : "File"));
  byId("flBack").onclick = fileClose;
  // It may have changed: by the run, or by hand in the editor.
  const again = () => { if (fileOpen() && !untrack(view)?.card) post({ type: "files", op: "again" }); };
  watch(() => s.busy, (busy) => { if (!busy) again(); });
  window.addEventListener("focus", again);
  // From the message box and the files list too: Esc puts the file away first; the next one stops a run.
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !fileOpen() || !document.body.classList.contains("side-open") || !(escFor("filePage", e) || e.target === input || (e.target instanceof Node && byId("fsTree").contains(e.target)))) return;
    e.preventDefault(); e.stopImmediatePropagation();
    fileClose();
  }, true);
}
