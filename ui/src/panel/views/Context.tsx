// Context page (a row of the Overview): what the model gets with every message (instructions, pins, notes) and saved
// items, from the folder's store (src/mentat/context.py). Same frame as the Overview.
import { createSignal, flush, For, Show } from "solid-js";
import { render } from "@solidjs/web";
import type { JSX } from "@solidjs/web";
import { byId } from "../../shared/dom";
import { post } from "../host";
import { closeUsage, focusInput, hidePop } from "../store";
import { escFor, showRight, sideSync } from "./FullScreen";
import { Icon, isIcon, named, within } from "./OvParts";
import type { IconName } from "./OvParts";
import { ovChanged, ovClose, ovOpen } from "./Overview";

export interface ContextData {
  window?: number; budget?: number; tokens: number;
  rules: { label: string; sub: string; rules?: number; tokens: number }[];
  pins: { kind: string; path: string; start?: number; end?: number; how: string; tokens: number }[];
  notes: { text: string; by?: string; at?: number }[];
  saved: { name: string; title?: string; kind: string; by?: string; at?: number }[];
}
type SecId = "cxRules" | "cxPins" | "cxNotes" | "cxSaved";
interface CxRow { key: string; ico: IconName; t: string; s: string; tm: string; act: string; tip?: string; cls?: string; open?: () => void; rm?: { id: string; tip: string; go: () => void } }

const WINDOW = 32768, BUDGET = 3000;
const HOW: Record<string, string> = { whole: "", outline: "outline", lines: "", list: "file list", missing: "missing" };
const cxPage = byId("cxPage"), cxBody = byId("cxBody"), cxTok = byId("cxTok"), cxBarFill = byId("cxBarFill"), cxMeter = byId("cxMeter");

// now: when it was drawn, so every "5 m" on the page is from the same moment.
const [view, setView] = createSignal<{ data: ContextData; noteOpen: boolean; shut: readonly SecId[]; now: number } | null>(null);
let cxData: ContextData | null = null, noteOpen = false, shut: readonly SecId[] = [];

export const cxSend = (m: Record<string, unknown> & { op: string }): void => post({ ...m, type: "context" });
export const cxIsOpen = (): boolean => document.body.classList.contains("cx-open");
/** For the Overview's Context row: "2 pinned · 1 note". */
export function cxCounts(): string {
  const pins = cxData?.pins.length || 0, notes = cxData?.notes.length || 0;
  return pins + " pinned · " + notes + (notes === 1 ? " note" : " notes");
}

const cxK = (n: number): string => (n >= 1000 ? (n / 1000).toFixed(1).replace(/\.0$/, "") + "k" : String(n || 0));
function cxAgo(at: number | undefined, now: number): string {
  const s = Math.max(0, now / 1000 - (at || 0));
  return s < 60 ? "now" : s < 3600 ? Math.floor(s / 60) + " m" : s < 86400 ? Math.floor(s / 3600) + " h" : Math.floor(s / 86400) + " d";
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
    onClick={(e) => { if (!within(e, ".cx-rm")) p.row.open?.(); }}
    onKeyDown={(e) => { if ((e.key === "Enter" || e.key === " ") && e.target === e.currentTarget) { e.preventDefault(); e.currentTarget.click(); } }}>
    <span class="ov-ico"><Icon name={p.row.ico} w={1.4} /></span>
    <span class="ov-txt"><div class="ov-t">{p.row.t}</div><div class="ov-s">{p.row.s}</div></span>
    <span class="ov-tm">{p.row.tm}</span>
    <Show when={p.row.rm}>{(rm) => <button class="cx-rm" data-rm={rm().id} data-tip={rm().tip} aria-label={rm().tip} onClick={() => rm().go()}><Icon name="x" w={1.6} /></button>}</Show>
  </li>;

function Section(p: { id: SecId; name: string; rows: CxRow[]; shut: readonly SecId[]; empty: string; add?: { tip: string; go: () => void }; first?: JSX.Element; hasFirst?: boolean }): JSX.Element {
  const isShut = () => p.shut.includes(p.id);
  return <section class={["ov-sec", { shut: isShut() }]} id={p.id}>
    <div class="ov-sh cx-sh">
      <button class="cx-shb" data-sec={p.id} aria-expanded={isShut() ? "false" : "true"} onClick={() => { shut = shut.includes(p.id) ? shut.filter((x) => x !== p.id) : [...shut, p.id]; cxRender(); }}>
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
  else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); noteOpen = false; cxRender(); }
}
const NewNote = (): JSX.Element =>
  <li class="ov-row cx-row cx-new" id="cxNewNote"><span class="ov-ico"><Icon name="note" w={1.4} /></span>
    <input class="cx-in" id="cxNoteIn" type="text" spellcheck="false" maxlength="300" placeholder="Note for mentat" aria-label="Note for mentat" onKeyDown={noteKey} />
    <span class="ov-tm cx-enter">↵</span></li>;

