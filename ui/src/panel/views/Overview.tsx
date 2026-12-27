// Overview (inbox icon in the mode strip), the one place for status (issue 293): this chat's work grouped like Claude's
// Overview (Working or Waiting on you, Queued, Done). Its tabs also hold the context and the SSH hosts (Tabs.tsx). It
// opens beside the chat when there is room, else over it, so opening it moves nothing.
import { createMemo, createRoot, createSignal, flush, For, Show, untrack } from "solid-js";
import { render } from "@solidjs/web";
import type { JSX } from "@solidjs/web";
import { byId, closest, watch } from "../../shared/dom";
import { shortDur, shortTitle } from "../../shared/format";
import { jumpToAsk, lastUserText } from "../chat";
import { isOpen, openSplit } from "../jobs";
import { all, itemEl, jobOf, ofLog, ovPending, put, s, v } from "../store";
import type { Job } from "../store";
import { input } from "./Composer";
import { cxClose, cxIsOpen } from "./Context";
import type { Ev } from "../events";
import { post } from "../host";
import { inTab, isDetails } from "../place";
import { escFor, showRight, sideSync } from "./Side";
import { askHosts, busyHosts, hasHosts, hostError, hostRows, Hosts } from "./Hosts";
import type { HostRow } from "./Hosts";
import { Icon } from "./OvParts";
import type { IconName } from "./OvParts";
import { sigil } from "./Sigil";
import { hidePop } from "./StepPop";
import { focusTab, Tabs } from "./Tabs";
import { freshChat } from "./Welcome";
import { closeUsage } from "./Usage";

/** What hangs under a row: the pull request it opened, else the branch it works on. */
interface Hang { ico: "pr" | "branch"; t: string; s: string; url: string }
export interface OvRow { key: string; k: string; ico: IconName; t: string; s: string; at: number; act: string; hang?: Hang; open?: () => void }
export type OvRows = Record<"now" | "queue" | "done", OvRow[]>;
/** What the chat's page tells Details. fresh: which new chat this is, 0 once it has a message (Welcome.tsx freshChat). */
export interface OvSent { rows: OvRows; fresh: number }
interface OvModel extends OvRows { waits: number; hosts: HostRow[]; hostError: string }
type SecId = "ovWork" | "ovQueue" | "ovDone";

const HOW: Record<string, string> = { done: "Done", stopped: "Stopped", failed: "Failed", unfinished: "Not finished" };
const HOW_ICO: Record<string, IconName> = { done: "done", stopped: "stop" };
const ovBtn = byId("ovBtn");

const [open, setOpen] = createSignal(false);
const [onHosts, setOnHosts] = createSignal(false);
const tab = (): "ov" | "hosts" => (onHosts() && hasHosts() ? "hosts" : "ov");
const [sent, setSent] = createSignal<OvRows>({ now: [], queue: [], done: [] });  // Details: the rows, from the chat's page
const [told, setTold] = createSignal(!isDetails);  // Details shows no empty page before it knows
const [sentFresh, setSentFresh] = createSignal(0);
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

