import type { Msg, Name } from "./events";

// The panel's one door to the page around it and to mentat (page/host.js): what it sends, what it
// gets and what it keeps over a reload. Only this file uses "as": it is where untyped messages come in.
const vscode = acquireVsCodeApi();

/** A message to mentat: its type must be in src/mentat/events.json. It goes as a plain copy, never as a piece of the store. */
export interface Out { type: Name; [field: string]: unknown }
export function post(m: Out): void { vscode.postMessage(JSON.parse(JSON.stringify(m))); }

export interface Saved { quotePin?: number; model?: string; chats?: boolean; settingsTab?: string }
export function saved(): Saved { return (vscode.getState() || {}) as Saved; }
export function save(part: Saved): void { vscode.setState({ ...saved(), ...part }); }

/** Every message from mentat and from the page's other parts. */
export function listen(on: (ev: Msg) => void): void {
  window.addEventListener("message", ({ data }: MessageEvent<unknown>) => {
    const t = (data as { type?: unknown } | null)?.type;
    if (typeof t === "string") on(data as Msg);
  });
}
