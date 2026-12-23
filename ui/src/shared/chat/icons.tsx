import { Show } from "solid-js";
import type { JSX } from "@solidjs/web";

type IconProps = { d: string; w: number };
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
