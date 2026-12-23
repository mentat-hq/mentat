import type { Ev } from "../events";
import { post } from "../host";
import { sideSync } from "./FullScreen";

// STUB, lane C: the context page.
export function cxSend(m: { op: string; [field: string]: unknown }): void { post({ type: "context", ...m }); }
export const cxIsOpen = (): boolean => document.body.classList.contains("cx-open");
export function cxOpen(): void {}
export function cxClose(): void { document.body.classList.remove("cx-open"); sideSync(); }
export function onContext(_ev: Ev<"context"> | Ev<"context_changed">): void {}
export function mountContext(): void {}
