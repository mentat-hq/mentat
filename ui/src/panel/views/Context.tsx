// Context page (a tab beside the Overview): what the model gets with every message (instructions, pins, notes) and saved
// items, from the folder's store (src/mentat/context.py). Same frame as the Overview.
import { createMemo, createRoot, createSignal, flush, For, Show } from "solid-js";
import { render } from "@solidjs/web";
import type { JSX } from "@solidjs/web";
import { byId, closest, watch } from "../../shared/dom";
import type { ContextData, ContextSaved, Ev } from "../events";
import { post } from "../host";
import { put, s } from "../store";
import { input } from "./Composer";
import { escFor, showRight, sideSync } from "./FullScreen";
import { Icon, isIcon, named } from "./OvParts";
import type { IconName } from "./OvParts";
import { ovClose } from "./Overview";
import { hidePop } from "./StepPop";
import { focusTab, Tabs } from "./Tabs";
import { closeUsage } from "./Usage";

type SecId = "cxRules" | "cxPins" | "cxNotes" | "cxSaved";
interface CxRow { key: string; ico: IconName; t: string; s: string; tm: string; act: string; tip?: string; cls?: string; open?: () => void; rm?: { id: string; tip: string; go: () => void } }

const WINDOW = 32768, BUDGET = 3000;
const HOW: Record<string, string> = { whole: "", outline: "outline", lines: "", list: "file list", missing: "missing" };

const [data, setData] = createSignal<ContextData | null>(null);
const [open, setOpen] = createSignal(false), [noteOpen, setNoteOpen] = createSignal(false);
const [shut, setShut] = createSignal<readonly SecId[]>([]);

export function cxSend(m: { op: string; [field: string]: unknown }): void { post({ ...m, type: "context" }); }
/** What was saved in the open chat. A deleted item leaves the folder's list, not the chat's. */
export const chatSaved = (): ContextSaved[] => data()?.saved.filter((x) => data()?.chat_saved?.includes(x.name)) ?? [];
/** Another chat is open now, with these. */
export function setChatSaved(names: string[]): void { setData((d) => d && { ...d, chat_saved: names }); }
export const cxIsOpen = (): boolean => document.body.classList.contains("cx-open");

const cxK = (n: number): string => (n >= 1000 ? (n / 1000).toFixed(1).replace(/\.0$/, "") + "k" : String(n || 0));
function cxAgo(at: number | undefined, now: number): string {
  const sec = Math.max(0, now / 1000 - (at || 0));
  return sec < 60 ? "now" : sec < 3600 ? Math.floor(sec / 60) + " m" : sec < 86400 ? Math.floor(sec / 3600) + " h" : Math.floor(sec / 86400) + " d";
}
const parts = (path: string): string[] => path.replace(/\/+$/, "").split("/");
const cxBase = (path: string): string => parts(path).pop() || path;
const cxDir = (path: string): string => parts(path).slice(0, -1).join("/");
const capital = (t: string): string => t.charAt(0).toUpperCase() + t.slice(1);

const ruleRows = (d: ContextData): CxRow[] => d.rules.map((r, i) => ({ key: "rules:" + i, ico: "rules", t: r.label, s: r.sub + (r.rules ? " · " + r.rules + (r.rules === 1 ? " rule" : " rules") : ""),
  tm: cxK(r.tokens), act: "rules:" + i, open: () => cxSend({ op: "open", what: "rules", index: i }) }));
const pinRows = (d: ContextData): CxRow[] => named(d.pins.map((p, i): CxRow => ({ key: [p.kind, p.path, p.start, p.end].join(":"), ico: p.kind === "folder" ? "folder" : p.kind === "lines" ? "lines" : "file",
  t: p.kind === "folder" ? cxBase(p.path) + "/" : cxBase(p.path) + (p.start ? " " + p.start + "–" + (p.end || p.start) : ""),
  s: [cxDir(p.path), HOW[p.how]].filter(Boolean).join(" · ") || "Project folder", tm: p.how === "missing" ? "" : cxK(p.tokens),
  tip: p.how === "outline" ? "Big file: names and lines only" : "", cls: p.how === "missing" ? "missing" : "", act: "pin:" + i,
  open: () => cxSend({ op: "open", what: "pin", index: i }), rm: { id: "pin:" + i, tip: "Unpin", go: () => cxSend({ op: "unpin", index: i }) } })));
