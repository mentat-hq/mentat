import { render } from "@solidjs/web";
import { createSignal, flush, For, Match, Show, Switch } from "solid-js";
import { Ring } from "../../shared/chat";
import { byId, watch } from "../../shared/dom";
import type { Stats } from "../events";
import { post } from "../host";
import { put, s } from "../store";
import { fitPop } from "./ModePop";

// The context ring, the usage popover and Stats for Nerds.

const ring = byId("ctxUsage"), pop = byId("usagePop");
const COMPACT_AT = 85;  // mirrors agent.py's auto-compact threshold

// Always shown (0% before the first turn), so the usage popover is reachable any time. A restored chat has only an
// estimate until the model reports real usage.
export function setRing(used: number, _estimated: boolean): void { put((x) => { x.ctxUsed = used; }); }
const estimated = () => s.ctxEstimate > 0;
const full = () => Math.min(1, Math.max(0, s.ctxUsed / s.ctxTotal));
const RingLabel = () => <><Ring pct={full()} /><span>{(estimated() ? "~" : "") + Math.round(full() * 100) + "%"}</span></>;
function ringTip(): string {
  const used = s.ctxUsed >= 1000 ? (s.ctxUsed / 1000).toFixed(1) + "k" : String(s.ctxUsed);
  return (estimated() ? "Context (estimated): ~" : "Context: ") + used + " / " + Math.round(s.ctxTotal / 1024) + "k (" + Math.round(full() * 100) + "%)";
}

// ---- the popover ----
interface UsageData { stats: Stats; used: number; total: number; rough: boolean }
type Shown = { kind: "usage"; d: UsageData } | { kind: "stats"; d: Stats };
const [shown, setShown] = createSignal<Shown | null>(null);
const usage = () => { const x = shown(); return x?.kind === "usage" ? x.d : undefined; };
const nerd = () => { const x = shown(); return x?.kind === "stats" ? x.d : undefined; };
let wanted = false;  // the ring was clicked: the next stats are for the usage popover

function setOpen(on: boolean): void {
  if (!on && pop.contains(document.activeElement)) ring.focus();
  pop.classList.toggle("open", on); ring.classList.toggle("open", on);
  ring.ariaExpanded = String(on);
}
export function closeUsage(): void { setOpen(false); }
export function onStats(x: Stats): void {
  const real = Number(x.prompt_tokens) || 0, rough = !(real > 0) && estimated();
  setShown(wanted ? { kind: "usage", d: { stats: x, used: rough ? s.ctxEstimate : real, total: Number(x.context) || s.ctxTotal, rough } } : { kind: "stats", d: x });
  flush();
  wanted = false;
  setOpen(true);
  fitPop(pop);
}

function tok(n: number): string { return n >= 1000 ? (n / 1000).toFixed(n >= 10000 ? 0 : 1) + "k" : String(n); }
const part = (n: number, of: number) => (of ? Math.min(100, Math.round((100 * n) / of)) : 0);
const level = (pct: number, warn: number, crit: number) => ({ warn: pct >= warn && pct < crit, crit: pct >= crit });
/** "4 minutes from now" as " · 4m". */
function left(until: string | undefined): string {
  const t = (until || "").replace(/ from now$/, "").replace(/^about an? /i, "1 ").replace(/ (second|minute|hour)s?$/, (_, x: string) => x.charAt(0));
  return /forever/i.test(t) ? " · kept" : t && !/stopping/i.test(t) ? " · " + t : "";
}
const Row = (p: { k: string; v: string; cls?: string }) => <div class={["up-row", p.cls]}><span class="k">{p.k}</span><span class="v">{p.v}</span></div>;

