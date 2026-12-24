// Overview (inbox icon in the mode strip), the one place for status (issue 293): this chat's work grouped like Claude's
// Overview (Waiting on you, Working, Queued, Done), then SSH hosts, the context and the GPU queue (odin). It opens
// beside the chat when there is room, else over it, so opening it moves nothing.
import { createMemo, createRoot, createSignal, flush, For, Show } from "solid-js";
import { render } from "@solidjs/web";
import type { JSX } from "@solidjs/web";
import { byId, watch } from "../../shared/dom";
import { shortTitle } from "../../shared/format";
import { jumpToAsk, lastUserText } from "../chat";
import { isOpen, openSplit } from "../jobs";
import { itemEl, jobOf, ovPending, put, s, v } from "../store";
import { input } from "./Composer";
import { cxClose, cxCounts, cxOpen, cxSend } from "./Context";
import { fileOpen } from "./FilePage";
import { escFor, showRight, sideSync } from "./FullScreen";
import { askGpu, gpuDur, gpuQueue, gpuRows, gpuVram, hasGpuQueue, VramBar } from "./Gpu";
import type { Vram } from "./Gpu";
import { askHosts, busyHosts, hostError, hostRows, Hosts } from "./Hosts";
import type { HostRow } from "./Hosts";
import { Icon, named } from "./OvParts";
import type { IconName } from "./OvParts";
import { hidePop } from "./StepPop";
import { closeUsage } from "./Usage";

interface OvRow { key: string; k: string; ico: IconName; t: string; s: string; tm: string; act: string; tip?: string; open?: () => void }
interface OvModel {
  wait: OvRow[]; work: OvRow[]; queue: OvRow[]; done: OvRow[];
  gpu: OvRow[] | null; vram: Vram | null;
  hosts: HostRow[]; hostError: string;
  cx: OvRow;
  nothing: boolean;
}
type SecId = "ovWait" | "ovWork" | "ovQueue" | "ovDone" | "ovHosts" | "ovGpu";

const DONE_SHOWN = 20;
const HOW: Record<string, string> = { done: "Done", stopped: "Stopped", failed: "Failed", unfinished: "Not finished" };
const ovBtn = byId("ovBtn");

const [open, setOpen] = createSignal(false);
const [shut, setShut] = createSignal<readonly SecId[]>([]);

const ovAgo = (t: number): string => (t ? gpuDur((s.now - t) / 1000) : "");

function openCard(id: number): void {
  ovClose();
  jumpToAsk(id);
  itemEl.get(id)?.querySelector<HTMLElement>(".card-actions input, .card-actions button.primary")?.focus({ preventScroll: true });
}
function openJob(id: number): void {
  ovClose();
  if (jobOf(id)) { openSplit(id); v.ovFrom = true; }
}

