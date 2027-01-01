import { render } from "@solidjs/web";
import { For, Show } from "solid-js";
import { LineIcon, UP } from "../../shared/chat/icons";
import { byId, watch } from "../../shared/dom";
import { addUserMsg, newMid } from "../chat";
import { post } from "../host";
import { ensureWork, resetAssistant, setBusy } from "../run";
import type { Queued } from "../store";
import { put, s } from "../store";
import { input, isWafer, setInput, type CardFor } from "./Composer";
import { chat } from "./Log";
import { sentByHand } from "../fresh";

// The messages typed while mentat works. "Steer" items go to the model at its next step (after the current tool or
// reply); "After" items wait until the run ends. Stop pauses the queue instead of clearing it.

const change = (id: number, to: Partial<Queued>) => put((x) => { for (const t of x.queuedTasks) if (t.id === id) Object.assign(t, to); });
export function postSteer(id: number, re?: CardFor): void {
  const t = s.queuedTasks.find((x) => x.id === id);
  if (!t) return;
  change(id, { sent: true });
  post({ type: "steer", id, text: t.text, images: t.images, ...(re === undefined ? {} : { re }) });
}
export function unsteer(id: number): void {
  if (!s.queuedTasks.find((x) => x.id === id)?.sent) return;
  change(id, { sent: false });
  post({ type: "unsteer", id });
}
function takeOut(id: number): void {
  unsteer(id);
  put((x) => { x.queuedTasks = x.queuedTasks.filter((t) => t.id !== id); });
  queueChanged();
}
/** byHand: the person clicked, else it goes out by itself when a run ends. */
export function sendNextQueued(byHand = false): void {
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
  post({ type: "task", text, images, mid, queued: !byHand });
}
/** An empty queue is never paused. */
export function queueChanged(): void { if (!s.queuedTasks.length && s.queuePaused) put((x) => { x.queuePaused = false; }); }

function flip(t: Queued): void {
  const { id } = t, after = t.mode === "steer";
  if (!after && isWafer(t.text, t.images)) return;
  if (after) unsteer(id);
  change(id, { mode: after ? "after" : "steer" });
  if (!after && s.busy && !s.queuePaused) postSteer(id);
}
function edit(t: Queued): void {
  const text = t.text, images = [...t.images];
  takeOut(t.id);
  put((x) => { x.pendingImages.push(...images); });
  setInput(text);
  input.focus();
}

const EditIcon = () => <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M10.5 2.5l3 3L6 13H3v-3z" /></svg>;
export const RemoveIcon = () => <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8" /></svg>;
const ClockIcon = () => <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><circle cx="8" cy="8" r="6" /><path d="M8 5v3l2 1.5" /></svg>;

const Head = () => {
  const n = () => s.queuedTasks.length;
  return <div class="queue-head"><ClockIcon /><span>{s.queuePaused ? "Paused · " + n() + " queued" : n() === 1 ? "Queued" : n() + " queued"}</span>
    <Show when={s.queuePaused && !s.busy}>
      <span class="q-spacer" />
      <button class="q-ctl" data-tip="Send next" aria-label="Send next" onClick={() => { sentByHand(); sendNextQueued(true); }}><LineIcon d={UP} w={1.4} /></button>
      <button class="q-ctl" data-tip="Resume" aria-label="Resume" onClick={() => { put((x) => { x.queuePaused = false; }); sentByHand(); sendNextQueued(true); }}><LineIcon d="M5.2 3.4v9.2L12.6 8z" w={1.4} /></button>
    </Show>
  </div>;
};
const Row = (p: { t: Queued }) => <div class="queue-item">
  <button class={["q-mode", { steer: p.t.mode === "steer" }]} data-tip={p.t.mode === "steer" ? "Steers now; click to send after" : "Sends after; click to steer now"}
    onClick={() => flip(p.t)}>{p.t.mode === "steer" ? "Steer" : "After"}</button>
  <div class="q-text" data-tip={p.t.text}>{p.t.text || "Image"}</div>
  <Show when={p.t.images.length}><span class="q-img">{p.t.images.length === 1 ? "+1 image" : "+" + p.t.images.length + " images"}</span></Show>
  <span class="q-acts">
    <button data-tip="Edit in the input" aria-label="Edit in the input" onClick={() => edit(p.t)}><EditIcon /></button>
    <button data-tip="Remove from queue" aria-label="Remove from queue" onClick={() => takeOut(p.t.id)}><RemoveIcon /></button>
  </span>
</div>;

export function mountQueueBar(): void {
  const bar = byId("queueBar");
  render(() => <Show when={s.queuedTasks.length}><Head /><For each={s.queuedTasks} keyed={(t) => t.id}>{(t) => <Row t={t()} />}</For></Show>, bar);
  // The extension keeps the queue for a panel that opens later. Nothing at first: this one may be that panel.
  let told = false;
  watch(() => ({ items: s.queuedTasks.map((t) => ({ ...t, images: [...t.images] })), paused: s.queuePaused }), (q) => {
    if (told || q.items.length) post({ type: "queue", ...q });
    told = q.items.length > 0;
  });
  watch(() => s.queuedTasks.length > 0, (on) => { bar.classList.toggle("has", on); });
  watch(() => s.queuePaused && s.queuedTasks.length > 0, (on) => { bar.classList.toggle("paused", on); });
}
