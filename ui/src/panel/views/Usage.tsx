import type { Stats } from "../events";
import { put } from "../store";

// STUB, lane B: the context ring, the usage popover and Stats for Nerds.
export function setRing(used: number, _estimated: boolean): void { put((x) => { x.ctxUsed = used; }); }
export function onStats(_s: Stats): void {}
export function closeUsage(): void {}
export function mountUsage(): void { setRing(0, false); }
