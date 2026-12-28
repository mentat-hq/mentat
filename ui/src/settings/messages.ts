// What the Settings page and the extension (settings/panel.js) say to each other.
export interface Option { value: string; about?: string }
export interface Engine { known?: boolean; running?: boolean; loaded?: string[] }

export interface Site { site: string; remote: boolean }
/** The agent's answer (sites.py). `sandbox`: why there is none, or "". `open`: for how many more seconds a site can be added. `refused` and `id` are of the change it answers. */
export interface Sites { project: Site[]; every: Site[]; sandbox: string; open: number; refused: { site: string; why: string }[]; id: string | null }
const isSites = (v: unknown): v is Sites => typeof v === "object" && v !== null && "sandbox" in v;
/** Of its three rows. Undefined until the agent has answered. */
export const sitesOf = (spec?: Spec): Sites | undefined => (isSites(spec?.value) ? spec.value : undefined);

/** One row, as settings/panel.js state() sends it. */
export interface Spec {
  key: string;
  label: string;
  control: string;
  card?: string;
  part?: string;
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
  back?: string;  // the release before this one
  notes?: string;  // the web page about this one
}
export interface State { type: "state"; sections: { id: string; title: string; rows: Spec[] }[]; models?: string[] }

export interface Pr { number: number; title: string; branch?: string; updated?: string; draft?: boolean }
export interface Running { pr?: number; head?: string; sha?: string; title?: string; label?: string; status?: string }
export interface PrList { error?: string; offline?: boolean; prs?: Pr[]; current?: Running; busy?: string }

export type HostMsg = State
  | { type: "models"; models?: string[] }
  | { type: "saved"; key: string; reload?: boolean }
  | { type: "focus"; key: string }
  | ({ type: "prs" } & PrList)
  | { type: "pr_done"; ref?: string; error?: string; current?: Running; busy?: string };

export type PageMsg =
  | { type: "ready" }
  | { type: "set"; key: string; value: unknown; reload: boolean }
  | { type: "reset"; key: string; scope: "user" | "workspace" }
  | { type: "action"; action: string }
  | { type: "sites"; act: "add" | "remove"; names: string[]; every: boolean; id: string }
  | { type: "sites"; act: "allow"; on: boolean; id: string }
  | { type: "pr_list" }
  | { type: "pr_try"; ref: string }
  | { type: "pr_stop" }
  | { type: "reload_window" };

/** How the page reaches the extension: through the panel that shows it (panel/views/Settings.tsx). */
export interface Host { post(m: PageMsg): void; savedTab(): string | undefined; saveTab(tab: string): void }
export let host: Host = { post() {}, savedTab: () => undefined, saveTab() {} };
export const connect = (h: Host): void => { host = h; };
export const send = (m: PageMsg): void => host.post(m);
