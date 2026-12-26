import { inTab } from "./place";
import { mountWorker } from "../worker";
import type { JobEvent } from "./events";
import { firstLine, shortTitle } from "../shared/format";
import { ensureReply, lastUserText } from "./chat";
import { post } from "./host";
import { ensureWork } from "./run";
import type { Job, JobStatus } from "./store";
import { all, curJob, itemEl, jobEvents, jobOf, ovPending, put, putItem, putJob, s, v } from "./store";
import { input } from "./views/Composer";
import { cxClose } from "./views/Context";
import { showRight, sideSync } from "./views/Side";
import { renderLive } from "./views/LiveLine";
import { chat, scroll } from "./views/Log";
import { ovClose, ovOpen } from "./views/Overview";
import { hidePop } from "./views/StepPop";
import { updatePlanBtn } from "./views/ModeStrip";

// Worker jobs (Dec 17, "worker chips"): the chat shows the conductor's one-line ack, then ONE fixed-height line per
// job. Nothing in the chat grows or moves while the worker runs. The full transcript opens beside the chat, where the
// person can also reply to the worker.

const AUTO_STEPS = ["Look at the code", "Make the changes", "Run checks", "Report back"];
// A question about the code (summarize, explain, review...) never edits, so the four phases above sat at 0/4 for the
// whole run. It gets its own three steps; if its worker starts editing after all, it switches to the four.
const READ_STEPS = ["Find the relevant files", "Read the files", "Write the answer"];
const READ_ASK = /^\s*(?:\/explain\b|summari[sz]e|explain|describe|what\b|what's|why\b|how (?:does|do|is|are|can|would)|where\b|which\b|who\b|list\b|show me|tell me|give me an? (?:overview|summary)|walk me through|review|find\b|look at|check (?:what|how|whether|if)|is there|are there|does\b|do we|can you (?:explain|summari[sz]e|tell|describe|find|show))/i;
const CHANGE_WORDS = /\b(?:fix|add|change|edit|write|create|implement|refactor|rename|remove|delete|update|make|bump|install|commit|push|merge|apply|replace|move|convert|generate|set up|run)\b/i;
function readOnlyAsk(text: string): boolean {
  if (s.curMode === "ask") return true;
  const t = firstLine(text);
  return READ_ASK.test(t) && !CHANGE_WORDS.test(t.replace(/^\s*\S+/, ""));
}

export interface Step { text: string; state: "done" | "cur" | "stopped" | "todo" | "skip" }
export const isOpen = (j: Job) => j.status === "working" || j.status === "needs";

/** Steps for the checklist: the worker's own (checklist tool), else an accepted plan, else fixed phases ticked off
 *  from what the worker actually did. */
export function jobSteps(job: Job): Step[] {
  const fin = !isOpen(job), f = job.flags;
  if (job.steps.length) return job.steps.map((text, i) => ({ text,
    state: i < job.done || job.status === "done" ? "done" : i === job.done ? (fin ? "stopped" : "cur") : "todo" }));
  if (job.kind === "read" && !f.edit) {
    // Find (start) -> Read (first file read) -> Write the answer (the worker writes its reply after using tools).
    const cur = [true, f.read, f.report].lastIndexOf(true);
    return READ_STEPS.map((text, i) => ({ text,
      state: i < cur || job.status === "done" ? "done" : i === cur ? (fin ? "stopped" : "cur") : "todo" }));
  }
  // "Report back" is reached when the worker writes its answer after using tools. A command run before any edit is
  // still looking, and an edit after a check is making changes again (issue 529).
  const cur = [true, f.edit, f.checking, fin || f.report].lastIndexOf(true);
  return AUTO_STEPS.map((text, i) => {
    const did = i === 0 || (i === 1 && f.edit) || (i === 2 && f.check);
    if (fin) return { text, state: i === 3 ? (job.status === "done" ? "done" : "stopped") : did ? "done" : "skip" };
    return { text, state: i < cur ? (did ? "done" : "todo") : i === cur ? "cur" : "todo" };
  });
}
/** The step mentat is on, in place of the ack it started with. It changes only with the step; the line under it says what
 *  happens inside the step. Until the first tool it is the ack, and at the end it says how it went. Text between two tools
 *  doesn't change it: a long remark would flip it to the report and back. */
export function stepLine(j: Job, ack: string): string {
  if (!isOpen(j)) return ENDED[j.status] ?? ack;
  const phases = j.kind === "read" && !j.flags.edit ? READ_STEPS : AUTO_STEPS;
  if (j.steps.length) return j.steps[j.done] ?? phases.at(-1) ?? ack;
  if (!j.tools && s.jobs.find((x) => x.home === j.home)?.id === j.id) return ack;  // a second worker starts at its first step
  return phases[phases === READ_STEPS ? (j.flags.read ? 1 : 0) : j.flags.checking ? 2 : j.flags.edit ? 1 : 0] ?? ack;
}
const ENDED: Partial<Record<JobStatus, string>> = { done: "Done.", stopped: "Stopped.", failed: "Failed.", unfinished: "Not finished." };
export const stepsDone = (steps: Step[]) => steps.filter((x) => x.state === "done" || x.state === "skip").length;

/** What the transcript's header needs: a plain copy, so the worker view can keep it. */
export function jobMeta(job: Job) {
  return { id: job.id, title: job.title, status: job.status, steps: jobSteps(job), auto: !job.steps.length,
    start: job.start, end: job.end, now: job.now, model: job.model, ctx: job.ctx ? { used: job.ctx.used, total: job.ctx.total } : null };
}

let jobSeq = 0;
export function startJob(title: string, ack: string, n = 0, now = Date.now()): void {
  if (s.curJob) { const id = s.curJob; finishJob(id, "done"); jobEvent(id, { type: "end", how: "Done" }); }
  ensureWork();
  const home = ensureReply(), id = ++jobSeq, ask = all("user").pop();
  putItem(home, "reply", (i) => { if (ack) i.ack = ack; i.chips = true; });
  jobEvents.set(id, []);
  const kind = readOnlyAsk(lastUserText()) ? "read" : "change";
  // While it runs its line stands last in the chat (live); finishJob puts it back under its ack (home).
  put((x) => {
    x.now = now;
    x.jobs.push({ id, n, title, status: "working", kind, model: x.hasOrchestrator ? "" : x.modelName, now: "", ask: ask?.id ?? 0, askMid: ask?.mid ?? "",
      home, live: true, steps: [], done: 0, flags: { edit: false, check: false, checking: false, read: false, report: false },
      start: now, end: 0, waited: 0, stepAt: now, stepTools: 0, tools: 0, toolAt: 0, ctx: null, acts: null, branch: "", base: "", cps: [], files: [], old: false, pr: "" });
    x.curJob = id;
  });
  if (v.pendingThink) { jobEvent(id, { type: "think", text: v.pendingThink }); v.pendingThink = ""; }
  scroll();
}
export function ensureJob(): number {
  if (s.curJob) return s.curJob;
  startJob(shortTitle(lastUserText()), "");
  // Single-agent mode: narration streamed before the first tool belongs to the worker's transcript.
  if (v.curRaw.trim()) {
    jobEvent(s.curJob, { type: "say", text: v.curRaw });
    v.curRaw = ""; v.curShown = 0;
    putItem(v.curReply, "reply", (i) => { i.body = ""; i.fresh = undefined; });  // its text left the chat, so its "New" line goes too
  }
  return s.curJob;
}
export function setJobStatus(id: number, status: JobStatus): void {
  if (!id || jobOf(id)?.status === status) return;
  put((x) => { x.now = Date.now(); for (const j of x.jobs) if (j.id === id) j.status = status; });
  jobChanged(id);
}
export function finishJob(id: number, status: JobStatus): void {
  if (!id) return;
  putJob(id, (j) => { j.end = j.end || Date.now(); j.now = ""; j.live = false; });
  setJobStatus(id, status);
  if (s.curJob === id) put((x) => { x.curJob = 0; });
}

const STEP_VERB: Record<string, string> = { run_command: "Run", read_file: "Read", list_files: "List", search: "Search", outline: "Outline",
  write_file: "Write", append_file: "Append", replace_in_file: "Edit", replace_lines: "Edit", ask_specialist: "Ask",
  submit_plan: "Plan", remote_read: "Read", remote_write: "Write", remote_exec: "Run" };
const EDITS = /^(write_file|append_file|replace_in_file|replace_lines)$/;
const MAX_JOB_EVENTS = 4000;

function apply(j: Job, ev: JobEvent, at: number): void {
  if (ev.type === "tool_start") {
    const n = ev.name || "";
    if (EDITS.test(n) || n === "remote_write") { j.flags.edit = true; j.flags.checking = false; }
    if (/^(run_command|remote_exec)$/.test(n)) { j.flags.check = true; j.flags.checking = j.flags.edit; }
    if (/^(read_file|remote_read|outline)$/.test(n)) j.flags.read = true;
    if (n !== "checklist") {
      j.now = (STEP_VERB[n] || n.replace(/_/g, " ")) + " " + firstLine(ev.detail).slice(0, 60);
      j.tools++; j.stepTools++; j.flags.report = false; j.toolAt = at;
    }
  } else if (ev.type === "tool_end") {
    const file = ev.status === "ok" && EDITS.test(ev.name || "") ? firstLine(jobEvents.get(j.id)?.findLast((e) => e.type === "tool_start")?.detail) : "";
    if (file && !j.files.includes(file)) j.files.push(file);
  } else if (ev.type === "say") {
    if (j.tools && ev.text.trim() && !j.flags.report) { j.flags.report = true; j.now = "Writing the report"; }
  } else if (ev.type === "checklist" || ev.type === "plan") {
    if (ev.steps?.length) j.steps = ev.steps.map(String).slice(0, 12);
    const done = Math.max(0, Number(ev.done) || 0);
    if (done !== j.done) { j.stepAt = at; j.stepTools = 0; }  // a new step: its own call count and time (issue 300)
    j.done = done;
  } else if (ev.type === "run_start") {
    if (ev.model) j.model = ev.model;
  } else if (ev.type === "worktree") {
    if (ev.branch) j.branch = ev.branch;  // none: the worktree is used again, and shows with this worker's first checkpoint
    j.base ||= ev.base || "";  // a restarted worker's request still began where its first one did
  } else if (ev.type === "checkpoint") {
    j.cps.push({ sha: ev.sha || "", label: ev.label || "", n: Number(ev.n) || j.cps.length + 1 });
    if (ev.branch) j.branch = ev.branch;
  }
}
/** Every worker event is kept on its job and forwarded while its transcript is open. */
export function jobEvent(id: number, event: JobEvent): void {
  const job = jobOf(id), events = jobEvents.get(id);
  if (!job || !events) return;
  const at = event.at ?? Date.now(), ev = { ...event, at };  // the transcript shows real step durations, also when replayed
  events.push(ev);
  if (events.length > MAX_JOB_EVENTS) events.splice(0, events.length - MAX_JOB_EVENTS);
  put((x) => { x.now = Date.now(); const j = x.jobs.find((y) => y.id === id); if (j) apply(j, ev, at); });
  if (s.splitJob === id) workerView.event(id, jobMeta(job), ev);
  if (s.editorJob === id) post({ type: "worker_event", job: id, meta: jobMeta(job), ev });
}
export function jobChanged(id: number): void {
  const job = jobOf(id);
  if (!job) return;
  if (s.splitJob === id) workerView.event(id, jobMeta(job), null);
  if (s.editorJob === id) post({ type: "worker_event", job: id, meta: jobMeta(job), ev: null });
}
/** The open card holds the job on "needs". */
export function stepWaiting(on: boolean): void {
  const j = curJob();
  if (j && on && j.status === "working") setJobStatus(j.id, "needs");
  else if (j && !on && j.status === "needs") setJobStatus(j.id, "working");
}

// The worker's transcript opens inside this view (#workerView): over the chat with a back button when the view is
// narrow, as a second column beside the chat when it is 600px or wider (panel.css). "Open in editor" in its header
// still offers an editor tab. Mounted in a child: .wk (worker.css, display:flex) on #workerView itself overrode its
// display:none, so the empty transcript covered the chat on every load.
export const workerViewEl = document.getElementById("workerView") ?? document.body;
export const workerView = mountWorker(workerViewEl.appendChild(document.createElement("div")), {
  post: (m) => post(m.type === "worker_reply" ? { type: "worker_steer", job: m.job, text: m.text } : m),
  onBack: () => closeSplit(),
  onNeeds: () => {  // its question waits in the chat: go to that card
    const card = itemEl.get(ovPending().pop()?.id ?? 0);
    if (!card) return;
    if (window.innerWidth < 600) { v.ovFrom = false; closeSplit(); }
    chat.unpin();
    card.scrollIntoView({ block: "center" });
    card.querySelector<HTMLElement>(".card-actions button, .card-actions input")?.focus({ preventScroll: true });
  },
  onPopOut: (id) => { if (jobOf(id)) { closeSplit(); popOut(id); } },
});
function popOut(id: number): void {
  const j = jobOf(id);
  if (!j) return;
  put((x) => { x.editorJob = id; });
  post({ type: "open_worker", job: { meta: jobMeta(j), events: jobEvents.get(id) } });
}
export function openSplit(id: number): void {
  const job = jobOf(id);
  if (!job) return;
  hidePop();
  if (inTab) { popOut(id); return; }  // beside the chat, in the editor: the chat keeps its size
  ovClose(); cxClose();
  v.ovFrom = false;
  showRight("wv-open");  // shown first: a hidden list of steps can't scroll to the current one
  put((x) => { x.splitJob = id; });
  sideSync();
  workerView.load({ meta: jobMeta(job), events: jobEvents.get(id) ?? [] });
  workerView.play(s.live.play);
  updatePlanBtn();
  requestAnimationFrame(() => { workerView.sync(); chat.sync(); });
  renderLive();
}
/** auto: mentat closed it, so the keyboard stays where the person has it, unless that was in the closed view. */
export function closeSplit(auto = false): void {
  const refocus = !auto || workerViewEl.contains(document.activeElement);
  const back = v.ovFrom && !auto;
  v.ovFrom = false;
  document.body.classList.remove("wv-open");  // Back always returns to the chat, even with no worker open
  put((x) => { x.splitJob = 0; });
  sideSync();
  if (back) ovOpen();
  else if (refocus) input.focus();
}
/** A worker that finished well closes its view: the report is in the chat. It stays while the person is reading,
 *  selecting or typing in it. One that failed, stopped or did not finish stays too. */
export function closeDone(id: number): void {
  if (id && s.splitJob === id && jobOf(id)?.status === "done" && !workerView.reading()) closeSplit(true);
}