const noteRows = (d: ContextData, now: number): CxRow[] => named(d.notes.map((n, i): CxRow => ({ key: "note:" + n.at + ":" + n.text, ico: "note", t: n.text, s: (n.by === "mentat" ? "mentat" : "You") + " · " + cxAgo(n.at, now),
  tm: "", cls: n.by === "mentat" ? "by-mentat" : "", act: "note:" + i, rm: { id: "note:" + i, tip: "Delete", go: () => cxSend({ op: "unnote", index: i }) } })));
const savedRows = (d: ContextData, now: number): CxRow[] => named(d.saved.map((x): CxRow => ({ key: "saved:" + x.name, ico: isIcon(x.kind) ? x.kind : "file", t: x.title || x.name,
  s: capital(x.kind) + " · " + (x.by === "mentat" ? "mentat" : "you"), tm: cxAgo(x.at, now), act: "saved:" + x.name,
  open: () => cxSend({ op: "open", what: "saved", name: x.name }), rm: { id: "saved:" + x.name, tip: "Delete", go: () => cxSend({ op: "unsave", name: x.name }) } })));

const Row = (p: { row: CxRow }): JSX.Element =>
  <li class={["ov-row", "cx-row", p.row.cls]} tabindex="0" data-act={p.row.act} data-tip={p.row.tip || undefined}
    onClick={(e) => { if (!closest(e, ".cx-rm")) p.row.open?.(); }}
    onKeyDown={(e) => { if ((e.key === "Enter" || e.key === " ") && e.target === e.currentTarget) { e.preventDefault(); e.currentTarget.click(); } }}>
    <span class="ov-ico"><Icon name={p.row.ico} w={1.4} /></span>
    <span class="ov-txt"><div class="ov-t">{p.row.t}</div><div class="ov-s">{p.row.s}</div></span>
    <span class="ov-tm">{p.row.tm}</span>
    <Show when={p.row.rm}>{(rm) => <button class="cx-rm" data-rm={rm().id} data-tip={rm().tip} aria-label={rm().tip} onClick={() => rm().go()}><Icon name="x" w={1.6} /></button>}</Show>
  </li>;

function Section(p: { id: SecId; name: string; rows: CxRow[]; empty: string; add?: { tip: string; go: () => void }; first?: JSX.Element; hasFirst?: boolean }): JSX.Element {
  const isShut = () => shut().includes(p.id);
  return <section class={["ov-sec", { shut: isShut() }]} id={p.id}>
    <div class="ov-sh cx-sh">
      <button class="cx-shb" data-sec={p.id} aria-expanded={isShut() ? "false" : "true"} onClick={() => setShut((x) => (x.includes(p.id) ? x.filter((y) => y !== p.id) : [...x, p.id]))}>
        <Icon name="chev" w={1.6} /><span>{p.name}</span><span class="ov-n">{"· " + p.rows.length}</span></button>
      <Show when={p.add}>{(add) => <button class="cx-add" data-add={p.id} data-tip={add().tip} aria-label={add().tip} onClick={() => add().go()}><Icon name="plus" w={1.6} /></button>}</Show>
    </div>
    <ul class="ov-rows">{p.first}<For each={p.rows} keyed={(r) => r.key}>{(r) => <Row row={r()} />}</For></ul>
    <Show when={!p.rows.length && !p.hasFirst}><div class="cx-empty">{p.empty}</div></Show>
  </section>;
}