function Context(p: { d: UsageData }) {
  const pct = () => part(p.d.used, p.d.total), at = () => Number(p.d.stats.compact_at_pct) || COMPACT_AT;
  return <>
    <div class="up-row"><span class="k">Context<button class="up-ico" id="upCompact" data-tip="Summarize older messages" aria-label="Compact now"
      onClick={(e) => { e.stopPropagation(); closeUsage(); post({ type: "compact" }); }}><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 2.5 8 5.5 11 2.5M5 13.5 8 10.5 11 13.5M2.5 8h11" /></svg></button></span>
      <span class="v">{(p.d.rough ? "~" : "") + tok(p.d.used) + " / " + tok(p.d.total) + " · " + pct() + "%"}</span></div>
    <div class="up-bar"><div class={["fill", level(pct(), 70, at())]} style={{ width: pct() + "%" }} />
      <div class="tick" style={{ left: `calc(${at()}% - 1px)` }} data-tip={"Auto-compacts at " + at() + "% (" + tok((p.d.total * at()) / 100) + " tokens)"} /></div>
  </>;
}
function Vram(p: { v: NonNullable<Stats["vram"]> }) {
  const pct = () => part(p.v.used_mb, p.v.total_mb), gpu = () => (p.v.name || "").replace(/^NVIDIA (GeForce )?/, "");
  return <>
    <div class="up-row"><span class="k">VRAM<Show when={gpu()}>{" "}<span class="sub">{"· " + gpu()}</span></Show></span>
      <span class="v">{(p.v.used_mb / 1024).toFixed(1) + " / " + (p.v.total_mb / 1024).toFixed(1) + " GB · " + pct() + "%"}</span></div>
    <div class="up-bar"><div class={["fill", level(pct(), 75, 90)]} style={{ width: pct() + "%" }} /></div>
  </>;
}
function Loaded(p: { model: string; loaded: NonNullable<Stats["loaded"]> }) {
  const mine = () => p.loaded.find((m) => m.name === p.model);
  return <>
    <Row k={p.model} v={mine() ? mine()?.size + left(mine()?.until) : "loads on next message"} cls="up-model" />
    <For each={p.loaded.filter((m) => m.name !== p.model)}>{(m) => <Row k={m.name} v={m.size + left(m.until)} cls="up-model other" />}</For>
  </>;
}
const TopChats = (p: { total: number; chats: { title: string; tokens: number; current?: boolean }[] }) => <>
  <div class="up-sep" />
  <div class="up-row up-sec"><span>Chats using the most</span><span>{"share of ~" + tok(p.total) + " tokens"}</span></div>
  <For each={p.chats}>{(c) => <div class={["up-chat", { cur: !!c.current }]} data-tip={c.title + (c.current ? " (open now)" : "")}>
    <span class="dot" /><span class="t">{c.title}</span><span class="v">{tok(c.tokens) + " · " + Math.round((100 * c.tokens) / p.total) + "%"}</span></div>}</For>
</>;
const Usage = (p: { d: UsageData }) => <>
  <div class="up-head"><strong>Usage</strong><span class="up-acts"><button id="upDetails" data-tip="Stats for Nerds" aria-label="Stats for Nerds"
    onClick={(e) => { e.stopPropagation(); post({ type: "stats" }); }}><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M1.5 8.5h3l2-5 3 9 2-4h3" /></svg></button></span></div>
  <Show when={p.d.total}><Context d={p.d} /></Show>
  <Show when={p.d.stats.vram?.total_mb ? p.d.stats.vram : undefined}>{(x) => <Vram v={x()} />}</Show>
  <Show when={p.d.stats.model ? p.d.stats.loaded : undefined}>{(x) => <Loaded model={p.d.stats.model} loaded={x()} />}</Show>
  <Show when={p.d.stats.top_chats?.total && p.d.stats.top_chats.chats?.length}><TopChats total={p.d.stats.top_chats?.total ?? 1} chats={p.d.stats.top_chats?.chats ?? []} /></Show>
</>;

