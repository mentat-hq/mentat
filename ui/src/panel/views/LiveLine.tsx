import { render } from "@solidjs/web";
import { Live } from "../../shared/chat";
import { firstLine, fmtElapsed } from "../../shared/format";
import { byId, lessMotion, watch } from "../../shared/dom";
import type { Progress } from "../events";
import { post } from "../host";
import { stepWaiting, workerView } from "../jobs";
import { pickQuote } from "../quotes";
import { add, all, curJob, drop, ovPending, put, s, v } from "../store";
import { stopRun } from "./Composer";
import { scroll } from "./Log";
import { steady } from "./StepPop";

// The live line: phase and detail from the agent's progress events, with the elapsed time, and the bar that says when
// a run looks stuck.

const PHASES: Record<string, string> = { reading: "Reading context", loading: "Loading model", thinking: "Thinking", writing: "Writing",
  drafting: "Drafting tool call", compacting: "Compacting" };
export const TOOL_LABELS: Record<string, string> = { run_command: "Running command", read_file: "Reading file", list_files: "Listing files", search: "Searching",
  write_file: "Writing file", append_file: "Appending to file", replace_in_file: "Editing file", ask_specialist: "Asking specialist" };

let lastProgress: Progress | null = null, lastProgressAt = 0;

const IDS = { box: "liveStatus", act: "liveAction", detail: "liveLabel", time: "liveTime" };
export const LiveLine = () => (
  <Live on={true} ids={IDS} act={s.live.action} detail={s.live.detail ? s.live.label : undefined} quote={s.live.label} time={s.live.time} play={s.live.play} />
);

// The model is not in memory yet: the logo turns into a </> that breathes softly, and once the model answers, a half turn
// brings the logo back (issue 679). With reduced motion </> stands still and fades into the logo. A load under LOAD_SHOWN
// shows nothing. Stop, an error or a question to the person go straight to the logo.
const LOAD_SHOWN = 500, READY = 650;  // ms; READY: the turn (0.6 s) has ended
let loading = false, play = "", playTimer = 0;
function setPlay(next: string): void {
  clearTimeout(playTimer);
  const icon = document.querySelector<SVGElement>("#liveStatus .work-icon");
  if (icon && next) {  // start from how the running animation looks right now
    const now = getComputedStyle(icon);
    icon.style.setProperty("--from-o", now.opacity);
    icon.style.setProperty("--from-t", now.transform);
  }
  play = next;
  put((x) => { x.live.play = next; });
}
/** A run starts or ends: a pending or half played </> goes with it. */
export function resetLoading(): void { loading = false; clearTimeout(playTimer); if (play) setPlay(""); }
function modelLoading(on: boolean, ready: boolean): void {
  if (on === loading) return;
  loading = on;
  if (on) {
    clearTimeout(playTimer);
    playTimer = window.setTimeout(() => setPlay(lessMotion() ? "still" : "code"), LOAD_SHOWN);
  } else if (ready && (play === "code" || play === "still")) {
    setPlay(play === "code" ? "turn" : "fade");
    lastTurn = Date.now();
    playTimer = window.setTimeout(() => setPlay(""), READY);
  } else setPlay("");
}

// While mentat works, the logo now and then trims to </> and turns back: on a new phase or tool, or after a long quiet
// stretch. One short play each time: an endless one would keep the page drawing, rests included, beside the model.
const FIRST_TURN = 3000, STEP_TURN = 8000, QUIET_TURN = 20000, WORK_TURN = 1450;  // ms; WORK_TURN: the play (1.4 s) has ended
let lastTurn = 0, lastAct = "";
function workTurn(act: string, rest: boolean): void {
  const now = Date.now(), changed = act !== lastAct;
  lastAct = act;
  if (rest) { if (play === "work") setPlay(""); return; }
  if (play || document.hidden || lessMotion()) return;
  if (lastTurn ? now - lastTurn < (changed ? STEP_TURN : QUIET_TURN) : now - v.runStart < FIRST_TURN) return;
  lastTurn = now;
  setPlay("work");
  playTimer = window.setTimeout(() => setPlay(""), WORK_TURN);
}

/** A run starts: the line begins with a quote. */
export function startLive(): void {
  v.runStart = v.lastEventAt = Date.now();
  lastProgress = null; lastProgressAt = 0;
  lastTurn = 0; lastAct = "";
  v.curPhase = ""; v.toolCmd = "";
  put((x) => { x.curAction = "Thinking"; x.live = { action: "Thinking", label: pickQuote(), detail: false, time: "", needs: false, play }; });
}
/** Puts the live area in the chat, or takes it out. */
export function putLive(on: boolean): void {
  for (const i of all("live")) drop(i.id);
  if (on) add({ k: "live" });
}
export function nextQuote(): void { put((x) => { x.live.label = pickQuote(); }); }

export function onProgress(ev: Progress): void {
  lastProgress = ev; lastProgressAt = Date.now();
  v.curPhase = ev.phase;
  if (ev.phase !== "drafting") v.toolCmd = "";
  renderLive();
}
export function waitingOnPerson(): void { v.curPhase = "person"; put((x) => { x.curAction = "Needs you"; }); stepWaiting(true); renderLive(); }
export function personAnswered(): void {
  if (v.curPhase !== "person") return;
  v.curPhase = "tool";
  put((x) => { x.curAction = TOOL_LABELS[v.toolName] || "Working"; });
  stepWaiting(false);
}
/** An open card keeps its job on "needs", also when a late progress event has moved the phase on. */
const needsPerson = () => v.curPhase === "person" || curJob()?.status === "needs";

