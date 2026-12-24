import type { Msg, Name } from "./events";

// The panel's one door to VS Code: what it sends, what it gets and what it keeps over a reload. Only this file uses
// "as": it is where untyped messages come in.
const vscode = acquireVsCodeApi();

/** A message to the extension host: its type must be in src/mentat/events.json. It goes as a plain copy, because
 *  VS Code can't send a piece of the store (DataCloneError). */
export interface Out { type: Name; [field: string]: unknown }
export function post(m: Out): void { vscode.postMessage(JSON.parse(JSON.stringify(m))); }

export interface Saved { quotePin?: number; model?: string; chats?: boolean; settingsTab?: string }
export function saved(): Saved { return (vscode.getState() || {}) as Saved; }
export function save(part: Saved): void { vscode.setState({ ...saved(), ...part }); }

/** Every message from the extension host. */
export function listen(on: (ev: Msg) => void): void {
  window.addEventListener("message", ({ data }: MessageEvent<unknown>) => {
    const t = (data as { type?: unknown } | null)?.type;
    if (typeof t === "string") on(data as Msg);
  });
}