function Page(p: { data: ContextData; noteOpen: boolean; shut: readonly SecId[]; now: number }): JSX.Element {
  return <>
    <Section id="cxRules" name="Instructions" shut={p.shut} rows={ruleRows(p.data)} empty="" hasFirst={true} />
    <Section id="cxPins" name="Pinned" shut={p.shut} rows={pinRows(p.data)} empty="Pin files mentat should always see" add={{ tip: "Pin file or folder", go: () => cxSend({ op: "pin_pick" }) }} />
    <Section id="cxNotes" name="Notes" shut={p.shut} rows={noteRows(p.data, p.now)} empty="Facts mentat should remember" hasFirst={p.noteOpen}
      add={{ tip: "Add note", go: () => { noteOpen = true; shut = shut.filter((x) => x !== "cxNotes"); cxRender(); } }} first={<Show when={p.noteOpen}><NewNote /></Show>} />
    <Section id="cxSaved" name="Saved" shut={p.shut} rows={savedRows(p.data, p.now)} empty="Reports and plans mentat saves" />
  </>;
}

function cxRender(): void {
  const d = cxData;
  setView(d ? { data: d, noteOpen, shut, now: Date.now() } : null);
  flush();
  if (!d) return;
  const win = d.window || WINDOW;
  cxTok.textContent = cxK(d.tokens) + " / " + Math.round(win / 1024) + "k";
  cxBarFill.style.width = Math.min(100, (d.tokens / win) * 100).toFixed(1) + "%";
  cxMeter.classList.toggle("over", d.tokens > (d.budget || BUDGET) + d.rules.reduce((a, r) => a + r.tokens, 0));
  cxBody.querySelector<HTMLElement>("#cxNoteIn")?.focus();
}
export function cxOpen(): void {
  hidePop(); closeUsage(); ovClose();
  showRight("cx-open"); sideSync();
  cxRender(); cxSend({ op: "get" });
  byId("cxBack").focus();
}
export function cxClose(): void { document.body.classList.remove("cx-open"); sideSync(); noteOpen = false; }
export function onContext(ev: { type: string; context?: ContextData; op?: string; error?: string }): void {
  if (ev.type === "context_changed") { if (cxIsOpen()) cxSend({ op: "get" }); return; }
  if (ev.context) cxData = ev.context;
  if (ev.op === "note" && !ev.error) noteOpen = false;
  if (cxIsOpen()) cxRender();
  else ovChanged();
}

export function mountContext(): void {
  render(() => <Show when={view()}>{(v) => <Page data={v().data} noteOpen={v().noteOpen} shut={v().shut} now={v().now} />}</Show>, cxBody);
  flush();
  byId("cxBack").onclick = ovOpen;
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && cxIsOpen() && escFor(cxPage.id, e)) { cxClose(); focusInput(); } });
}
