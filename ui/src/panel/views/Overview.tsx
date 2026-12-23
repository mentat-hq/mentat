// Overview (inbox icon in the mode strip), the one place for status (issue 293): this chat's work grouped like Claude's
// Overview (Waiting on you, Working, Queued, Done), then SSH hosts, the context and the GPU queue (odin). It opens
// beside the chat when there is room, else over it, so opening it moves nothing.
import { createSignal, flush, For, Show } from "solid-js";
import { render } from "@solidjs/web";
import type { JSX } from "@solidjs/web";
import { byId, nodes } from "../../shared/dom";
import { post } from "../host";
import { closeUsage, focusInput, hidePop, jumpToAsk, lastUserText, openSplit, s, setOvFrom, shortTitle } from "../store";
import { cxClose, cxCounts, cxOpen, cxSend } from "./Context";
import { escFor, showRight, sideSync } from "./FullScreen";
import { askGpu, gpuDur, gpuQueue, gpuRows, gpuVram, hasGpuQueue, VramBar } from "./Gpu";
import type { Vram } from "./Gpu";
import { askHosts, busyHosts, hostError, hostRows, Hosts } from "./Hosts";
import type { HostRow } from "./Hosts";
import { Icon, named } from "./OvParts";
import type { IconName } from "./OvParts";

interface OvRow { key: string; k: string; ico: IconName; t: string; s: string; tm: string; act: string; tip?: string; open?: () => void }
interface OvModel {
  wait: OvRow[]; work: OvRow[]; queue: OvRow[]; done: OvRow[];
  gpu: OvRow[] | null; vram: Vram | null;
  hosts: HostRow[]; hostError: string;
  cx: OvRow;
  nothing: boolean;
}
type SecId = "ovWait" | "ovWork" | "ovQueue" | "ovDone" | "ovHosts" | "ovGpu";

const DONE_SHOWN = 20, TICK_MS = 1000;
const HOW: Record<string, string> = { done: "Done", stopped: "Stopped", failed: "Failed", unfinished: "Not finished" };
// Looked up when used: the worker's own page loads this file too, and has none of them.
const log = () => byId("log"), ovBtn = () => byId("ovBtn");

const [model, setModel] = createSignal<OvModel | null>(null);
const [shut, setShut] = createSignal<readonly SecId[]>([]);

// Cards that wait on the person carry what they are about (ovTag at creation); answered ones lose their buttons.
export function ovTag(card: HTMLElement, kind: string, title: string): void {
  const j = Array.from(s.jobs.values()).findLast((x) => x.status === "working" || x.status === "needs");
  Object.assign(card.dataset, { ovKind: kind, ovTitle: title.replace(/\s+/g, " ").trim().slice(0, 200), ovAt: String(Date.now()), ovJob: j ? j.title : "" });
}
export const ovPending = (): HTMLElement[] => nodes(log(), ".card[data-ov-kind]").filter((c) => c.querySelector(".card-actions button, .card-actions input"));
const ovAgo = (t: number | undefined): string => (t ? gpuDur((Date.now() - t) / 1000) : "");

function openCard(card: HTMLElement): void {
  ovClose();
  jumpToAsk(card);
  card.querySelector<HTMLElement>(".card-actions input, .card-actions button.primary")?.focus({ preventScroll: true });
}
function openJob(id: number): void {
  const j = s.jobs.get(id);
  ovClose();
  if (j) { openSplit(j); setOvFrom(true); }
}

