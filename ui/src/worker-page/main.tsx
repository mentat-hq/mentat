import { startWorkerPage } from "../worker";

// A worker's transcript in its own editor tab (media/worker.html).
const vscode = acquireVsCodeApi();
window.__worker = startWorkerPage({
  post: (m) => vscode.postMessage(m),
  listen: (on) => window.addEventListener("message", ({ data }: MessageEvent<unknown>) => on(data)),
});