/** The workers of the open chat. The panel also keeps those of chats that were open before. */
function chatJobs(): Job[] {
  const items = ofLog((log) => new Set(log.map((i) => i.id)));
  return s.jobs.filter((j) => isOpen(j) || items.has(j.home) || items.has(j.ask));
}
function hang(branch: string, files: number, pr: string): Hang | undefined {
  const n = /\/pull\/(\d+)/.exec(pr)?.[1];
  if (n) return { ico: "pr", t: "#" + n, s: "", url: pr };
  return branch ? { ico: "branch", t: "", s: branch + (files ? " · " + files + (files === 1 ? " file" : " files") : ""), url: "" } : undefined;
}
/** Work and what waits share one place: a worker that needs an answer keeps its row, which then leads to the card. */
function nowRows(jobs: Job[], hosts: HostRow[]): OvRow[] {
  const cards = ovPending();
  const rows = jobs.filter(isOpen).map((j): OvRow => {
    const at = cards.findIndex((c) => c.waits.job === j.title), card = at < 0 ? undefined : cards.splice(at, 1)[0];
    const steps = j.steps.length ? " · " + Math.min(j.done, j.steps.length) + "/" + j.steps.length : "", needs = !!card || j.status === "needs";
    return { key: "job:" + j.id, k: needs ? "wait" : "work", ico: needs ? "wait" : "work", t: j.title, s: card ? card.waits.kind + " · " + card.waits.title : (needs ? "Needs you" : j.now || "Starting") + steps,
      at: j.start, act: "job:" + j.id, hang: hang(j.branch, j.files.length, j.pr), open: () => { if (card) openCard(card.id); else openJob(j.id); } };
  });
  for (const { id, waits: w } of cards) rows.push({ key: "card:" + id, k: "wait", ico: "wait", t: w.title, s: w.kind, at: w.at, act: "card:" + id, open: () => openCard(id) });
  if (s.busy && !s.curJob) rows.push({ key: "reply", k: "work", ico: "work", t: shortTitle(lastUserText()) || "Reply", s: s.curAction || "Thinking", at: v.workStart, act: "" });
  for (const r of hosts.flatMap((h) => h.runs).filter((x) => x.kind === "job" || !s.busy)) rows.push({ key: "host:" + r.id, k: "work", ico: "work", t: r.what, s: "On " + r.host, at: 0, act: "host:" + r.id, open: () => ovOpen("hosts") });
  return rows;
}
function doneRows(jobs: Job[]): OvRow[] {
  const row = (key: string, how: string, title: string, steps: number, end: number, under: Hang | undefined, go: (() => void) | undefined) => ({ end, row: {
    key, k: how === "done" ? "done" : how === "stopped" ? "stop" : "fail", ico: HOW_ICO[how] ?? "fail", t: title,
    s: HOW[how] + (steps ? " · " + steps + (steps === 1 ? " step" : " steps") : ""), at: end, act: go ? key : "", hang: under, open: go } satisfies OvRow });
  const rows = jobs.filter((j) => HOW[j.status]).map((j) => row("job:" + j.id, j.status, j.title, j.tools, j.end, hang(j.branch, j.files.length, j.pr), () => openJob(j.id)));
  const asks = ofLog(() => new Map(all("user").map((u) => [u.mid, u.id])));
  for (const j of s.pastJobs) {
    if (!HOW[j.state] || jobs.some((x) => x.n === j.n)) continue;
    const ask = j.mid ? asks.get(j.mid) : 0;
    rows.push(row("past:" + j.n, j.state, j.title, 0, j.ended * 1000, hang(j.branch, 0, j.pr), ask ? () => { ovClose(); jumpToAsk(ask); } : undefined));
  }
  return rows.sort((a, b) => b.end - a.end).map((x) => x.row);
}
const waits = (now: OvRow[]): number => now.filter((r) => r.k === "wait").length;
function ovModel(): OvModel {
  const hosts = hostRows(), rows = isDetails ? sent() : ovRows(hosts);
  return { ...rows, waits: waits(rows.now), hosts, hostError: hostError() };
}
function ovRows(hosts: HostRow[] = hostRows()): OvRows {
  const jobs = chatJobs();
  const queue = s.queuedTasks.map((t): OvRow => ({ key: "queue:" + t.id, k: "queue", ico: "queue", t: t.text || "Image", s: t.mode === "steer" ? "Steers this run" : s.queuePaused ? "Paused" : "After this run", at: 0, act: "queue",
    open: () => { ovClose(); input.focus(); } }));
  return { now: nowRows(jobs, hosts), queue, done: doneRows(jobs) };
}
/** Details gets its rows from the chat's page; a click on one goes back there ("details_act"). */
export function onDetails(ev: Ev<"details">): void {
  const mine = (rows: OvRow[]) => rows.map((r): OvRow => ({ ...r, open: r.act ? () => post({ type: "details_act", key: r.key }) : undefined }));
  setSent({ now: mine(ev.rows.now), queue: mine(ev.rows.queue), done: mine(ev.rows.done) });
  setSentFresh(ev.fresh); setTold(true);
}
export function onDetailsAct(key: string): void { Object.values(ovRows()).flat().find((r) => r.key === key)?.open?.(); }