function ovModel(): OvModel {
  const wait = ovPending().map((c, i): OvRow => ({ key: "card:" + c.dataset.ovAt, k: "wait", ico: "wait", t: c.dataset.ovTitle || "",
    s: c.dataset.ovKind + (c.dataset.ovJob ? " · " + c.dataset.ovJob : ""), tm: ovAgo(Number(c.dataset.ovAt)), act: "card:" + i, open: () => openCard(c) }));
  const all = Array.from(s.jobs.values());
  const work = all.filter((j) => j.status === "working" || j.status === "needs").map((j): OvRow => {
    const st = j.steps.length ? " · " + Math.min(j.done, j.steps.length) + "/" + j.steps.length : "", needs = j.status === "needs";
    return { key: "job:" + j.id, k: needs ? "wait" : "work", ico: needs ? "wait" : "work", t: j.title, s: (needs ? "Needs you" : j.now || "Starting") + st, tm: ovAgo(j.start), act: "job:" + j.id, open: () => openJob(j.id) };
  });
  if (s.busy && !s.curJob) work.push({ key: "reply", k: "work", ico: "work", t: shortTitle(lastUserText()) || "Reply", s: s.curAction || "Thinking", tm: ovAgo(s.workStart), act: "" });
  const queue = s.queuedTasks.map((t, i): OvRow => ({ key: "queue:" + i, k: "queue", ico: "queue", t: t.text || "Image", s: t.mode === "steer" ? "Steers this run" : s.queuePaused ? "Paused" : "After this run", tm: "", act: "queue",
    open: () => { ovClose(); focusInput(); } }));
  const done = all.filter((j) => HOW[j.status]).sort((a, b) => (b.end || 0) - (a.end || 0)).slice(0, DONE_SHOWN).map((j): OvRow => ({ key: "job:" + j.id, k: j.status === "done" ? "done" : "stop", ico: j.status === "done" ? "done" : "stop",
    t: j.title, s: HOW[j.status] + (j.tools ? " · " + j.tools + (j.tools === 1 ? " step" : " steps") : ""), tm: ovAgo(j.end), act: "job:" + j.id, open: () => openJob(j.id) }));
  const gpu = gpuRows(), hosts = hostRows();
  return { wait: named(wait), work, queue, done, gpu: gpu && named(gpu), vram: gpuVram(), hosts, hostError: hostError(),
    cx: { key: "cx", k: "cx", ico: "cx", t: "Context", s: cxCounts(), tm: "", act: "cx:", open: cxOpen },
    nothing: !wait.length && !work.length && !queue.length && !done.length && !busyHosts().length };
}

const Row = (p: { row: OvRow }): JSX.Element =>
  <li class={["ov-row", "k-" + p.row.k, { inert: !p.row.act }]} tabindex={p.row.act ? 0 : undefined} data-act={p.row.act || undefined} data-tip={p.row.tip || undefined}
    onClick={() => p.row.open?.()} onKeyDown={(e) => { if ((e.key === "Enter" || e.key === " ") && p.row.act) { e.preventDefault(); e.currentTarget.click(); } }}>
    <span class="ov-ico"><Icon name={p.row.ico} /></span>
    <span class="ov-txt"><div class="ov-t">{p.row.t}</div><Show when={p.row.s}><div class="ov-s">{p.row.s}</div></Show></span>
    <span class="ov-tm">{p.row.tm}</span>
  </li>;
const Rows = (p: { rows: OvRow[] }): JSX.Element =>
  <ul class="ov-rows"><For each={p.rows} keyed={(r) => r.key}>{(r) => <Row row={r()} />}</For></ul>;

const toggle = (id: SecId): void => { setShut((x) => (x.includes(id) ? x.filter((y) => y !== id) : [...x, id])); ovRender(); };
function Section(p: { id: SecId; name: string; count: number; cls?: string; extra?: JSX.Element; children: JSX.Element }): JSX.Element {
  const isShut = () => shut().includes(p.id);
  return <section class={["ov-sec", p.cls, { shut: isShut() }]} id={p.id}>
    <button class="ov-sh" data-sec={p.id} aria-expanded={isShut() ? "false" : "true"} onClick={() => toggle(p.id)}>
      <Icon name="chev" w={1.6} /><span>{p.name}</span><span class="ov-n">{"· " + p.count}</span>{p.extra}</button>
    {p.children}
  </section>;
}
const List = (p: { id: SecId; name: string; rows: OvRow[] }): JSX.Element =>
  <Show when={p.rows.length}><Section id={p.id} name={p.name} count={p.rows.length}><Rows rows={p.rows} /></Section></Show>;

const Top = (p: { m: OvModel }): JSX.Element => <>
  <List id="ovWait" name="Waiting on you" rows={p.m.wait} />
  <List id="ovWork" name="Working" rows={p.m.work} />
  <List id="ovQueue" name="Queued" rows={p.m.queue} />
  <List id="ovDone" name="Done" rows={p.m.done} />
  <Show when={p.m.nothing}><div class="ov-empty"><Icon name="inbox" w={1.3} /><span>Nothing running</span></div></Show>
