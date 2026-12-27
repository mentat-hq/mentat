// SSH hosts (~/.ssh/config): live connections and each host's rule (looks run / read-only / asks). A tab beside the Overview.
import { createSignal, flush, For, Show } from "solid-js";
import type { JSX } from "@solidjs/web";
import type { Ev, SshHost, SshRun } from "../events";
import { post } from "../host";
import { ovIsOpen } from "./Overview";
import { Icon } from "./OvParts";
import type { IconName } from "./OvParts";

export interface HostRow extends SshHost { runs: SshRun[] }

const HOST_MODES: readonly { mode: string; tip: string; ico: IconName }[] = [
  { mode: "normal", tip: "Looks run, changes ask", ico: "on" },
  { mode: "read-only", tip: "Read-only: changes refused", ico: "look" },
  { mode: "ask", tip: "Asks for everything", ico: "ask" },
];
const LOGIN_ASK_MS = 3000, LOGIN_ASKS = 20;

const [hosts, setHosts] = createSignal<SshHost[]>([]);
/** What mentat runs on the hosts right now: commands, and tmux jobs until they end. */
const [runs, setRuns] = createSignal<SshRun[]>([]);
export const [hostError, setError] = createSignal("");
let sshSeq = -1;  // newest activity list seen (events race)

/** The hosts mentat runs something on right now. */
export const busyHosts = (): string[] => [...new Set(runs().map((a) => a.host))];
/** Without hosts there is no Hosts tab. */
export const hasHosts = (): boolean => hosts().length > 0 || !!hostError();
/** The row of a busy host shows its run in spice. */
export const hostRows = (): HostRow[] => hosts().map((h) => ({ ...h, runs: runs().filter((a) => a.host === h.alias) }));

export const askHosts = (): void => post({ type: "hosts" });
export function onHosts(ev: Ev<"hosts">): void {
  const list = ev.hosts ?? [], seq = ev.activitySeq;
  setHosts(list);
  setError(ev.error || "");
  if (ev.hosts && (seq === undefined || seq >= sshSeq)) {
    setRuns(list.flatMap((h) => (h.active ?? []).map((a) => ({ ...a, host: h.alias }))));
    sshSeq = seq ?? sshSeq;
  }
  flush();
}
export function onSshActivity(ev: Ev<"ssh_activity">): void {
  if (ev.seq !== undefined) { if (ev.seq < sshSeq) return; sshSeq = ev.seq; }
  setRuns(ev.active ?? []);
  flush();
}

// The terminal logs in on its own, and nobody says when: ask every 3 s, for up to a minute, until the host is connected.
let loginTimer = 0;
function awaitLogin(alias: string): void {
  let left = LOGIN_ASKS;
  clearInterval(loginTimer);
  loginTimer = window.setInterval(() => {
    const h = hosts().find((x) => x.alias === alias);
    if (!left-- || !h || h.connected || !ovIsOpen()) clearInterval(loginTimer);
    else askHosts();
  }, LOGIN_ASK_MS);
}
function setRule(alias: string, mode: string): void {
  setHosts((list) => list.map((h) => (h.alias === alias ? { ...h, mode } : h)));  // the choice shows at once; the agent's answer confirms it
  flush();
  post({ type: "host_rule", alias, mode });
}

const port = (h: SshHost): string => (h.port && h.port !== 22 ? ":" + h.port : "");

function HostLine(p: { host: HostRow }): JSX.Element {
  const run = () => p.host.runs[0];
  return <li class={{ live: !!p.host.connected, busy: !!run() }} data-alias={p.host.alias} data-run={run()?.id}>
    <span class="hd" data-tip={run() ? "Running now" : p.host.connected ? "Connected" : "Not connected"} />
    <span class="n">{p.host.alias}</span>
    <Show when={run()} fallback={<span class="w" data-tip={(p.host.user ? p.host.user + "@" : "") + p.host.hostname + port(p.host)}>{p.host.hostname + port(p.host)}</span>}>
      {(r) => <span class="w run" data-tip={(r().kind === "job" ? "tmux job: " : "Running: ") + r().what}>
        <Show when={r().kind === "job"}><Icon name="job" /></Show><span class="wt">{"$ " + r().what + (p.host.runs.length > 1 ? " +" + (p.host.runs.length - 1) : "")}</span></span>}
    </Show>
    <button class="ht" data-tip="Copy ssh command" aria-label={"Copy the ssh command for " + p.host.alias}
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

export function mountHosts(): void { askHosts(); }
