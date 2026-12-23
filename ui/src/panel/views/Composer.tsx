import { byId, watch } from "../../shared/dom";
import { post } from "../host";
import { submitTask } from "../run";
import { put, s } from "../store";
import { postSteer, unsteer } from "./QueueBar";
import { renderLive } from "./LiveLine";

// STUB, lane B: the input, send and stop, recall, the quote above the input, slash commands.
export const input = byId("input", HTMLTextAreaElement);
const sendBtn = byId("sendBtn"), stopBtn = byId("stopBtn");
let qSeq = 0;

export function fitInput(): void {}
export function syncSendState(): void { sendBtn.classList.toggle("ready", input.value.trim().length > 0 || s.pendingImages.length > 0); fitInput(); }
export function syncHint(): void {}
/** Puts text in the input: "add" on a new line after what is there. */
export function setInput(text: string, add = false): void {
  input.value = (add && input.value ? input.value + "\n" : "") + text;
  syncSendState();
}

export function remember(_text: string): void {}
export function forgetPrompts(): void {}
/** A recalled prompt gives way to the draft it replaced. */
export function restoreDraft(): void {}
export function setReplyQuote(text: string): void { put((x) => { x.quote = text; }); }

/** ctx: context the host adds ("file", "problems"). expanded: the text stands for a slash command already remembered. */
export function sendTask(ctx = "", _expanded = false): void {
  const text = input.value.trim(), imgs = [...s.pendingImages];
  if (!text && !imgs.length) return;
  put((x) => { x.pendingImages = []; });
  input.value = "";
  syncSendState();
  if (s.busy && !s.hasOrchestrator) {
    const id = ++qSeq;
    put((x) => { x.queuedTasks.push({ id, text, images: imgs, mode: "steer", sent: false }); });
    if (!s.stopping) postSteer(id);
    return;
  }
  submitTask(text, imgs, ctx);
}
export function stopRun(): void {
  if (!s.busy) return;
  // Take steer messages back first so the agent doesn't run them after the stop; they stay queued, paused.
  for (const t of s.queuedTasks) unsteer(t.id);
  put((x) => { x.stopping = true; x.queuePaused = x.queuedTasks.length > 0; });
  renderLive();
  post({ type: "stop" });
}
export function mountComposer(): void {
  watch(() => s.busy, (on) => { sendBtn.style.display = on ? "none" : "inline-flex"; stopBtn.style.display = on ? "inline-flex" : "none"; });
  sendBtn.onclick = () => sendTask();
  stopBtn.onclick = () => stopRun();
  input.addEventListener("input", syncSendState);
  input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendTask(); } });
}
