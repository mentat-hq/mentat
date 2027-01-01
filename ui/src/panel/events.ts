import type { Chart } from "../shared/charts";
import type { Queued } from "./store";
import type { OvSent } from "./views/Overview";
import type names from "../../../src/mentat/events.json";
import type { HostMsg } from "../settings/messages";

// The messages the panel handles, by type. The names are the ones in src/mentat/events.json, the contract with the
// agent and extension.js; tests/test_events.py checks that file. The payloads are written here by hand. A field is
// optional where the sender may leave it out.
export type Name = keyof (typeof names)["events"];

export type Mode = "ask" | "edit" | "auto" | "hands-off";
export interface Action { kind: string; what: string; status: string; url?: string }
export interface Preset { name: string; label: string; about?: string }
export interface OldMessage { role: string; content?: string | null; images?: string[]; mid?: string; reaction?: string; re?: string; re_ask?: string; charts?: Chart[]; note?: string; changed?: boolean; of?: string }
/** What the agent keeps with a chat (src/mentat/chatrecord.py), as far as the panel shows it. Times are in seconds. */
export interface PastJob { n: number; title: string; mid: string; state: string; ended: number; branch: string; pr: string }
export interface ChatRecord { jobs: PastJob[]; files?: string[] }
export interface PastChat { id: string; title: string; ts: number }
export interface Starter { id: string; label: string; hint?: string; icon?: string; prompt: string; pin?: boolean; source?: string; file?: string; ctx?: string }
export interface Checkpoint { sha: string; label: string; n: number }
export interface SshRun { id: string; kind: string; what: string; host: string }
export interface SshHost { alias: string; hostname: string; user?: string; port?: number; connected: boolean; mode: string; active?: Omit<SshRun, "host">[] }
export interface HandsOffFolder { path: string; on?: boolean; why?: string; kind?: string }
export interface AutoPreset { id: string; label: string; detail?: string; hot?: boolean }
export interface Progress { phase: string; tok_s?: number; gpu?: number | null; silent: number }
export interface Remember { chat?: boolean; project?: { kind: string; rule: string }; why?: string; site?: string }
export interface ContextRule { label: string; sub: string; rules?: number; tokens: number }
export interface ContextPin { path: string; kind: string; start?: number; end?: number; how: string; tokens: number }
export interface ContextNote { text: string; by: string; at: number }
export interface ContextSaved { name: string; title?: string; kind: string; by: string; at: number }
export interface ContextData { root?: string; window?: number; tokens: number; budget?: number; rules: ContextRule[]; pins: ContextPin[]; notes: ContextNote[]; saved: ContextSaved[] }
export interface AllTime {
  turns?: number; tool_calls?: number; total_eval_tokens?: number; peak_tok_s?: number;
  models?: Record<string, { turns?: number; peak_tok_s?: number }>;
}
export interface Stats {
  model: string; profile: string; mode: string; ext_version?: string; prompt_tokens: number; context: number; context_pct?: number;
  compact_at_pct?: number; last_tok_s?: number; last_prefill_s?: number; tok_s_history?: number[]; turns: number; tool_calls: number;
  files_edited: number; total_eval_tokens: number; gpu?: string; historic?: AllTime;
  vram?: { name?: string; used_mb: number; total_mb: number } | null;
  loaded?: { name: string; size: string; until?: string }[] | null;
  top_chats?: { total?: number; chats?: { title: string; tokens: number; current?: boolean }[] };
}

