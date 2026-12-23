import type { Msg, Name } from "./events";

// The panel's one door to VS Code: what it sends, what it gets and what it keeps over a reload. Only this file uses
// "as": it is where untyped messages come in.
const vscode = acquireVsCodeApi();

/** A message to the extension host: its type must be in src/mentat/events.json. */
export interface Out { type: Name; [field: string]: unknown }
export function post(m: Out): void { vscode.postMessage(m); }

export interface Saved { quotePin?: number; model?: string; chats?: boolean }
export function saved(): Saved { return (vscode.getState() || {}) as Saved; }
export function save(part: Saved): void { vscode.setState({ ...saved(), ...part }); }

/** Every message from the extension host. */
export function listen(on: (ev: Msg) => void): void {
  window.addEventListener("message", ({ data }: MessageEvent<unknown>) => {
    const t = (data as { type?: unknown } | null)?.type;
    if (typeof t === "string") on(data as Msg);
  });
}

/** The same, unread, for the worker's own page. */
export function listenRaw(on: (m: unknown) => void): void {
  window.addEventListener("message", ({ data }: MessageEvent<unknown>) => on(data));
}
export function postRaw(m: { type: string }): void { vscode.postMessage(m); }

