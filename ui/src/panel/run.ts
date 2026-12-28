import { addUserMsg, clearLog, ensureReply, newMid } from "./chat";
import { post } from "./host";
import { closeSplit, finishJob } from "./jobs";
import { put, putItem, s, v } from "./store";
import { forgetPrompts, restoreDraft, setReplyQuote, type CardFor } from "./views/Composer";
import { listChats, turnChats } from "./views/Side";
import { nextQuote, putLive, resetLoading, startLive } from "./views/LiveLine";
import { chat, scroll } from "./views/Log";
import { hidePop } from "./views/StepPop";
import { setRing } from "./views/Usage";
import { leaveWelcome, showWelcome } from "./views/Welcome";
import { focusFirst, offerFirst, setFirst } from "./first";
import { newLine } from "./fresh";

// One run, from the message that starts it to its end.

const { renderMarkdown } = window.mentatMd;

export function setBusy(on: boolean): void {
  document.body.classList.toggle("busy", on);
  if (s.busy !== on) setTimeout(() => turnChats(on), 0);
  resetLoading();
  if (on) startLive();
  else { v.runStart = v.runAsk = 0; finishWork(); }
  put((x) => {
    x.busy = on;
    if (on) return;
    x.stopping = false; x.stall = "";
    for (const j of x.jobs) if (j.live) { j.live = false; j.home = 0; }  // a finished job took its line home
  });
  putLive(on);
  if (on) scroll();
}

let workTimer = 0;
export function ensureWork(): void {
  ensureReply();
  if (v.workStart) return;
  v.workStart = Date.now();
  clearInterval(workTimer);
  workTimer = window.setInterval(() => {
    const sec = Math.max(1, Math.round((Date.now() - v.workStart) / 1000));
    if (s.busy && sec % 6 === 0 && !s.live.detail) nextQuote();
  }, 1000);
}
export function finishWork(): void { clearInterval(workTimer); workTimer = 0; }
export function resetAssistant(): void {
  finishWork();
  v.curReply = 0; v.curRaw = ""; v.curShown = 0; v.workStart = 0;
}

/** The reply streams in whole blocks: only text up to the last blank line outside a code fence is shown, already
 *  rendered as markdown, so nothing appears raw and then jumps when it turns into markdown. */
export function renderStable(): void {
  let cut = -1, pos = 0, fence = false;
  for (const ln of v.curRaw.split("\n").slice(0, -1)) {  // the last line is still being written: empty so far, it is no blank line
    if (/^\s*```/.test(ln)) fence = !fence;
    else if (!fence && !ln.trim() && pos > 0) cut = pos;
    pos += ln.length + 1;
  }
  const stable = cut > 0 ? v.curRaw.slice(0, cut).trim() : "";
  if (v.curShown === stable.length) return;
  const fresh = firstText();
  v.curShown = stable.length;
  putItem(v.curReply, "reply", (i) => { i.fresh ??= fresh; i.body = stable ? renderMarkdown(stable, false) : ""; });
  scroll();
}
/** A reply whose start they saw gets no "New" line. */
const firstText = () => (v.curShown ? undefined : newLine());
/** The streamed reply as it stands becomes the whole reply, with its bar. */
export function settleReply(html: string, raw: string): void {
  const fresh = html ? firstText() : undefined;
  putItem(v.curReply, "reply", (i) => { i.fresh ??= fresh; i.body = html; i.raw = raw.trim(); i.settled = true; i.at = Date.now(); });
}
/** A run that ends early keeps what it said. */
export function keepSaid(): void {
  const out = v.curRaw.trim();
  if (v.curReply && out) settleReply(renderMarkdown(out, false), out);
}

export function submitTask(text: string, imgs: string[], ctx: string, re?: CardFor): void {
  setFirst("");  // used up
  const mid = newMid(), more = s.busy && s.hasOrchestrator;  // the conductor takes a message at any time
  if (!more) resetAssistant();
  chat.auto = true;
  if (!more) leaveWelcome();
  addUserMsg(text, imgs, mid);
  if (!more) { setBusy(true); ensureWork(); }
  post({ type: "task", text, images: imgs, ...(ctx ? { ctx } : {}), ...(re === undefined ? {} : { re }), mid });
}

/** fresh: the panel empties the chat itself, before the agent's own "cleared" comes back. Until then a run that was
 *  still going winds down, and on.ts leaves out what it says. */
export function emptyChat(fresh: boolean): void {
  if (fresh) v.clearsDrawn++;
  restoreDraft();  // no prompt of the chat being left stays
  forgetPrompts();
  window.mentatMd.setFiles([]);
  put((x) => { x.ctxEstimate = 0; });
  setRing(0, false);
  finishJob(s.curJob, "stopped");
  setReplyQuote("");
  resetAssistant();
  setBusy(false);
  hidePop();
  closeSplit(true);  // the worker belongs to the chat being left; its line opens it again there
  put((x) => {
    x.chatNow = null;
    x.pastJobs = [];
    x.queuePaused = x.queuedTasks.length > 0;  // as after Stop: the old run's "cancelled" is left out
  });
  clearLog();
  offerFirst();
  showWelcome(fresh);
  if (fresh) focusFirst();
  listChats();
}