const HangLine = (p: { h: Hang }): JSX.Element => {
  const inner = () => <><Icon name={p.h.ico} w={1.4} /><span><Show when={p.h.t}><b>{p.h.t}</b></Show>{p.h.s}</span></>;
  return <Show when={p.h.url} fallback={<div class="ov-hang">{inner()}</div>}>
    <a class="ov-hang" href={p.h.url} aria-label={"Pull request " + p.h.t}>{inner()}</a></Show>;
};
/** A click on the link inside is VS Code's to open, and it only sees one that nobody stopped. */
const Row = (p: { row: OvRow }): JSX.Element =>
  <li class={["ov-row", "k-" + p.row.k, { inert: !p.row.act }]} tabindex={p.row.act ? 0 : undefined} data-act={p.row.act || undefined}
    onClick={(e) => { if (!closest(e, "a")) p.row.open?.(); }} onKeyDown={(e) => { if ((e.key === "Enter" || e.key === " ") && p.row.act && e.target === e.currentTarget) { e.preventDefault(); e.currentTarget.click(); } }}>
    <span class="ov-ico"><Icon name={p.row.ico} /></span>
    <span class="ov-txt"><div class="ov-t">{p.row.t}</div><Show when={p.row.s}><div class="ov-s">{p.row.s}</div></Show></span>
    <span class="ov-tm">{ovAgo(p.row.at)}</span>
    <Show when={p.row.hang}>{(h) => <HangLine h={h()} />}</Show>
  </li>;
const Rows = (p: { rows: OvRow[] }): JSX.Element =>
  <ul class="ov-rows"><For each={p.rows} keyed={(r) => r.key}>{(r) => <Row row={r()} />}</For></ul>;

const toggle = (id: SecId): void => { setShut((x) => (x.includes(id) ? x.filter((y) => y !== id) : [...x, id])); };
function List(p: { id: SecId; name: string; count?: number; rows: OvRow[]; more?: JSX.Element }): JSX.Element {
  const isShut = () => shut().includes(p.id);
  return <Show when={p.rows.length}><section class={["ov-sec", { shut: isShut() }]} id={p.id}>
    <button class="ov-sh" data-sec={p.id} aria-expanded={isShut() ? "false" : "true"} onClick={() => toggle(p.id)}>
      <span>{p.name}</span><span class="ov-n">{"· " + (p.count || p.rows.length)}</span><Icon name="more" w={2} /></button>
    <Rows rows={p.rows} />{p.more}
  </section></Show>;
}

// Finished work is as long as the room allows: the oldest rows wait under "Show more", so the page needs no scrolling.
const [showAll, setShowAll] = createSignal(false);
const [left, setLeft] = createSignal(0);
function fitDone(): void {
  const body = byId("ovBody"), rows = [...body.querySelectorAll<HTMLElement>("#ovDone .ov-row")];
  for (const r of rows) r.hidden = false;
  const end = body.getBoundingClientRect().top + body.clientHeight - body.scrollTop - PAD, last = rows.at(-1);
  let n = rows.length;
  if (last && !untrack(showAll) && last.getBoundingClientRect().bottom > end) n = rows.filter((r) => r.getBoundingClientRect().bottom + MORE_H <= end).length;
  rows.forEach((r, i) => { r.hidden = i >= n; });
  setLeft(rows.length - n);
}
const MORE_H = 26, PAD = 14;  // the button, and the page's room under its last line
function more(): void {
  const next = document.querySelector<HTMLElement>("#ovDone .ov-row[hidden][tabindex]") ?? document.querySelector<HTMLElement>("#ovDone .ov-sh");
  setShowAll(true); flush();
  next?.focus({ preventScroll: true });  // the button is gone
}
/** Another chat is open now. */
export function ovNewChat(): void { setShowAll(false); }
const More = (): JSX.Element =>
  <Show when={left() && !shut().includes("ovDone")}><button class="ov-more" onClick={more}>Show more <span>{"· " + left()}</span></button></Show>;

// Nothing to list: the logo and one line in the middle, as on the start screen beside it. It plays once per new chat.
const rest = sigil();
export const restPlaying = (): boolean => !!rest.name();
export const restPlays = rest.plays;
const isEmpty = (m: OvModel): boolean => !m.now.length && !m.queue.length && !m.done.length;
const Empty = (): JSX.Element => <div class="ov-empty"><span class="w-sigil-slot" onPointerEnter={() => rest.play(true)}>{rest.view()}</span><span>No worker yet</span></div>;

const Lists = (p: { m: OvModel }): JSX.Element => <>
  {/* At rest the worker's own status icon stands still where its spinner will be. */}
  <Show when={p.m.now.length} fallback={<div class="ov-sec ov-rest"><span class="ov-ico" role="img" aria-label="Nothing running" data-tip="Nothing running"><Icon name="idle" /></span></div>}>
    <List id="ovWork" name={p.m.waits ? "Waiting on you" : "Working"} count={p.m.waits} rows={p.m.now} /></Show>
  <List id="ovQueue" name="Queued" rows={p.m.queue} />
  <List id="ovDone" name="Done" rows={p.m.done} more={<More />} />