/** A local model costs nothing per token, so no token counts here (issue 308): speed and GPU say whether it is moving. */
function detailFor(p: Progress): string {
  if (p.phase === "thinking" || p.phase === "writing") return Number(p.tok_s) > 0 ? p.tok_s + " tok/s" : "";
  if (p.phase === "drafting") return p.gpu != null ? "GPU " + p.gpu + "%" : "";
  return p.phase === "compacting" ? "summarizing the chat to free context" : "";
}
const STALE_STEP_MS = 180000;  // no new step for this long: the line says so, in place
function staleNote(): string {
  const j = curJob();
  if (!j || needsPerson()) return "";
  const quiet = Date.now() - Math.max(j.start, j.toolAt);
  return quiet >= STALE_STEP_MS ? "no new step for " + Math.floor(quiet / 60000) + "m" : "";
}
export function renderLive(): void {
  if (!s.busy) return;
  if (!all("live").length) { putLive(true); scroll(); }  // a restored chat replaced the log's content
  const needs = needsPerson(), job = curJob();
  let action = needs ? "Needs you" : s.curAction, label = s.live.label, detail = s.live.detail;
  const say = (t: string) => { label = t; detail = true; };
  if (s.stopping) { action = "Stopping"; say("cancelling the current step"); }
  // One steady line (issue 310): a model phase keeps its numbers until the phase changes, a tool shows what it runs.
  else if (lastProgress && v.curPhase !== "tool" && !needs) {
    // Streaming a reply to the person reads "Answering"; a worker streaming its own text is "Writing" (issue 305).
    action = lastProgress.phase === "writing" && !job ? "Answering" : PHASES[lastProgress.phase] || "Working";
    say(detailFor(lastProgress));
  } else {
    const what = v.curPhase === "tool" && !needs ? firstLine(v.toolCmd).replace(/^\w+\(|\)$/g, "").slice(0, 120) : "";
    if (what) say(what);
    else if (detail) { detail = false; label = pickQuote(); }
  }
  const stale = s.stopping ? "" : staleNote();
  if (stale) say([detail ? label : "", stale].filter(Boolean).join(" · "));
  workTurn(action, needs || s.stopping || v.curPhase === "loading");  // first: ending a turn clears the timer they share
  // "reading" after "loading" is a new request, not a model that is ready.
  modelLoading(v.curPhase === "loading" && !needs && !s.stopping, v.curPhase !== "reading" && !needs && !s.stopping);
  const time = fmtElapsed(Math.max(1, Math.round((Date.now() - (v.runStart || Date.now())) / 1000)));
  put((x) => { x.now = Date.now(); x.live = { action, label, detail, time, needs: needs && !x.stopping, play }; x.stall = whyStalled(); });
  if (s.pop) steady();
  // The worker view shows the same live line for its worker, so it never sits still between steps.
  if (s.splitJob) workerView.live(job?.id !== s.splitJob ? null
    : { act: action, detail: needs && !s.stopping ? ovPending().pop()?.waits.title ?? "" : label });
}

// ---- the stall watchdog ----
const STALL_GPU_S = 45, STALL_NOGPU_S = 150, NO_UPDATES_S = 25, STALL_TOOL_S = 300;
function whyStalled(): string {
  if (!s.busy || s.stopping) return "";
  const now = Date.now(), quiet = now - v.lastEventAt, sec = (ms: number) => fmtElapsed(Math.round(ms / 1000));
  const lost = "No updates from mentat for " + sec(quiet) + ". It may have lost its connection.";
  // The conductor watches the worker and retries or restarts it by itself; only a silent backend is ours to report.
  if (s.hasOrchestrator) return quiet > 90000 ? lost : "";
  if (v.curPhase === "tool") {
    return quiet > STALL_TOOL_S * 1000 ? "Tool has produced no updates for " + sec(quiet) + ". It may be hung." : "";
  }
  if (v.curPhase === "person") return "";
  if (quiet > 60000) return lost;
  const p = lastProgress;
  if (!v.curPhase || !p) return "";
  const age = now - lastProgressAt, silent = p.silent + age / 1000;
  if (age > NO_UPDATES_S * 1000) return "No updates from mentat for " + sec(age) + ".";
  if (p.gpu != null) return p.gpu < 10 && silent >= STALL_GPU_S ? "No output for " + fmtElapsed(Math.round(silent)) + " and the GPU is idle. The model may be stuck." : "";
  return silent >= STALL_NOGPU_S ? "No output for " + fmtElapsed(Math.round(silent)) + ". It may be drafting a big tool call, or stuck." : "";
}

export function mountLiveLine(): void {
  watch(() => s.stall, (why) => { if (why) byId("stallText").textContent = why; });
  watch(() => !!s.stall, (on) => byId("stallBar").classList.toggle("on", on));
  byId("stallRetry").onclick = () => { post({ type: "retry" }); lastProgressAt = Date.now(); put((x) => { x.stall = ""; }); };
  byId("stallStop").onclick = () => stopRun();
  // The one clock: every ticking time in the panel is drawn from s.now.
  setInterval(() => { if (s.busy) renderLive(); else if (!document.hidden) put((x) => { x.now = Date.now(); }); }, 1000);
}
