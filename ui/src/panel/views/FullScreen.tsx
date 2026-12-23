import type { Ev } from "../events";
import { put } from "../store";
import { chat } from "./Log";

// STUB, lane C: mentat in full screen (issue 762) and the column beside the chat.
/** The column beside the chat holds one thing at a time: a worker, the Overview or the context. */
export function sideSync(): void {
  const b = document.body.classList;
  b.toggle("side-open", b.contains("wv-open") || b.contains("ov-open") || b.contains("cx-open"));
  chat.syncSoon();
}
export function fsToggle(_what: string): void {}
export function fsChats(): void {}
export function fsTurn(_on: boolean): void {}
export function onSessions(ev: Ev<"sessions">): void { put((x) => { x.pastChats = ev.sessions ?? []; x.chatNow = ev.current ?? null; }); }
export function mountFullScreen(): void {}
