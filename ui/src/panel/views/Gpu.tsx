import type { Ev } from "../events";
import { post } from "../host";

// STUB, lane C: the GPU queue (odin), a section of the Overview.
export function onGpuQueue(_ev: Ev<"gpu_queue">): void {}
export function mountGpu(): void { post({ type: "gpu_queue" }); }
