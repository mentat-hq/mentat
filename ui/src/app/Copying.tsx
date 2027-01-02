// Dropped files on their way into a project (Drop.tsx): a tab beside the chat with how far they are, and Stop.
import { createSignal, flush } from "solid-js";
import type { JSX } from "@solidjs/web";
import { LogoShapes } from "../shared/chat/Logo";
import { FileIcon } from "./fileicons";

/** name: of the first file, which opens when all are there. size, done: bytes of all of them. */
interface Copy { name: string; files: number; size: number; done: number; stop: () => void }
const [now, setNow] = createSignal<Copy | null>(null);
export const copying = now;
export function setCopying(c: Copy | null): void { setNow(c); flush(); }

/** Stands for the copy where a file has its path. No path holds a NUL. */
export const COPY = "\0copy/";
const amount = (done: number, size: number): string => {
  const [by, unit] = size >= 1e9 ? [1e9, "GB"] as const : [1e6, "MB"] as const;
  return `${(done / by).toFixed(1)} of ${(size / by).toFixed(1)} ${unit} copied`;
};
/** mentat's logo, turning: something large is on its way. */
export const Turning = (): JSX.Element => <svg class="cp-logo" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="butt"><LogoShapes /></svg>;
export const CopyPage = (): JSX.Element => <>
  <div class="fv-path"><span class="fv-title"><b>{now()?.name}{(now()?.files ?? 0) > 1 ? ` and ${(now()?.files ?? 0) - 1} more` : ""}</b></span>
    <button type="button" class="fv-btn" aria-label="Stop" data-tip="Stop" onClick={() => now()?.stop()}><FileIcon name="stop" /></button></div>
  <div class="fv-body" tabindex="-1"><div class="cp-wait">
    <Turning />
    <b role="progressbar" aria-label="Copied" aria-valuemin="0" aria-valuemax="100" aria-valuenow={part()}>{part()}%</b><span>{amount(now()?.done ?? 0, now()?.size ?? 0)}</span></div></div></>;
const part = (): number => { const c = now(); return c?.size ? Math.floor(100 * c.done / c.size) : 0; };
