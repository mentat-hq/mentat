// What a worker's transcript shows, worked out from its events. No page here: apply() changes a plain WorkerLog, so it
// also runs in node (tests) and on a store's draft.
import { fmtDur, fmtElapsed } from "../shared/chat/format";

/** An event of a worker's run as the agent sends it. Fields are checked where they are read. */
export interface WorkerEvent { type: string; at?: unknown; kind?: unknown; title?: unknown; text?: unknown; name?: unknown; detail?: unknown; status?: unknown; how?: unknown }
export interface WorkerStep { text: string; state: string }
/** The job itself: everything about the worker that is not in its events. */
export interface WorkerMeta {
  id: number;
  title?: string;
  status: string;
  steps?: WorkerStep[];
  /** The steps are guessed phases, not the worker's own. */
  auto?: boolean;
  start?: number;
  end?: number;
  now?: string;
  model?: string;
  ctx?: { used: number; total: number } | null;
}
export interface WorkerJob { meta: WorkerMeta | null; events?: WorkerEvent[] }

/** One tool call. `tail` is there while a command runs: its last output lines. */
export interface CallRow { kind: "call"; id: number; verb: string; target: string; tip: string; mark: string; look: string; cur: boolean; time: string; timeTip?: string; rowTip?: string; tail?: string[] }
export interface NoteRow { kind: "note"; id: number; text: string }
export interface ThinkRow { kind: "think"; id: number; text: string }
export type Row = CallRow | NoteRow | ThinkRow;

export interface RunItem { kind: "run"; id: number; text: string; tip?: string }
export interface SayItem { kind: "say"; id: number; raw: string; streaming: boolean }
/** Every tool call between two messages: one quiet line, its rows on a click. */
export interface GroupItem { kind: "group"; id: number; open: boolean; rows: Row[] }
export interface ReplyItem { kind: "reply"; id: number; text: string }
export interface EndItem { kind: "end"; id: number; text: string; look: string }
export type Item = RunItem | SayItem | GroupItem | ReplyItem | EndItem;

export interface WorkerLog {
  items: Item[];
  seq: number;
  /** The timeline item that is still open for more text or calls, 0 for none. */
  last: number;
  /** The last line of tool calls, 0 for none. */
  lastGroup: number;
  /** The step that runs now. */
  cur: { group: number; row: number; start: number; think: number } | null;
  /** Thinking and notes that came before the tool call they belong to. */
  held: (NoteRow | ThinkRow)[];
  /** When the last step ended (or the run started), for step times that include thinking. */
  lastEnd: number;
}
export const emptyLog = (): WorkerLog => ({ items: [], seq: 0, last: 0, lastGroup: 0, cur: null, held: [], lastEnd: 0 });

const STEP_VERB: Record<string, string> = { run_command: "Run", read_file: "Read", list_files: "List", search: "Search", outline: "Outline",
  write_file: "Write", append_file: "Append", replace_in_file: "Edit", replace_lines: "Edit", ask_specialist: "Ask",
  review: "Review", submit_plan: "Plan", remote_read: "Read", remote_write: "Write", remote_exec: "Run" };
// What a group's line says for each kind of call: [while it runs, after, one of them].
const DID: Record<string, readonly [string, string, string]> = { Run: ["running", "ran", "command"], Read: ["reading", "read", "file"], Outline: ["reading", "read", "file"],
  List: ["listing", "listed", "folder"], Search: ["searching", "searched", "time"], Edit: ["editing", "edited", "file"], Write: ["editing", "edited", "file"], Append: ["editing", "edited", "file"] };
const OTHER = ["using", "used", "tool"] as const;
const MARK: Record<string, string> = { ok: "✓", failed: "✗", "timed out": "✗", declined: "–", stopped: "■" };
const TAIL_LINES = 3, THINK_MAX = 20000;

const str = (v: unknown): string => String(v || "");
const verbOf = (name: string): string => STEP_VERB[name] || (name.startsWith("mcp__") ? "MCP" : name.replace(/_/g, " "));

function runLabel(kind: string): string {
  if (kind === "restart") return "Restarted";
  if (kind === "retry") return "Fix retry";
  if (kind === "review") return "Final review";
  return kind.replace(/^step /, "Step ");
}