function noteKey(e: KeyboardEvent & { currentTarget: HTMLInputElement }): void {
  const text = e.currentTarget.value.trim();
  if (e.key === "Enter" && text) { e.preventDefault(); cxSend({ op: "note", text }); }
  else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setNoteOpen(false); }
}
const NewNote = (): JSX.Element =>
  <li class="ov-row cx-row cx-new" id="cxNewNote"><span class="ov-ico"><Icon name="note" w={1.4} /></span>
    <input class="cx-in" id="cxNoteIn" type="text" spellcheck="false" maxlength="300" placeholder="Note for mentat" aria-label="Note for mentat" onKeyDown={noteKey} />
    <span class="ov-tm cx-enter">↵</span></li>;

function addNote(): void {
  setNoteOpen(true);
  setShut((x) => x.filter((y) => y !== "cxNotes"));
  flush();
  byId("cxNoteIn").focus();
}

function Page(p: { data: ContextData; now: number }): JSX.Element {
  return <>
    <Show when={p.data.root}>{(root) => <div class="cx-folder" id="cxFolder"><Icon name="folder" w={1.4} /><span><b>{cxBase(root())}</b> · every chat in this folder</span></div>}</Show>
    <Section id="cxRules" name="Instructions" rows={ruleRows(p.data)} empty="" hasFirst={true} />
    <Section id="cxPins" name="Pinned" rows={pinRows(p.data)} empty="Pin files mentat should always see" add={{ tip: "Pin file or folder", go: () => cxSend({ op: "pin_pick" }) }} />
    <Section id="cxNotes" name="Notes" rows={noteRows(p.data, p.now)} empty="Facts mentat should remember" hasFirst={noteOpen()}
      add={{ tip: "Add note", go: addNote }} first={<Show when={noteOpen()}><NewNote /></Show>} />
    <Section id="cxSaved" name="Saved" rows={savedRows(p.data, p.now)} empty="Reports and plans mentat saves" />
  </>;
}
function meter(d: ContextData | null | undefined): void {
  if (!d) return;
  const win = d.window || WINDOW;
  byId("cxTok").textContent = cxK(d.tokens) + " / " + Math.round(win / 1024) + "k";
  byId("cxBarFill").style.width = Math.min(100, (d.tokens / win) * 100).toFixed(1) + "%";
  byId("cxMeter").classList.toggle("over", d.tokens > (d.budget || BUDGET) + d.rules.reduce((a, r) => a + r.tokens, 0));
}

export function cxOpen(): void {
  hidePop(); closeUsage(); ovClose();
  showRight("cx-open"); sideSync();
  setOpen(true);
  put((x) => { x.now = Date.now(); });
  cxSend({ op: "get" });
  focusTab("cxPage");
}
export function cxClose(): void {
  document.body.classList.remove("cx-open");
  sideSync();
  setOpen(false); setNoteOpen(false);
  flush();
}
export function onContext(ev: Ev<"context"> | Ev<"context_changed">): void {
  if (ev.type === "context_changed") { cxSend({ op: "get" }); return; }  // also while closed, so that the Overview opens complete
  if (ev.context) setData(ev.context);
  if (ev.op === "note" && !ev.error) setNoteOpen(false);
  flush();
}

export function mountContext(): void {
  createRoot(() => {
    // While the page is closed it keeps what it last showed, so a ticking time costs nothing then.
    const shown = createMemo((last?: { data: ContextData | null; now: number }) => (open() ? { data: data(), now: s.now } : last));
    render(() => <Show when={shown()?.data}>{(d) => <Page data={d()} now={shown()?.now ?? 0} />}</Show>, byId("cxBody"));
    watch(() => shown()?.data, meter);
    render(() => <Tabs on="cx" />, byId("cxTabs"));
  });
  byId("cxBack").onclick = () => { cxClose(); input.focus(); };
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && cxIsOpen() && escFor("cxPage", e)) { cxClose(); input.focus(); } });
}