function ovModel(): OvModel {
  const wait = ovPending().map(({ id, waits: w }, i): OvRow => ({ key: "card:" + id, k: "wait", ico: "wait", t: w.title,
    s: w.kind + (w.job ? " · " + w.job : ""), tm: ovAgo(w.at), act: "card:" + i, open: () => openCard(id) }));
  const work = s.jobs.filter(isOpen).map((j): OvRow => {
    const st = j.steps.length ? " · " + Math.min(j.done, j.steps.length) + "/" + j.steps.length : "", needs = j.status === "needs";
    return { key: "job:" + j.id, k: needs ? "wait" : "work", ico: needs ? "wait" : "work", t: j.title, s: (needs ? "Needs you" : j.now || "Starting") + st, tm: ovAgo(j.start), act: "job:" + j.id, open: () => openJob(j.id) };
  });
  if (s.busy && !s.curJob) work.push({ key: "reply", k: "work", ico: "work", t: shortTitle(lastUserText()) || "Reply", s: s.curAction || "Thinking", tm: ovAgo(v.workStart), act: "" });
  const queue = s.queuedTasks.map((t): OvRow => ({ key: "queue:" + t.id, k: "queue", ico: "queue", t: t.text || "Image", s: t.mode === "steer" ? "Steers this run" : s.queuePaused ? "Paused" : "After this run", tm: "", act: "queue",
    open: () => { ovClose(); input.focus(); } }));
  const done = s.jobs.filter((j) => HOW[j.status]).sort((a, b) => b.end - a.end).slice(0, DONE_SHOWN).map((j): OvRow => ({ key: "job:" + j.id, k: j.status === "done" ? "done" : "stop", ico: j.status === "done" ? "done" : "stop",
    t: j.title, s: HOW[j.status] + (j.tools ? " · " + j.tools + (j.tools === 1 ? " step" : " steps") : ""), tm: ovAgo(j.end), act: "job:" + j.id, open: () => openJob(j.id) }));
  const gpu = gpuRows(), hosts = hostRows();
  return { wait, work, queue, done, gpu: gpu && named(gpu), vram: gpuVram(), hosts, hostError: hostError(),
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

const toggle = (id: SecId): void => { setShut((x) => (x.includes(id) ? x.filter((y) => y !== id) : [...x, id])); };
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
/** Everything the page and the badge show is state, so they follow a change by themselves; this draws what is still due. */
export function ovBadge(): void { flush(); }

const badgeCount = (n: number): string => (n > 9 ? "9+" : n > 0 ? String(n) : "");  // status icon badges stay one glyph wide
export const waiting = (): number => ovPending().length || s.jobs.filter((j) => j.status === "needs").length;  // a card and the job it stops are one wait
function ovTip(): string {
  const n = waiting(), on = busyHosts(), gpu = gpuQueue(), run = gpu?.running[0], behind = gpu?.waiting.length;
  if (n) return n + " waiting on you";
  if (on.length) return "Running on " + (on.length === 1 ? on[0] : on.length + " hosts");
  return run ? "GPU: " + run.name + (behind ? ", " + behind + " waiting" : "") : "Overview";
}
export function ovOpen(): void {
  hidePop(); closeUsage(); cxClose();
  setOpen(true);
  put((x) => { x.now = Date.now(); });
  showRight("ov-open"); ovBtn.classList.add("open"); sideSync();
  askHosts(); cxSend({ op: "get" });
  if (hasGpuQueue()) askGpu();
  byId("ovBack").focus();
}
export function ovClose(): void { document.body.classList.remove("ov-open"); ovBtn.classList.remove("open"); sideSync(); setOpen(false); flush(); }
/** The Overview's button in the mode strip. */
export function ovPress(): void { if (ovIsOpen() && !fileOpen()) ovClose(); else ovOpen(); }

export function mountOverview(): void {
  createRoot(() => {
    // While the page is closed it keeps what it last showed, so a ticking time costs nothing then.
    const model = createMemo((last?: OvModel) => (open() ? ovModel() : last));
    render(() => <Show when={model()}>{(m) => <Top m={m()} />}</Show>, byId("ovTop"));
    render(() => <Show when={model()}>{(m) => <Mid m={m()} />}</Show>, byId("ovMid"));
    render(() => <Show when={model()}>{(m) => <End m={m()} />}</Show>, byId("ovEnd"));
  });
  watch(waiting, (n) => { ovBtn.classList.toggle("needs", n > 0); byId("ovBtnN").textContent = byId("fsOvN").textContent = badgeCount(n); });
  watch(() => !!s.curJob || busyHosts().length > 0, (on) => ovBtn.classList.toggle("running", on));
  watch(ovTip, (tip) => { ovBtn.dataset.tip = tip; });
  ovBtn.onclick = (e) => { e.stopPropagation(); ovPress(); };
  ovBtn.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); ovPress(); } };
  byId("ovBack").onclick = () => { ovClose(); input.focus(); };
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && ovIsOpen() && escFor("overview", e)) { ovClose(); input.focus(); } });
}