const groupById = (log: WorkerLog, id: number): GroupItem | undefined => log.items.findLast((x): x is GroupItem => x.kind === "group" && x.id === id);
const lastSay = (log: WorkerLog): SayItem | undefined => log.items.findLast((x): x is SayItem => x.kind === "say");
/** The step that runs now, as its row. */
export function curRow(log: WorkerLog): CallRow | undefined {
  const cur = log.cur;
  return cur ? groupById(log, cur.group)?.rows.find((r): r is CallRow => r.kind === "call" && r.id === cur.row) : undefined;
}

/** The group a new call belongs to: the open one, or a new one at the end. */
function openGroup(log: WorkerLog): GroupItem | undefined {
  const open = groupById(log, log.last);
  if (open) return open;
  const id = ++log.seq;
  log.items.push({ kind: "group", id, open: false, rows: [] });
  log.last = log.lastGroup = id;
  return groupById(log, id);
}
function flushHeld(log: WorkerLog, group: GroupItem): void {
  group.rows.push(...log.held);
  log.held = [];
}

function closeStep(log: WorkerLog, status: string, detail: string, at: number): void {
  const cur = log.cur, row = curRow(log);
  if (!cur || !row) return;
  const ran = at && cur.start ? Math.max(0, at - cur.start) : 0;
  if (at) log.lastEnd = at;
  row.mark = MARK[status] || "✓";
  row.look = status === "ok" ? "ok" : status === "declined" || status === "stopped" ? "dim" : "bad";
  row.cur = false;
  row.time = at && cur.start ? fmtDur(cur.think + ran) : "";
  row.timeTip = "thinking " + fmtDur(cur.think) + " + " + row.verb + " " + fmtDur(ran);
  if (detail && status !== "ok") row.rowTip = detail;
  delete row.tail;
  log.cur = null;
}

// Whether the report says what the draft said, not counting its lines of facts: it adds next to nothing of its own,
// and keeps at least half (mentat drops claims it could not confirm). A short line like "I will fix the parser" is
// no answer: it stays.
export function sameAnswer(draft: string, report: string): boolean {
  const words = (t: string): string[] => t.toLowerCase().match(/[\p{L}\p{N}_]+/gu) || [];
  const a = words(draft), b = words(report.split("\n").filter((ln) => !/^\W*(Changed|Checks|Git|PR|Undone by mentat):/.test(ln)).join("\n"));
  const share = (x: string[], y: string[]) => { const has = new Set(y); return x.filter((w) => has.has(w)).length / (x.length || 1); };
  return a.length >= 12 && share(b, a) >= 0.8 && share(a, b) >= 0.5;
}

