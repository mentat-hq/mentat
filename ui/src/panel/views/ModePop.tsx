import type { Ev } from "../events";

// STUB, lane B: the popover above a mode button (Shai-Hulud folders, Auto presets). The host sends the items.
export function onWormMenu(_ev: Ev<"worm_menu">): void {}
export function onWormAdded(_ev: Ev<"worm_added">): void {}
export function onAutoMenu(_ev: Ev<"auto_menu">): void {}
/** A menu or popover never leaves the panel: it gets at most the room on its side of the box (panel.css --room). */
export function fitPop(_p: HTMLElement): void {}
export function mountModePop(): void {}
