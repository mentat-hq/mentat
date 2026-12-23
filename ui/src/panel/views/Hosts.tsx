// SSH hosts (~/.ssh/config): live connections and each host's rule (looks run / read-only / asks). A section of the Overview.
import { For, Show } from "solid-js";
import type { JSX } from "@solidjs/web";
import { post } from "../host";
import { ovChanged, ovIsOpen } from "./Overview";
import { Icon } from "./OvParts";
import type { IconName } from "./OvParts";

/** What mentat runs on a host right now: a command, or a tmux job until it ends. */
export interface SshRun { id: string; host: string; what: string; kind?: string }
export interface Host { alias: string; hostname: string; user?: string; port?: number; connected?: boolean; mode?: string; active?: Omit<SshRun, "host">[] }
export interface HostRow extends Host { runs: SshRun[] }

const HOST_MODES: readonly { mode: string; tip: string; ico: IconName }[] = [
  { mode: "normal", tip: "Looks run, changes ask", ico: "on" },
  { mode: "read-only", tip: "Read-only: changes refused", ico: "look" },
  { mode: "ask", tip: "Asks for everything", ico: "ask" },
];
const LOGIN_ASK_MS = 3000, LOGIN_ASKS = 20;

let hostsList: Host[] = [], hostsErr = "", sshActive: SshRun[] = [];
let sshSeq = -1;  // newest activity list seen (events race)

/** The hosts mentat runs something on right now. */
export const busyHosts = (): string[] => [...new Set(sshActive.map((a) => a.host))];
export const hostError = (): string => hostsErr;
/** New rows every time, so a changed host is drawn. The row of a busy host shows its run in spice. */
export const hostRows = (): HostRow[] => hostsList.map((h) => ({ ...h, runs: sshActive.filter((a) => a.host === h.alias) }));

export const askHosts = (): void => post({ type: "hosts" });
export function onHosts(ev: { hosts?: Host[]; error?: string; activitySeq?: number }): void {
  hostsList = Array.isArray(ev.hosts) ? ev.hosts : [];
  hostsErr = String(ev.error || "");
  const fresh = typeof ev.activitySeq !== "number" || ev.activitySeq >= sshSeq;
  if (Array.isArray(ev.hosts) && fresh) {
    sshActive = hostsList.flatMap((h) => (h.active || []).map((a) => ({ ...a, host: h.alias })));
    if (typeof ev.activitySeq === "number") sshSeq = ev.activitySeq;
  }
  ovChanged();
}
export function onSshActivity(ev: { seq?: number; active?: SshRun[] }): void {
  if (typeof ev.seq === "number") { if (ev.seq < sshSeq) return; sshSeq = ev.seq; }
  sshActive = Array.isArray(ev.active) ? ev.active : [];
  ovChanged();
}

// The terminal logs in on its own, and nobody says when: ask every 3 s, for up to a minute, until the host is connected.
let loginTimer = 0;
function awaitLogin(alias: string): void {
  let left = LOGIN_ASKS;
  clearInterval(loginTimer);
  loginTimer = window.setInterval(() => {
    const h = hostsList.find((x) => x.alias === alias);
    if (!left-- || !h || h.connected || !ovIsOpen()) clearInterval(loginTimer);
    else askHosts();
  }, LOGIN_ASK_MS);
}
function setRule(alias: string, mode: string): void {
  const h = hostsList.find((x) => x.alias === alias);
  if (h) h.mode = mode;
  ovChanged();  // show the choice at once; the agent's answer confirms it
  post({ type: "host_rule", alias, mode });
}

const port = (h: Host): string => (h.port && h.port !== 22 ? ":" + h.port : "");

function HostLine(p: { host: HostRow }): JSX.Element {
  const run = () => p.host.runs[0];
  return <li class={{ live: !!p.host.connected, busy: !!run() }} data-alias={p.host.alias} data-run={run()?.id}>
    <span class="hd" data-tip={run() ? "Running now" : p.host.connected ? "Connected" : "Not connected"} />
    <span class="n">{p.host.alias}</span>
    <Show when={run()} fallback={<span class="w" data-tip={(p.host.user ? p.host.user + "@" : "") + p.host.hostname + port(p.host)}>{p.host.hostname + port(p.host)}</span>}>
      {(r) => <span class="w run" data-tip={(r().kind === "job" ? "tmux job: " : "Running: ") + r().what}>
        <Show when={r().kind === "job"}><Icon name="job" /></Show>{"$ " + r().what + (p.host.runs.length > 1 ? " +" + (p.host.runs.length - 1) : "")}</span>}
    </Show>
    <button class="ht" data-tip="Open terminal" aria-label={"Open terminal on " + p.host.alias}
      onClick={() => { const alias = p.host.alias; post({ type: "host_terminal", alias }); awaitLogin(alias); }}><Icon name="terminal" /></button>
    <span class="hm" role="radiogroup" aria-label={"Rule for " + p.host.alias}>
      <For each={HOST_MODES}>{(m) => <button role="radio" aria-checked={p.host.mode === m.mode ? "true" : "false"} class={{ on: p.host.mode === m.mode, ask: m.mode === "ask" }}
        data-mode={m.mode} data-tip={m.tip} aria-label={m.tip} onClick={() => setRule(p.host.alias, m.mode)}><Icon name={m.ico} /></button>}</For>
    </span>
    <Show when={run()} fallback={<button class="hx" data-tip="Disconnect" aria-label="Disconnect" onClick={() => post({ type: "host_disconnect", alias: p.host.alias })}><Icon name="x" /></button>}>
      {(r) => <button class="hx hs" data-tip="Stop it" aria-label="Stop" onClick={() => post({ type: "host_stop", id: r().id })}><Icon name="halt" /></button>}
    </Show>
  </li>;
}

export const Hosts = (p: { hosts: HostRow[]; error: string }): JSX.Element =>
  <div class="hosts">
    <ul><For each={p.hosts} keyed={(h) => h.alias}>{(h) => <HostLine host={h()} />}</For></ul>
    <Show when={p.error}><div class="err">{p.error}</div></Show>
  </div>;
