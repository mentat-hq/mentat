import type { Chart } from "../shared/charts";
import { createStore, flush, untrack } from "solid-js";
import type { Checkpoint, Ev, JobEvent, Mode, PastChat, PastJob, Preset } from "./events";
import { saved } from "./host";

// The panel's shared state. What is drawn lives in the store "s"; what is only remembered lives in "v". State that one
// view alone reads and writes stays in that view's own file.
//
// put() is the only way to change the store. It draws at once (flush), so code after it can read the new value and
// measure the page, as the message handler does all the time. Never call it inside a component body, a memo or an
// effect: Solid is drawing then and the change would come late.

export type JobStatus = "working" | "needs" | "done" | "stopped" | "failed" | "unfinished";
export interface ActsSummary { parts: { t: string; bad: boolean }[]; title: string }

/** One worker's run: a line in the chat, its steps and its transcript (jobEvents). */
export interface Job {
  id: number; n: number;  // n: its number in the chat's record, 0 for none
  title: string; status: JobStatus; kind: "read" | "change"; model: string; now: string;
  ask: number;      // the item it answers, 0 for none
  askMid: string;   // that message's id, which outlives a redrawn chat
  home: number;     // the reply its line belongs to once it ended
  live: boolean;    // its line stands in the live area, last in the chat
  steps: string[]; done: number; flags: { edit: boolean; check: boolean; checking: boolean; read: boolean; report: boolean };
  start: number; end: number; waited: number; stepAt: number; stepTools: number; tools: number; toolAt: number;
  ctx: { used: number; total: number } | null; acts: ActsSummary | null; branch: string; base: string; cps: Checkpoint[];
  files: string[];  // the ones it changed
  old: boolean;     // drawn again in an opened chat, where no time stands under its answer
  pr: string;       // the address of the pull request it opened
}

/** A line that looks like a secret: where it is, never what it says. commit is empty before the commit. */
export interface Secret { file: string; line: number; rule: string; commit: string }

/** What a card waits for, as the Overview lists it. */
export interface Waits { kind: string; title: string; at: number; job: string; shown: number }  // shown: by performance.now(), which no clock change moves
export type CardEvent = Ev<"approve_edit"> | Ev<"approve_command"> | Ev<"approve_access"> | Ev<"ask"> | Ev<"ssh_prompt">;
/** "open" waits for the person; any other state is the line that takes the buttons' place. */
export type CardState = "open" | "accepted" | "rejected" | "replied" | "cancelled";

export interface UserItem { k: "user"; id: number; text: string; mid: string; at: number; images: string[]; reaction: string;
  html: string;          // the text, drawn
  said: string;          // what it says: the person's own words where it quotes
  quotes: boolean }
/** It came unseen, so the "New" line stands right before it; "seen" once that line has done its work (fresh.ts). */
export interface Fresh { fresh?: "new" | "seen" | undefined }
export interface ReplyItem extends Fresh {
  k: "reply"; id: number; ack: string;
  chips: boolean;        // has a place for its workers' lines
  body: string | null;   // the streamed part, in its own box; null for a reply that came whole
  html: string;          // a reply that came whole
  raw: string;           // the text its bar copies and quotes, with the ack
  settled: boolean;      // it is whole, so it gets its bar
  at: number;
  charts?: Chart[];      // of its data, each with a button
  note?: string;         // the id of a trouble note, which can be rewritten
}
export type Item = Fresh & (UserItem | ReplyItem
  | { k: "live"; id: number }  // the live area, while mentat works (views/LiveLine.tsx)
  | { k: "error"; id: number; text: string }
  | { k: "card"; id: number; ev: CardEvent; waits: Waits; state: CardState; answer: string }
  | { k: "confirm"; id: number; ev: Ev<"edit_confirm">; cancelled: boolean }
  | { k: "head"; id: number; title: string; ask: number }
  | { k: "foot"; id: number; text: string; cls: string; acts: ActsSummary | null; mid: string }  // mid: the message that began the run
  | { k: "mode"; id: number; text: string; handsOff: boolean; folders: string[] }
  | { k: "secret"; id: number; found: Secret[]; more: number }
  | { k: "rewound"; id: number; text: string }
  | { k: "summary"; id: number; html: string });
export type NewItem = Item extends infer I ? I extends Item ? Omit<I, "id"> : never : never;

export interface Queued { id: number; text: string; images: string[]; mode: "steer" | "after"; sent: boolean }

/** What a run changed, for the button behind its "Done": undone of files can come again. why: nothing is there to undo. */
export interface RunFiles { files: number; undone: number; added: number; removed: number; why: string }

export interface State {
  now: number;           // the clock that ticking times are drawn from
  busy: boolean; stopping: boolean; hasOrchestrator: boolean; incognito: boolean;
  curMode: Mode; autoPreset: Preset | null; handsOffFolders: string[] | null;
  log: Item[]; welcome: boolean;
  editing: { id: number; wait: boolean } | null;
  pastJobs: PastJob[];   // workers of this chat from before this panel: only what the chat's record says
  jobs: Job[]; curJob: number; splitJob: number; editorJob: number;
  pop: { job: number; pinned: boolean } | null;
  live: { action: string; label: string; detail: boolean; time: string; needs: boolean; play: string };
  curAction: string; stall: string;
  gilb: boolean;  // there is room for Gilb on the message box (Gilb.tsx)
  queuedTasks: Queued[]; queuePaused: boolean;
  shownDiff: string;  // the waiting change that is open beside the chat
  runs: Record<string, RunFiles>; shownRun: string;  // by the message that began them; the one that is open beside the chat
  quote: string; pendingImages: string[];
  drafting: boolean;  // the input box holds something to send
  modelName: string; ctxTotal: number; ctxEstimate: number; ctxUsed: number;
  pastChats: PastChat[]; chatNow: { ts: number; title: string } | null;
}