// ---- Stats for Nerds ----
const Cell = (p: { k: string; v: string }) => <><span class="stats-k">{p.k}</span><span class="stats-v">{p.v}</span></>;
/** The speed of the last turns as a line. */
function spark(history: number[] | undefined): string {
  const pts = (history ?? []).filter((x) => x > 0);
  if (pts.length < 2) return "";
  const low = Math.min(...pts), span = Math.max(1, Math.max(...pts) - low);
  return pts.map((y, i) => ((i / (pts.length - 1)) * 100).toFixed(1) + "," + (22 - ((y - low) / span) * 18).toFixed(1)).join(" ");
}
function Nerds(p: { d: Stats }) {
  const all = () => p.d.historic ?? {}, pct = () => Math.min(100, Math.max(0, Number(p.d.context_pct) || 0));
  const models = () => Object.entries(all().models ?? {}).filter(([n]) => !n.startsWith("fake:")).sort((a, b) => (b[1].turns || 0) - (a[1].turns || 0)).slice(0, 5);
  const most = () => Math.max(1, ...models().map(([, x]) => x.turns || 0));
  const saved = () => ((all().total_eval_tokens || 0) * 15) / 1e6 + ((all().turns || 0) * 4000 * 3) / 1e6;
  return <>
    <div class="up-head"><strong>Stats for Nerds</strong><span class="up-acts" style={{ "margin-left": "auto" }}><button id="closeStatsPop" data-tip="Close" onClick={closeUsage}>✕</button></span></div>
    <div class="stats-grid">
      <div class="stats-sec">Session</div>
      <Cell k="mentat" v={"v" + (p.d.ext_version || "0.1")} />
      <Cell k="Model" v={p.d.model + " (" + p.d.profile + " · " + p.d.mode + ")"} />
      <Cell k="Speed" v={(p.d.last_tok_s ? p.d.last_tok_s + " tok/s" : "—") + (p.d.last_prefill_s ? " · prefill " + p.d.last_prefill_s + "s" : "")} />
      <Show when={spark(p.d.tok_s_history)}>{(points) => <div class="stat-bar-wrap"><svg class="spark-svg" viewBox="0 0 100 26" preserveAspectRatio="none">
        <polyline fill="none" stroke="var(--m-teal)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" points={points()} /></svg></div>}</Show>
      <Cell k="Context" v={(p.d.prompt_tokens / 1000).toFixed(1) + "k / " + Math.round(p.d.context / 1000) + "k (" + pct() + "%)"} />
      <div class="stat-bar-wrap"><div class="stat-bar-track"><div class={["stat-bar-fill", level(pct(), 70, 85)]} style={{ width: pct() + "%" }} /></div></div>
      <Cell k="Activity" v={p.d.turns + " turns · " + p.d.tool_calls + " tools · " + p.d.files_edited + " edits"} />
      <Cell k="Output" v={p.d.total_eval_tokens + " tok"} />
      <Cell k="GPU" v={p.d.gpu || "idle"} />
      <div class="stats-sec">All-Time (local)</div>
      <Cell k="Totals" v={(all().turns || 0) + " turns · " + (all().tool_calls || 0) + " tools"} />
      <Cell k="Output" v={(all().total_eval_tokens || 0) + " tok"} />
      <Cell k="API saved" v={"$" + saved().toFixed(2) + " est. vs cloud API"} />
      <Cell k="Peak" v={all().peak_tok_s ? all().peak_tok_s + " tok/s" : "—"} />
      <Show when={models().length}><div class="stats-sec">Models Used</div>
        <For each={models()} keyed={([name]) => name}>{(x) => <div class="mb-row">
          <div class="mb-head"><span>{x()[0]}</span><span>{(x()[1].turns || 0) + " turns" + (x()[1].peak_tok_s ? " · " + x()[1].peak_tok_s + " tok/s" : "")}</span></div>
          <div class="stat-bar-track"><div class="stat-bar-fill" style={{ width: Math.max(6, Math.round((100 * (x()[1].turns || 0)) / most())) + "%" }} /></div>
        </div>}</For></Show>
    </div>
  </>;
}

export function mountUsage(): void {
  render(() => <RingLabel />, ring);
  watch(ringTip, (tip) => { ring.dataset.tip = tip + " — click for usage"; ring.ariaLabel = tip; });
  watch(full, (pct) => { ring.classList.toggle("warn", pct >= 0.7 && pct < 0.85); ring.classList.toggle("crit", pct >= 0.85); });
  render(() => <Switch><Match when={usage()}>{(d) => <Usage d={d()} />}</Match><Match when={nerd()}>{(d) => <Nerds d={d()} />}</Match></Switch>, pop);
  const press = (e: Event) => {
    e.stopPropagation();
    if (pop.classList.contains("open")) { closeUsage(); return; }
    wanted = true;
    post({ type: "stats" });
  };
  ring.onclick = press;
  ring.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); press(e); } };
  document.addEventListener("click", (e) => { if (!(e.target instanceof Node && pop.contains(e.target))) closeUsage(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeUsage(); });
}