/** Adds one event. live: it arrives in real time (durations from the clock), not from history. start: when the run began. */
export function apply(log: WorkerLog, ev: WorkerEvent, live: boolean, start?: number): void {
  const at = Number(ev.at) || (live ? Date.now() : 0);
  switch (ev.type) {
    case "run_start": {
      closeStep(log, "ok", "", at);
      log.lastEnd = at;
      log.last = 0;
      if (!ev.kind || ev.kind === "new") return;  // the header already says what it is about
      log.items.push({ kind: "run", id: ++log.seq, text: runLabel(String(ev.kind)), ...(ev.title ? { tip: String(ev.title) } : {}) });
      return;
    }
    case "say": {
      const open = log.items.findLast((x): x is SayItem => x.kind === "say" && x.id === log.last);
      if (open) { open.raw += str(ev.text); return; }
      log.last = ++log.seq;
      log.items.push({ kind: "say", id: log.last, raw: str(ev.text), streaming: true });
      return;
    }
    case "think": {
      const pre = log.held.at(-1);
      if (pre?.kind === "think") pre.text = (pre.text + str(ev.text)).slice(-THINK_MAX);
      else log.held.push({ kind: "think", id: ++log.seq, text: str(ev.text).slice(-THINK_MAX) });
      return;
    }
    case "tool_start": {
      const name = str(ev.name);
      if (name === "checklist") return;
      closeStep(log, "ok", "", at);
      const group = openGroup(log);
      if (!group) return;
      flushHeld(log, group);
      const tip = str(ev.detail), id = ++log.seq;
      group.rows.push({ kind: "call", id, verb: verbOf(name), target: tip.split("\n")[0] ?? "", tip, mark: "●", look: "live", cur: true, time: "",
        ...(name === "run_command" || name === "remote_exec" ? { tail: [] } : {}) });
      // Issue 138: the model's thinking before a step counts toward it (reads take ~0s, so tool time alone was "0.0s").
      log.cur = { group: group.id, row: id, start: at, think: at && log.lastEnd ? Math.max(0, at - log.lastEnd) : 0 };
      return;
    }
    case "tool_end":
      if (str(ev.name) !== "checklist") closeStep(log, String(ev.status || "ok"), str(ev.detail), at);
      return;
    case "tool_output": {
      const row = curRow(log);
      if (!row?.tail) return;
      // The tail shows the command's last three real lines, one row each (issue 307).
      // Each event is one or more whole lines; within a line a \r starts it over (a progress bar's last state).
      const lines = str(ev.text).split("\n").map((ln) => ln.split("\r").filter((p) => p.trim()).pop() || "").filter((x) => x.trim());
      row.tail = [...row.tail, ...lines].slice(-TAIL_LINES);
      return;
    }
    case "info": {
      const note: NoteRow = { kind: "note", id: ++log.seq, text: str(ev.text) }, group = groupById(log, log.last);
      if (group) group.rows.push(note); else log.held.push(note);
      return;
    }
    case "reply":
      log.items.push({ kind: "reply", id: ++log.seq, text: str(ev.text) });
      log.last = 0;
      return;
    case "end": {
      closeStep(log, ev.how === "Stopped" ? "stopped" : "ok", "", at);
      const text = str(ev.text).trim(), draft = lastSay(log);
      if (log.held.length) {  // thinking after the last call stays with it; a worker that called nothing gets its own line
        if (!log.lastGroup) {
          log.lastGroup = ++log.seq;
          const at = draft ? log.items.findIndex((x) => x.id === draft.id) : log.items.length;
          log.items.splice(at, 0, { kind: "group", id: log.lastGroup, open: false, rows: [] });
        }
        const group = groupById(log, log.lastGroup);
        if (group) flushHeld(log, group);
      }
      const said = draft ? draft.raw.trim() : "";
      if (draft && said) { draft.raw = said; draft.streaming = false; }
      if (text && !(said && said.endsWith(text))) {
        // The report is the worker's last answer plus the facts mentat adds, so it takes that answer's place (issue 755).
        if (draft && said && sameAnswer(said, text)) log.items.splice(log.items.findIndex((x) => x.id === draft.id), 1);
        log.items.push({ kind: "say", id: ++log.seq, raw: text, streaming: false });
      }
      // Same footer as a finished run in the chat: mark, word, how long it took (issue 306).
      const how = String(ev.how || "Done");
      const took = at && start ? fmtElapsed(Math.max(1, Math.round((at - start) / 1000))) : "";
      log.items.push({ kind: "end", id: ++log.seq, text: how + (took ? " · " + took : ""), look: how === "Done" ? "done" : how === "Stopped" ? "stopped" : "bad" });
      log.last = 0;
    }
  }
}

/** What a group's one line says, in parts; `bad` follows its part in red. */
export function groupLine(rows: readonly Row[]): { text: string; bad: string }[] {
  const kinds = new Map<string, { now: string; did: string; noun: string; n: number; bad: number; live: boolean; files: Set<string> }>();
  for (const r of rows) {
    if (r.kind !== "call") continue;
    const [now, did, noun] = DID[r.verb] || OTHER;
    const k = kinds.get(did) || { now, did, noun, n: 0, bad: 0, live: false, files: new Set<string>() };
    k.n++; k.files.add(r.target); k.bad += r.look === "bad" ? 1 : 0; k.live = k.live || r.cur;
    kinds.set(did, k);
  }
  if (!kinds.size) return [{ text: "Details", bad: "" }];
  return Array.from(kinds.values(), (k, i) => {
    const n = k.noun === "file" ? k.files.size : k.n, word = k.live ? k.now : k.did;
    return { text: (i ? ", " + word : word.charAt(0).toUpperCase() + word.slice(1)) + " " + n + " " + k.noun + (n === 1 ? "" : "s"),
      bad: k.bad ? (k.n === 1 ? "(failed)" : "(" + k.bad + " failed)") : "" };
  });
}