</>;
const Top = (p: { m: OvModel }): JSX.Element => <Show when={isEmpty(p.m)} fallback={<Lists m={p.m} />}><Show when={told()}><Empty /></Show></Show>;
const Page = (p: { m: OvModel }): JSX.Element =>
  <Show when={tab() === "hosts"} fallback={<Top m={p.m} />}><div id="ovHosts"><Hosts hosts={p.m.hosts} error={p.m.hostError} /></div></Show>;

export const ovIsOpen = (): boolean => document.body.classList.contains("ov-open");
/** One of the tabs is open: Overview, Context or Hosts. */
export const tabsOpen = (): boolean => (ovIsOpen() || cxIsOpen()) && !document.body.classList.contains("fv-open");
/** Everything the page and the badge show is state, so they follow a change by themselves; this draws what is still due. */
export function ovBadge(): void { flush(); }

export const badgeCount = (n: number): string => (n > 9 ? "9+" : n > 0 ? String(n) : "");  // status icon badges stay one glyph wide
export const waiting = (): number => isDetails ? waits(sent().now) : ovPending().length || s.jobs.filter((j) => j.status === "needs").length;  // a card and the job it stops are one wait
function ovTip(): string {
  const n = waiting(), on = busyHosts();
  if (n) return n + " waiting on you";
  return on.length ? "Running on " + (on.length === 1 ? on[0] : on.length + " hosts") : "Overview";
}
export function ovOpen(at: "ov" | "hosts" = "ov", focus = true): void {
  if (inTab) { post({ type: "details_show", tab: at }); return; }
  hidePop(); closeUsage(); cxClose();
  showRight("ov-open"); sideSync();  // before the state: a page that isn't shown yet can't play its logo
  setOnHosts(at === "hosts"); setShowAll(false); setOpen(true);
  put((x) => { x.now = Date.now(); });
  askHosts();
  if (focus) focusTab("overview");
}
export function ovClose(): void { document.body.classList.remove("ov-open"); sideSync(); setOpen(false); flush(); }
/** The Overview's button in the mode strip. */
export function ovPress(): void { if (tabsOpen()) { ovClose(); cxClose(); } else ovOpen(); }

export function mountOverview(): void {
  createRoot(() => {
    // While the page is closed it keeps what it last showed, so a ticking time costs nothing then.
    const model = createMemo((last?: OvModel) => (open() ? ovModel() : last));
    render(() => <Show when={model()}>{(m) => <Page m={m()} />}</Show>, byId("ovBody"));
    render(() => <Tabs on={tab()} />, byId("ovTabs"));
    watch(() => [model(), shut(), showAll(), tab()], fitDone);
    // A memo, since a watch runs again on every update, also when its value is the same.
    const shown = createMemo(() => { const m = model(); return open() && told() && tab() === "ov" && !!m && isEmpty(m) ? (isDetails ? sentFresh() : freshChat()) : 0; });
    watch(shown, (n) => { if (n) rest.play(false); });
  });
  flush();  // fitDone sets state, which Solid forbids inside the next view's own drawing
  new ResizeObserver(() => { if (ovIsOpen()) fitDone(); }).observe(byId("ovBody"));
  watch(waiting, (n) => { ovBtn.classList.toggle("needs", n > 0); byId("ovBtnN").textContent = badgeCount(n); });
  watch(() => !!s.curJob || busyHosts().length > 0, (on) => ovBtn.classList.toggle("running", on));
  watch(() => onHosts() && !hasHosts(), (gone) => {  // the last host went away: its tab too
    if (!gone) return;
    setOnHosts(false);
    queueMicrotask(() => { if (ovIsOpen() && document.activeElement === document.body) focusTab("overview"); });
  });
  watch(ovTip, (tip) => { ovBtn.dataset.tip = tip; });
  if (inTab) watch(() => JSON.stringify({ rows: ovRows(), fresh: freshChat() } satisfies OvSent), (text) => { const sent: OvSent = JSON.parse(text); post({ type: "details", ...sent }); });
  if (isDetails) { ovOpen("ov", false); return; }  // it has no chat to go back to
  ovBtn.onclick = (e) => { e.stopPropagation(); ovPress(); };
  ovBtn.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); ovPress(); } };
  byId("ovBack").onclick = () => { ovClose(); input.focus(); };
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && ovIsOpen() && escFor("overview", e)) { ovClose(); input.focus(); } });
}