export const [s, set] = createStore<State>({
  now: Date.now(),
  busy: false, stopping: false, hasOrchestrator: false, incognito: false,
  curMode: "edit", autoPreset: null, handsOffFolders: null,
  log: [], welcome: false,
  editing: null,
  pastJobs: [], jobs: [], curJob: 0, splitJob: 0, editorJob: 0,
  pop: null,
  live: { action: "Thinking", label: "", detail: false, time: "", needs: false, play: "" },
  curAction: "Thinking", stall: "", gilb: false,
  queuedTasks: [], queuePaused: false, shownDiff: "", runs: {}, shownRun: "",
  quote: "", pendingImages: [], drafting: false,
  modelName: "", ctxTotal: 32768, ctxEstimate: 0, ctxUsed: 0,
  pastChats: [], chatNow: null,
});

export function put(change: (x: State) => void): void { set((x) => { change(x); }); flush(); }

/** Remembered, never drawn. The names are the ones panel.js had. */
interface Remembered {
  isPlan: boolean; pickedMode: Mode | undefined; clearsDrawn: number; quotePin: number; lastEventAt: number; runStart: number; workStart: number; runAsk: number;
  curPhase: string; toolName: string; toolCmd: string; cmdOpen: boolean; curReply: number; curRaw: string; curShown: number; pendingThink: string;
  cpJob: number; ovFrom: boolean; pinnedLook: boolean | null;
}
export const v: Remembered = {
  isPlan: false,
  pickedMode: undefined,      // a mode clicked before the agent's "ready" event: that event must not undo it
  clearsDrawn: 0,             // chats the panel emptied itself, before the agent's own "cleared" comes back
  quotePin: saved().quotePin ?? -1,  // set by __mentat.pin(), so mockups and their real renders show the same quote
  lastEventAt: Date.now(), runStart: 0, workStart: 0,
  runAsk: 0,                  // the message (an item) that began the run, 0 while nothing runs
  curPhase: "", toolName: "", toolCmd: "", cmdOpen: false,
  curReply: 0,                // the reply being streamed (an item), 0 for none
  curRaw: "",                 // its text so far
  curShown: 0,                // how much of it is drawn
  pendingThink: "",
  cpJob: 0,                   // the last job with checkpoints: an undo made after its run still shows there
  ovFrom: false,              // the open worker was opened from the Overview, so Back returns there
  pinnedLook: saved().quotePin === undefined ? null : true,  // pinned with the quote: a test window counts as looked at
};

/** Every worker event is kept here by job, because the transcript is rebuilt from them. */
export const jobEvents = new Map<number, JobEvent[]>();

/** Elements that code must find again: a log item's, and the mark on a worker's line. */
export const itemEl = new Map<number, HTMLElement>();
export const markEl = new Map<number, HTMLElement>();

export const jobOf = (id: number): Job | undefined => s.jobs.find((j) => j.id === id);
export const curJob = (): Job | undefined => (s.curJob ? jobOf(s.curJob) : undefined);
export function putJob(id: number, change: (j: Job) => void): void {
  put((x) => { const j = x.jobs.find((y) => y.id === id); if (j) change(j); });
}

let ids = 0;
export const newId = () => ++ids;
/** Adds an item at the end of the chat, or right after another one. */
export function add(item: NewItem, after = 0): number {
  const id = newId();
  put((x) => {
    const at = after ? x.log.findIndex((i) => i.id === after) : -1;
    x.log.splice(at < 0 ? x.log.length : at + 1, 0, { ...item, id });
  });
  return id;
}
export function putItem<K extends Item["k"]>(id: number, k: K, change: (i: Extract<Item, { k: K }>) => void): void {
  put((x) => { const i = x.log.find((y) => y.id === id); if (i && is(i, k)) change(i); });
}
export function is<K extends Item["k"]>(i: Item, k: K): i is Extract<Item, { k: K }> { return i.k === k; }
export function all<K extends Item["k"]>(k: K): Extract<Item, { k: K }>[] {
  const out: Extract<Item, { k: K }>[] = [];
  for (const i of s.log) if (is(i, k)) out.push(i);
  return out;
}
/** Reads the chat but follows only which items it has: following every field of a long chat is slow. */
export function ofLog<T>(read: (log: Item[]) => T): T {
  const log = s.log;
  void log.length;
  return untrack(() => read(log));
}
export function drop(id: number): void {
  put((x) => { const at = x.log.findIndex((i) => i.id === id); if (at >= 0) x.log.splice(at, 1); });
  itemEl.delete(id);
}
/** Replaces the whole chat in one go: a flush and a layout per message made a long chat slow to open. */
export function setLog(items: Item[]): void {
  itemEl.clear();
  put((x) => { x.log = items; });
}
/** The cards that wait on the person, oldest first. */
export const ovPending = () => ofLog(() => all("card")).filter((c) => c.state === "open");

