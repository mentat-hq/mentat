// The Settings tab's own line to VS Code: the only file here that asks for its API.
import type { Host, HostMsg, PageMsg } from "./page/messages";

interface Kept { tab?: string }
declare function acquireVsCodeApi(): { postMessage(m: PageMsg): void; getState(): Kept | undefined; setState(s: Kept): void };

const vscode = acquireVsCodeApi();
export const host: Host = {
  post: (m) => vscode.postMessage(JSON.parse(JSON.stringify(m))),  // a plain copy: VS Code can't send a piece of a store
  savedTab: () => vscode.getState()?.tab,
  saveTab: (tab) => vscode.setState({ ...(vscode.getState() || {}), tab }),
};
export const listen = (on: (m: HostMsg) => void): void => window.addEventListener("message", (e) => on(e.data as HostMsg));
