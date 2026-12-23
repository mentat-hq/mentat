import { byId } from "../../shared/dom";
import { sideSync } from "./FullScreen";

// STUB, lane C: the Overview page, its button and badge.
export const ovIsOpen = (): boolean => document.body.classList.contains("ov-open");
export function ovOpen(): void {}
export function ovClose(): void { document.body.classList.remove("ov-open"); byId("ovBtn").classList.remove("open"); sideSync(); }
/** What waits on the person or runs changed outside the store (hosts, GPU). */
export function ovChanged(): void { ovBadge(); }
export function ovBadge(): void {}
export function mountOverview(): void {}
