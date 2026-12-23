import { addUserMsg, newMid } from "../chat";
import { post } from "../host";
import { ensureWork, resetAssistant, setBusy } from "../run";
import { put, s } from "../store";
import { chat } from "./Log";

// STUB, lane B: the bar. "Steer" items go to the model at its next step (after the current tool or reply); "After"
// items wait until the run ends. Stop pauses the queue instead of clearing it.
const mark = (id: number, sent: boolean) => put((x) => { for (const t of x.queuedTasks) if (t.id === id) t.sent = sent; });
export function postSteer(id: number): void {
  const t = s.queuedTasks.find((x) => x.id === id);
  if (!t) return;
  mark(id, true);
  post({ type: "steer", id, text: t.text, images: [...t.images] });
}
export function unsteer(id: number): void {
  if (!s.queuedTasks.find((x) => x.id === id)?.sent) return;
  mark(id, false);
  post({ type: "unsteer", id });
}
export function sendNextQueued(): void {
  const next = s.queuedTasks[0];
  if (!next) return;
  const text = next.text, images = [...next.images], mid = newMid();
  put((x) => { x.queuedTasks.shift(); });
  queueChanged();
  resetAssistant();
  chat.auto = true;
  addUserMsg(text, images, mid);
  setBusy(true);
  ensureWork();
  post({ type: "task", text, images, mid });
}
/** An empty queue is never paused. */
export function queueChanged(): void { if (!s.queuedTasks.length && s.queuePaused) put((x) => { x.queuePaused = false; }); }
export function mountQueueBar(): void {}
