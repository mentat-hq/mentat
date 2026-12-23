// What the Settings page and the extension (settings/panel.js) say to each other.
export interface Option { value: string; about?: string; label?: string }
export interface Engine { known?: boolean; running?: boolean; loaded?: string[] }

/** One row, as settings/panel.js state() sends it. */
export interface Spec {
  key: string;
  label: string;
  control: string;
  card?: string;
  description?: string;
  value?: unknown;
  defaultValue?: unknown;
  userSet?: boolean;
  workspaceSet?: boolean;
  reload?: boolean;
  options?: Option[];
  placeholder?: string;
  suggest?: string;
  fixed?: string[];
  mono?: boolean;
  preview?: string;
  action?: string;
  button?: string;
  icon?: string;
  danger?: boolean;
  ollama?: Engine;
  model?: string;
  agentVersion?: string;
  locked?: boolean;
}
export interface State { type: "state"; sections: { id: string; title: string; rows: Spec[] }[]; hasWorkspace: boolean; models?: string[] }

export interface Pr { number: number; title: string; branch?: string; updated?: string; draft?: boolean }
export interface Running { pr?: number; head?: string; sha?: string; title?: string; label?: string; status?: string }
export interface PrList { error?: string; offline?: boolean; prs?: Pr[]; current?: Running; dev?: boolean }

export type HostMsg = State
  | { type: "mode"; mode?: string }
  | { type: "models"; models?: string[] }
  | { type: "saved"; key: string; reload?: boolean }
  | { type: "focus"; key: string }
  | ({ type: "prs" } & PrList)
  | { type: "pr_done"; ref: string; error?: string; current?: Running };

export type PageMsg =
  | { type: "ready" }
  | { type: "set"; key: string; value: unknown; reload: boolean }
  | { type: "reset"; key: string; scope: "user" | "workspace" }
  | { type: "action"; action: string }
  | { type: "source"; source: string; on: boolean }
  | { type: "pr_list" }
  | { type: "pr_try"; ref: string }
  | { type: "reload_window" }
  | { type: "open_json"; scope: "user" | "workspace" };

/** How the page reaches its host: the Settings tab's VS Code today, the chat panel when it shows Settings itself. */
export interface Host { post(m: PageMsg): void; savedTab(): string | undefined; saveTab(tab: string): void }
export let host: Host = { post() {}, savedTab: () => undefined, saveTab() {} };
export const connect = (h: Host): void => { host = h; };
export const send = (m: PageMsg): void => host.post(m);
