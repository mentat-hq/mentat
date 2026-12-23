// The worker's editor tab (worker.html): the same view, fed by messages from the extension.
import type { WorkerEvent, WorkerJob, WorkerMeta } from "./model";
import { mountWorker } from "./Worker";
import type { WorkerOptions, WorkerView } from "./Worker";

/** What the page needs from the extension. */
export interface WorkerHost {
  post: (m: { type: "worker_ready" } | Parameters<NonNullable<WorkerOptions["post"]>>[0]) => void;
  /** Calls fn with every message. */
  listen: (fn: (m: unknown) => void) => void;
}

const isObject = (x: unknown): x is Record<string, unknown> => typeof x === "object" && x !== null;
const isMeta = (x: unknown): x is WorkerMeta => isObject(x) && typeof x.id === "number" && typeof x.status === "string";
const isEvent = (x: unknown): x is WorkerEvent => isObject(x) && typeof x.type === "string";
const isJob = (x: unknown): x is WorkerJob => isObject(x) && (!x.meta || isMeta(x.meta)) && (!x.events || Array.isArray(x.events));

export function startWorkerPage(host: WorkerHost): WorkerView {
  const root = document.getElementById("wkRoot");
  if (!root) throw new Error("the page has no #wkRoot");
  const view = mountWorker(root, { standalone: true, post: host.post });
  host.listen((m) => {
    if (!isObject(m)) return;
    if (m.type === "load" && isJob(m.job)) view.load(m.job);
    else if (m.type === "event" && typeof m.job === "number") view.event(m.job, isMeta(m.meta) ? m.meta : null, isEvent(m.ev) ? m.ev : null);
  });
  host.post({ type: "worker_ready" });
  return view;
}
