// GPU queue (odin): who holds the GPU lock and who waits. Shown as the GPU section of the Overview.
import type { JSX } from "@solidjs/web";
import { createSignal, flush, Show } from "solid-js";
import type { Ev, GpuJob, GpuSnap } from "../events";
import { post } from "../host";
import type { IconName } from "./OvParts";

export interface GpuRow { key: string; k: string; ico: IconName; t: string; s: string; tm: string; act: string; tip: string }

const ASK_MS = 20000;
/** The queue as it is now, null on a machine without one. */
export const [gpuQueue, setQueue] = createSignal<GpuSnap | null>(null);
let gpuOn = false, gpuTimer = 0;

export function gpuDur(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return s < 60 ? s + "s" : s < 3600 ? Math.floor(s / 60) + "m" : Math.floor(s / 3600) + "h" + String(Math.floor(s % 3600 / 60)).padStart(2, "0");
}
export const askGpu = (): void => post({ type: "gpu_queue" });
export function onGpuQueue(ev: Ev<"gpu_queue">): void {
  gpuOn = !!ev.available;
  setQueue((q) => (gpuOn ? ev.snap || q : null));
  flush();
  if (gpuOn && !gpuTimer) gpuTimer = window.setInterval(() => { if (!document.hidden) askGpu(); }, ASK_MS);
}
export const hasGpuQueue = (): boolean => gpuOn;

export function gpuRows(): GpuRow[] | null {
  const snap = gpuQueue();
  if (!snap) return null;
  const row = (j: GpuJob, run: boolean): GpuRow => ({ key: "gpu:" + j.name, k: run ? "hold" : "gw", ico: run ? "hold" : j.on === "lock" ? "lock" : j.on === "ram" ? "ram" : "idle",
    t: j.name, s: "", tm: gpuDur(j.seconds), act: "",
    tip: (j.where ? j.where + ", " : "") + (run ? "holds the GPU" : j.on === "lock" ? "waits for lock" : j.on === "ram" ? "waits for RAM" : "waits for idle GPU") });
  return [...snap.running.map((j) => row(j, true)), ...snap.waiting.map((j) => row(j, false))];
}
export interface Vram { used: number; total: number }
export function gpuVram(): Vram | null {
  const g = gpuQueue()?.gpu;
  return g && g.total_mb ? { used: g.used_mb, total: g.total_mb } : null;
}
export const VramBar = (p: { vram: Vram | null }): JSX.Element =>
  <Show when={p.vram}>{(v) => <span class="ov-vram" data-tip={"VRAM " + (v().used / 1024).toFixed(1) + " / " + Math.round(v().total / 1024) + " GB"}>
    <i style={{ width: Math.min(100, v().used / v().total * 100).toFixed(0) + "%" }} /></span>}</Show>;

export function mountGpu(): void { askGpu(); }