</>;
const Mid = (p: { m: OvModel }): JSX.Element =>
  <Show when={p.m.hosts.length} fallback={<Show when={p.m.hostError}><Hosts hosts={[]} error={p.m.hostError} /></Show>}>
    <Section id="ovHosts" name="SSH hosts" count={p.m.hosts.length}><div class="ov-rows"><Hosts hosts={p.m.hosts} error={p.m.hostError} /></div></Section>
  </Show>;
const FREE: OvRow = { key: "free", k: "gw", ico: "idle", t: "GPU free", s: "", tm: "", act: "" };
const End = (p: { m: OvModel }): JSX.Element => <>
  <ul class="ov-rows ov-cx"><Row row={p.m.cx} /></ul>
  <Show when={p.m.gpu}>{(rows) => <Section id="ovGpu" name="GPU" count={rows().length} cls="ov-gpu" extra={<VramBar vram={p.m.vram} />}><Rows rows={rows().length ? rows() : [FREE]} /></Section>}</Show>
</>;

export const ovIsOpen = (): boolean => document.body.classList.contains("ov-open");
export function ovRender(): void { setModel(ovModel()); flush(); }
export function ovChanged(): void { ovBadge(); if (ovIsOpen()) ovRender(); }

const badgeCount = (n: number): string => (n > 9 ? "9+" : n > 0 ? String(n) : "");  // status icon badges stay one glyph wide
export function ovBadge(): void {
  const n = ovPending().length || Array.from(s.jobs.values()).filter((j) => j.status === "needs").length;  // a card and the job it stops are one wait
  ovBtn().classList.toggle("needs", n > 0);
  byId("ovBtnN").textContent = byId("fsOvN").textContent = badgeCount(n);
  const snap = gpuQueue(), run = snap?.running[0], gw = snap ? snap.waiting.length : 0, on = busyHosts();
  ovBtn().classList.toggle("running", !!s.curJob || on.length > 0);
  ovBtn().dataset.tip = n ? n + " waiting on you" : on.length ? "Running on " + (on.length === 1 ? on[0] : on.length + " hosts") : run ? "GPU: " + run.name + (gw ? ", " + gw + " waiting" : "") : "Overview";
}
export function ovOpen(): void {
  hidePop(); closeUsage(); cxClose();
  ovRender();
  showRight("ov-open"); ovBtn().classList.add("open"); sideSync();
  askHosts(); cxSend({ op: "get" });
  if (hasGpuQueue()) askGpu();
  byId("ovBack").focus();
}
export function ovClose(): void { document.body.classList.remove("ov-open"); ovBtn().classList.remove("open"); sideSync(); }
/** The Overview's button in the mode strip. */
export function ovPress(): void { if (ovIsOpen()) ovClose(); else ovOpen(); }

export function mountOverview(): void {
  render(() => <Show when={model()}>{(m) => <Top m={m()} />}</Show>, byId("ovTop"));
  render(() => <Show when={model()}>{(m) => <Mid m={m()} />}</Show>, byId("ovMid"));
  render(() => <Show when={model()}>{(m) => <End m={m()} />}</Show>, byId("ovEnd"));
  flush();
  ovBtn().onclick = (e) => { e.stopPropagation(); ovPress(); };
  ovBtn().onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); ovPress(); } };
  byId("ovBack").onclick = () => { ovClose(); focusInput(); };
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && ovIsOpen() && escFor("overview", e)) { ovClose(); focusInput(); } });
  setInterval(() => { if (document.hidden) return; ovBadge(); if (ovIsOpen()) ovRender(); }, TICK_MS);
  // The badge follows the cards the moment they appear or go, not up to a second later (a picture taken in
  // that second showed the icon lit or not depending on timing). The interval above stays for job changes.
  let queued = false;
  new MutationObserver(() => { if (queued) return; queued = true; requestAnimationFrame(() => { queued = false; ovBadge(); }); })
    .observe(log(), { childList: true, subtree: true });
  askGpu();
  askHosts();
}
