import { Show } from "solid-js";
import type { JSX } from "@solidjs/web";

type IconProps = { d: string; w: number };
/** The cog for Settings: eight teeth and the hole. */
export const PROMPT = "M3 4.5 6.5 8 3 11.5M8.5 11.5H13";  // the terminal
export const COG = "M6.8 3.4L7 1.8L9 1.8L9.2 3.4L10.4 4L11.7 2.9L13.1 4.3L12 5.6L12.6 6.8L14.2 7L14.2 9L12.6 9.2L12 10.4L13.1 11.7L11.7 13.1L10.4 12L9.2 12.6L9 14.2L7 14.2L6.8 12.6L5.6 12L4.3 13.1L2.9 11.7L4 10.4L3.4 9.2L1.8 9L1.8 7L3.4 6.8L4 5.6L2.9 4.3L4.3 2.9L5.6 4zM10 8a2 2 0 1 1-4 0 2 2 0 0 1 4 0z";
/** A folded group: three dots say that more is in it. An open one shows nothing in their place. */
export const MORE = "M4 8h.01M8 8h.01M12 8h.01";
/** An arrow takes you somewhere. Its head is curved and thin, never a chevron. */
export const DOWN = "M8 3v9.6M4.7 9.2c1.7.7 2.8 1.8 3.3 3.4.5-1.6 1.6-2.7 3.3-3.4";
export const RIGHT = "M3.4 8h9.2M9.2 4.7c.7 1.7 1.8 2.8 3.4 3.3-1.6.5-2.7 1.6-3.4 3.3";
export const UP = "M8 12.6V3M4.7 6.4c1.7-.7 2.8-1.8 3.3-3.4.5 1.6 1.6 2.7 3.3 3.4";
/** The Enter key as it is drawn on a keyboard: on key signs, and on every button that Enter presses to send. */
export const ENTER = "M12.6 4v2.6a2 2 0 0 1-2 2H4M6.4 6C5.8 7.4 5 8.2 3.6 8.6 5 9 5.8 9.8 6.4 11.2";
export const LEFT = "M12.6 8H3.4M6.8 4.7C6.1 6.4 5 7.5 3.4 8c1.6.5 2.7 1.6 3.4 3.3";
/** Taken back, and brought again: the same arrow, turned. */
export const UNDO = "M6.6 3C5.9 4.7 4.8 5.8 3.2 6.3c1.6.5 2.7 1.6 3.4 3.3M3.4 6.3h5.4a3.5 3.5 0 0 1 0 7H6";
export const REDO = "M9.4 3c.7 1.7 1.8 2.8 3.4 3.3-1.6.5-2.7 1.6-3.4 3.3M12.6 6.3H7.2a3.5 3.5 0 0 0 0 7H10";
/** A starter without an icon of its own. */
export const BURST = "M8 2v3M8 11v3M2 8h3M11 8h3M4 4l2 2M10 10l2 2M12 4l-2 2M6 10l-2 2";
/** Hands-off, picked by the person. The mode switch has the same one (panel.html). */
export const ROCKET = ["M13.6 2.4c-4.2 0-6.8 2.1-8.2 5.4l2.8 2.8c3.3-1.4 5.4-4 5.4-8.2z", "M5.6 7.4 2.6 8 4.4 5.6 7 5.2M8.6 10.4 8 13.4l2.4-1.8.4-2.6M4.6 11.4 2.6 13.4"] as const;
/** One 16 px line icon: a path and its stroke width. */
export const LineIcon = (p: IconProps): JSX.Element =>
  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width={p.w} stroke-linecap="round" stroke-linejoin="round"><path d={p.d} /></svg>;

const RING_LEN = 2 * Math.PI * 5.2;
/** The context ring: how full the model's context is, 0 to 1. */
export const Ring = (p: { pct: number }): JSX.Element =>
  <svg class="ctx-ring" viewBox="0 0 14 14"><circle class="bg" cx="7" cy="7" r="5.2" />
    <Show when={p.pct > 0}><circle class="fg" cx="7" cy="7" r="5.2" stroke-dasharray={RING_LEN.toFixed(2)} stroke-dashoffset={(RING_LEN * (1 - p.pct)).toFixed(2)} /></Show></svg>;

const Gemma = () => <svg class="m-ico" viewBox="0 0 24 24" fill="none"><path d="M12 2C12.6 7.5 16.5 11.4 22 12C16.5 12.6 12.6 16.5 12 22C11.4 16.5 7.5 12.6 2 12C7.5 11.4 11.4 7.5 12 2Z" fill="currentColor" /></svg>;
const Qwen = () => <svg class="m-ico" viewBox="0 0 24 24" fill="none"><path d="M12 2.5L19.8 7V17L12 21.5L4.2 17V7L12 2.5Z" stroke="currentColor" stroke-width="2" fill="none" /><path d="M12 7L16.2 12L12 17L7.8 12L12 7Z" fill="currentColor" /></svg>;
const Gpt = () => <svg class="m-ico" viewBox="0 0 24 24" fill="none" stroke="var(--m-teal)" stroke-width="1.9"><circle cx="12" cy="12" r="8.5" /><path d="M12 3.5v17M4.6 7.8l14.8 8.4M19.4 7.8L4.6 16.2" opacity="0.85" /><circle cx="12" cy="12" r="2.6" fill="var(--vscode-editor-background)" /></svg>;
const Other = () => <svg class="m-ico" viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="6" fill="currentColor" opacity="0.6" /></svg>;

function family(name: string): "gemma" | "qwen" | "gpt" | "" {
  const low = name.toLowerCase();
  if (low.includes("gemma") || low.includes("gemini")) return "gemma";
  if (low.includes("qwen")) return "qwen";
  return low.includes("gpt") ? "gpt" : "";
}
/** The mark for a model's family. */
export const ModelIcon = (p: { name: string }): JSX.Element =>
  <Show when={family(p.name) !== "gemma"} fallback={<Gemma />}>
    <Show when={family(p.name) !== "qwen"} fallback={<Qwen />}>
      <Show when={family(p.name) !== "gpt"} fallback={<Gpt />}><Other /></Show>
    </Show>
  </Show>;
