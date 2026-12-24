// Overview (inbox icon in the mode strip), the one place for status (issue 293): this chat's work grouped like Claude's
// Overview (Waiting on you, Working, Queued, Done). Its tabs also hold the context and the SSH hosts (Tabs.tsx). It
// opens beside the chat when there is room, else over it, so opening it moves nothing.
import { createMemo, createRoot, createSignal, flush, For, Show } from "solid-js";
import { render } from "@solidjs/web";
import type { JSX } from "@solidjs/web";
import { byId, watch } from "../../shared/dom";
import { shortDur, shortTitle } from "../../shared/format";
import { jumpToAsk, lastUserText } from "../chat";
import { isOpen, openSplit } from "../jobs";
import { itemEl, jobOf, ovPending, put, s, v } from "../store";
import { input } from "./Composer";
import { cxClose, cxIsOpen } from "./Context";
import { fileOpen } from "./FilePage";
import { escFor, showRight, sideSync } from "./FullScreen";
import { askHosts, busyHosts, hasHosts, hostError, hostRows, Hosts } from "./Hosts";
import type { HostRow } from "./Hosts";
import { Icon } from "./OvParts";
import type { IconName } from "./OvParts";
import { hidePop } from "./StepPop";
import { focusTab, Tabs } from "./Tabs";
import { closeUsage } from "./Usage";

interface OvRow { key: string; k: string; ico: IconName; t: string; s: string; tm: string; act: string; tip?: string; open?: () => void }
interface OvModel {
  wait: OvRow[]; work: OvRow[]; queue: OvRow[]; done: OvRow[];
  hosts: HostRow[]; hostError: string;
  nothing: boolean;
}
type SecId = "ovWait" | "ovWork" | "ovQueue" | "ovDone";

const DONE_SHOWN = 20;
const HOW: Record<string, string> = { done: "Done", stopped: "Stopped", failed: "Failed", unfinished: "Not finished" };
const ovBtn = byId("ovBtn");

const [open, setOpen] = createSignal(false);
const [onHosts, setOnHosts] = createSignal(false);
const tab = (): "ov" | "hosts" => (onHosts() && hasHosts() ? "hosts" : "ov");
const [shut, setShut] = createSignal<readonly SecId[]>([]);

const ovAgo = (t: number): string => (t ? shortDur((s.now - t) / 1000) : "");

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
  const hosts = hostRows();
  for (const r of hosts.flatMap((h) => h.runs).filter((x) => x.kind === "job" || !s.busy)) work.push({ key: "host:" + r.id, k: "work", ico: "work", t: r.what, s: "On " + r.host, tm: "", act: "host:" + r.id, open: () => ovOpen("hosts") });
  return { wait, work, queue, done, hosts, hostError: hostError(), nothing: !wait.length && !work.length && !queue.length && !done.length };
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
function Section(p: { id: SecId; name: string; count: number; children: JSX.Element }): JSX.Element {
  const isShut = () => shut().includes(p.id);
  return <section class={["ov-sec", { shut: isShut() }]} id={p.id}>
    <button class="ov-sh" data-sec={p.id} aria-expanded={isShut() ? "false" : "true"} onClick={() => toggle(p.id)}>
      <Icon name="chev" w={1.6} /><span>{p.name}</span><span class="ov-n">{"· " + p.count}</span></button>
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
const Page = (p: { m: OvModel }): JSX.Element =>
  <Show when={tab() === "hosts"} fallback={<Top m={p.m} />}><div id="ovHosts"><Hosts hosts={p.m.hosts} error={p.m.hostError} /></div></Show>;

export const ovIsOpen = (): boolean => document.body.classList.contains("ov-open");
/** One of the tabs is open: Overview, Context or Hosts. */
export const tabsOpen = (): boolean => ovIsOpen() || cxIsOpen();
/** Everything the page and the badge show is state, so they follow a change by themselves; this draws what is still due. */
export function ovBadge(): void { flush(); }

export const badgeCount = (n: number): string => (n > 9 ? "9+" : n > 0 ? String(n) : "");  // status icon badges stay one glyph wide
export const waiting = (): number => ovPending().length || s.jobs.filter((j) => j.status === "needs").length;  // a card and the job it stops are one wait
function ovTip(): string {
  const n = waiting(), on = busyHosts();
  if (n) return n + " waiting on you";
  return on.length ? "Running on " + (on.length === 1 ? on[0] : on.length + " hosts") : "Overview";
}
export function ovOpen(at: "ov" | "hosts" = "ov"): void {
  hidePop(); closeUsage(); cxClose();
  setOnHosts(at === "hosts"); setOpen(true);
  put((x) => { x.now = Date.now(); });
  showRight("ov-open"); sideSync();
  askHosts();
  focusTab("overview");
}
export function ovClose(): void { document.body.classList.remove("ov-open"); sideSync(); setOpen(false); flush(); }
/** The Overview's button in the mode strip. */
export function ovPress(): void { if (tabsOpen() && !fileOpen()) { ovClose(); cxClose(); } else ovOpen(); }

export function mountOverview(): void {
  createRoot(() => {
    // While the page is closed it keeps what it last showed, so a ticking time costs nothing then.
    const model = createMemo((last?: OvModel) => (open() ? ovModel() : last));
    render(() => <Show when={model()}>{(m) => <Page m={m()} />}</Show>, byId("ovBody"));
    render(() => <Tabs on={tab()} />, byId("ovTabs"));
  });
  watch(waiting, (n) => { ovBtn.classList.toggle("needs", n > 0); byId("ovBtnN").textContent = byId("fsOvN").textContent = badgeCount(n); });
  watch(() => !!s.curJob || busyHosts().length > 0, (on) => ovBtn.classList.toggle("running", on));
  watch(() => onHosts() && !hasHosts(), (gone) => {  // the last host went away: its tab too
    if (!gone) return;
    setOnHosts(false);
    queueMicrotask(() => { if (ovIsOpen() && document.activeElement === document.body) focusTab("overview"); });
  });
  watch(ovTip, (tip) => { ovBtn.dataset.tip = tip; });
  ovBtn.onclick = (e) => { e.stopPropagation(); ovPress(); };
  ovBtn.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); ovPress(); } };
  byId("ovBack").onclick = () => { ovClose(); input.focus(); };
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && ovIsOpen() && escFor("overview", e)) { ovClose(); input.focus(); } });
}
