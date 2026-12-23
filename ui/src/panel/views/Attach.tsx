import type { Ev } from "../events";
import { put } from "../store";
import { byId } from "../../shared/dom";
import { syncSendState } from "./Composer";

// STUB, lane B: the + menu with the starters, pasted and picked images, the full-size picture.
export function imgSrc(b64: string): string { return (b64.startsWith("/9j/") ? "data:image/jpeg;base64," : "data:image/png;base64,") + b64; }
const lightbox = byId("lightbox");
export function openLightbox(src: string): void {
  const im = lightbox.querySelector("img");
  if (im) im.src = src;
  lightbox.classList.add("open");
}
export async function addPendingImage(b64: string): Promise<void> { put((x) => { x.pendingImages.push(b64); }); syncSendState(); }
export function onStarters(_ev: Ev<"starters">): void {}
export function onStartersMenuRequest(): void {}
export function onRepoHints(_ev: Ev<"repo_hints">): void {}
export function mountAttach(): void {}