export interface Shapes {
  allow_list: { items?: string[]; pending?: boolean };
  secret_found: { found: { file: string; line: number; rule: string; commit: string }[]; more: number };
  approve_access: { id: string; kind?: string; question?: string; choices?: string[] };
  approve_command: { id: string; command?: string; host?: string; remember?: Remember };
  approve_edit: { id: string; path: string; diff?: string; new?: string };
  ask: { id: string; question?: string };
  attach_image: { b64?: string };
  auto_menu: { items?: AutoPreset[]; current?: string };
  cancelled: { idle?: boolean; text?: string; actions?: Action[]; waited?: number; gone?: boolean; back?: boolean };  // gone: the agent itself ended. back: the message goes back into the box
  checklist: { steps?: string[]; done?: number };
  checkpoint: { sha?: string; label?: string; n?: number; branch?: string };
  run_changes: { mid: string; files?: { at?: string; added?: number; removed?: number }[]; why?: string };
  run_shown: { mid: string };  // the run that is open beside the chat, "" for none
  close_settings: object;
  cleared: { fresh?: boolean; first?: string };
  context: { op?: string; error?: string; context?: ContextData };
  context_changed: object;
  diff_shown: { id: string };  // the waiting change that is open beside the chat, "" for none
  done: { text?: string; charts?: Chart[]; reacted?: boolean; actions?: Action[]; unfinished?: string[]; waited?: number };  // waited: ms its cards stood open
  edit_confirm: { risks?: string[]; keep_only?: boolean };
  end: { how: string; text?: string };
  error: { text?: string; waited?: number; gone?: boolean };
  details: OvSent;
  details_act: { key: string };
  details_show: { tab: "ov" | "cx" | "hosts" };
  /** The eye: is the editor following the edits, and did one wait? No "on": nothing was edited yet. */
  follow: { on?: boolean; dot?: boolean };
  heartbeat: { what?: string };
  hosts: { hosts?: SshHost[]; error?: string; activitySeq?: number };
  incognito: { on?: boolean };
  info: { text?: string; gone?: boolean };
  insert_input: { text: string };
  job_start: { job?: number; title?: string; ack?: string; at?: number };
  /** Is the person looking at the chat? In view, in the VS Code window they are using. */
  looking: { on: boolean };
  mode: { mode?: Mode; preset?: Preset; plan?: boolean; folders?: string[] };
  mode_note: { mode?: Mode; text?: string; folders?: string[] };
  notify: { title: string; text: string; ended: boolean };  // the person is in another program
  open_allow: object;
  open_settings: { key?: string };
  orch_reply: { text?: string };
  plan: { steps?: string[]; done?: number };
  progress: Progress;
  rail_style: { value?: string };
  note: { id: string; text: string; charts?: Chart[] };  // trouble during a run, the same id again rewrites it; or a chart that the person made
  reaction: { emoji?: string; mid?: string };  // mid: the message it goes on, else the last one; no emoji takes it off
  ready: { model?: string; orchestrator?: boolean; incognito?: boolean; mode?: Mode; plan?: boolean; repo?: { site: string; sure: boolean } | null };
  reply: { text: string };
  repo_hints: { dirtyCount?: number };
  /** The chat; with "run" also what its run said so far, each event as it came and when, and the messages that wait. */
  restored: { messages?: OldMessage[]; chat?: ChatRecord; run?: (Msg & { at: number })[]; now?: number; queue?: Queued[]; paused?: boolean };
  asked: { text: string; images: string[]; mid: string; at: number; steered?: boolean };
  rewound: { messages?: OldMessage[]; text?: string; images?: string[]; note?: string; chat?: ChatRecord };
  run_init: object;
  run_start: { kind?: string; title?: string; model?: string };
  say: { text: string };
  sessions: { sessions?: PastChat[]; current?: PastChat | null };
  settings: { msg: HostMsg };
  split_closed: object;
  ssh_activity: { seq?: number; active?: SshRun[] };
  ssh_job_end: object;
  ssh_prompt: { id: string; kind: string; host?: string; user?: string; address?: string; command?: string; fingerprints?: string[] };
  starters: { items?: Starter[]; hidden?: string[]; pinned?: string[] };
  starters_menu_request: object;
  stats: { stats?: Stats };
  /** Words typed in the chat answered this card. text: what they said to a question. */
  card_answered: { id: string; state: "accepted" | "rejected" | "replied"; text?: string };
  /** Nobody answered this card, and Hands-off went on. */
  skipped: { id: string };
  steered: { ids?: number[] };
  think: { text?: string };
  chats_act: { act: string; id: string };
  chats_shown: { on: boolean };
  keyboard: { late?: boolean };
  sides: { split: boolean; swapped: boolean };
  touched: { path: string };
  tool_end: { name?: string; status?: string; detail?: string };
  tool_output: { text?: string };
  tool_start: { name?: string; detail?: string };
  usage: { prompt_tokens?: number; context?: number };
  worker_reply: { job?: number | string; text?: string };
  worktree: { branch?: string; base?: string };
  hands_off_added: { items?: HandsOffFolder[]; refused?: string[] };
  hands_off_menu: { items?: HandsOffFolder[]; home?: string };
}

// Fails to compile when a payload above has no name in events.json.
type Unlisted = Exclude<keyof Shapes, Name>;
export const listed: [Unlisted] extends [never] ? true : Unlisted = true;

export type Ev<N extends keyof Shapes> = { type: N } & Shapes[N];
export type Msg = { [N in keyof Shapes]: Ev<N> }[keyof Shapes];

/** What a worker's transcript is built from. "at" is when it happened, in ms. */
type JobEventName = "think" | "say" | "tool_start" | "tool_end" | "tool_output" | "info" | "checklist" | "plan" | "run_start" | "worktree" | "checkpoint" | "reply" | "end";
export type JobEvent = { [N in JobEventName]: Ev<N> & { at?: number } }[JobEventName];
