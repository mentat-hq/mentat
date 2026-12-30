// mentat Settings: draws the rows the host sends (settings/panel.js) and updates values
// in place, so a save or an outside settings.json edit never rebuilds or moves the layout.
import { createSignal, flush, For, Show } from "solid-js";
import { render } from "@solidjs/web";
import { CONTROLS } from "./controls";
import { connect, type Host, host, type HostMsg, send, sitesOf, type Spec } from "./messages";
import { Icon } from "./icons";
import * as prs from "./prs";
import { applyState, type Card, layout, s, type Section, set, setVisits, tf } from "./store";

const PR_ROW = "action:try_pr";
let root: HTMLElement;  // what the page lives in: it holds the bar and #sections
const piece = (id: string): HTMLElement => { const el = root.querySelector<HTMLElement>("#" + id); if (!el) throw new Error("no #" + id); return el; };

// ---- meta line: one small icon says where the value comes from; clicking it undoes that (issue 322) ----
const Meta = (p: { spec: Spec }) => <div class="meta">
  <Show when={p.spec.workspaceSet} fallback={<Show when={s.changed[p.spec.key]}>
    <button class="mini-ico" data-tip="Changed · reset to default" aria-label="Reset to default" onClick={() => send({ type: "reset", key: p.spec.key, scope: "user" })}><Icon name="reset" /></button>
  </Show>}>
    <button class="mini-ico ws" data-tip="Set for this workspace · clear" aria-label="Set for this workspace. Clear the workspace value"
      onClick={() => send({ type: "reset", key: p.spec.key, scope: "workspace" })}><Icon name="workspace" /></button>
  </Show>
  <Show when={p.spec.reload}><span class={["reload-note", { on: Boolean(s.needsReload[p.spec.key]) }]}>Applies after a reload<button class="mini" onClick={() => send({ type: "reload_window" })}>Reload window</button></span></Show>
</div>;

function status(spec: Spec): string {
  if (spec.control !== "service") return spec.description || "";
  const o = spec.ollama || {};
  return !o.known ? "" : !o.running ? "Not running" : "Running" + (o.loaded?.length ? " · " + o.loaded.join(", ") + " loaded" : "");
}

function Row(p: { spec: Spec }) {
  const is = (...kinds: string[]) => kinds.includes(p.spec.control);
  const wide = () => is("chips", "segmented", "sites");
  // One line per row: a fixed description is the label's tooltip; live status (Ollama, version) stays visible.
  const live = () => is("service", "version");
  const Control = () => <Show when={CONTROLS[p.spec.control] || CONTROLS.text} keyed>{(C) => <C spec={p.spec} />}</Show>;
  return <Show when={!is("prs")} fallback={<div class="row graph-row" id={"set-" + p.spec.key}><Control /></div>}>
    <div class={["row", { wide: wide() }]} id={"set-" + p.spec.key}>
      <div>
        <div class="label"><span data-tip={live() ? undefined : p.spec.description || undefined}>{p.spec.label}</span><Meta spec={p.spec} /></div>
        <Show when={is("service") || live() && status(p.spec)}><p class="desc" data-tip={status(p.spec) || undefined}>{status(p.spec)}</p></Show>
        <Show when={wide()}><Control /></Show>
      </div>
      <Show when={!wide()}><Control /></Show>
    </div>
  </Show>;
}

// What grows (commands, pull requests) comes last, so nothing is under it to move.
const grows = (key: string) => ["chips", "sites", "prs"].includes(s.rows[key]?.control || "");
const keysOf = (c: Card) => [...c.keys.filter((k) => !grows(k)), ...c.keys.filter(grows)];
const cardsOf = (sec: Section) => [...sec.cards.filter((c) => !c.keys.some(grows)), ...sec.cards.filter((c) => c.keys.some(grows))];

const noBox = () => sitesOf(s.rows["info:sandbox"])?.sandbox;

const CardBox = (p: { card: Card }) => <div class={["card", { "graph-card": p.card.graph }]}>
  <h2>{p.card.name}<Show when={p.card.graph}><span class="pr-btns"><prs.Refresh /><prs.Stop /></span></Show></h2>
  <Show when={p.card.keys.includes("info:sandbox")}><p class="about">{noBox() === undefined ? "" : noBox() ? "Commands can see all your files here. " : "Hides your other folders and apps from commands. "}In Hands-off, curl and wget ask before sending to a new site.</p></Show>
  <For each={keysOf(p.card)}>{(key) => <Show when={s.rows[key]}>{(spec) => <Row spec={spec()} />}</Show>}</For>
</div>;

// A section can have parts, one shown at a time: all of Security in one list runs past the box.
const [part, setPart] = createSignal("");
const partOf = (key?: string) => s.rows[key || ""]?.part || "";
const partsOf = (sec: Section) => [...new Set(sec.cards.map((c) => partOf(c.keys[0])))];
const now = (sec: Section) => (partsOf(sec).includes(part()) ? part() : partsOf(sec)[0]);  // a saved part can be of another version
const showPart = (name: string) => { setPart(name); flush(); host.saveTab(s.tab + "/" + name); listPrs(); };
const FIRST: Record<string, string> = { "sec-security": "Access", "sec-build": "mentat" };  // what the rows without a part are called
/** The list of pull requests asks GitHub, so only once it shows. */
function listPrs(): void { const sec = layout().find((x) => x.id === s.tab); if (sec && sectionOf(PR_ROW) === sec.id && now(sec) === partOf(PR_ROW)) prs.shown(); }
const Parts = (p: { sec: Section }) => <div class="seg parts" role="group" aria-label={"Parts of " + p.sec.title}>
  <For each={partsOf(p.sec)}>{(n) => <button aria-pressed={tf(now(p.sec) === n)} onClick={() => showPart(n)}>{n || FIRST[p.sec.id]}</button>}</For></div>;
const shown = (sec: Section) => (partsOf(sec).length > 1 ? cardsOf(sec).filter((c) => partOf(c.keys[0]) === now(sec)) : cardsOf(sec));

const Sections = () => <For each={layout()}>{(sec) =>
  <section class="section" id={sec.id} role="tabpanel" data-cards={String(sec.cards.length)} hidden={s.tab !== sec.id}>
    <Show when={partsOf(sec).length > 1}><Parts sec={sec} /></Show>
    <For each={shown(sec)}>{(card) => <CardBox card={card} />}</For>
  </section>}</For>;

const Tabs = () => <For each={layout()}>{(sec) =>
  <button class="tab" data-sec={sec.id} role="tab" aria-label={sec.title} aria-selected={tf(s.tab === sec.id)} tabindex={s.tab === sec.id ? "0" : "-1"} onClick={() => showTab(sec.id)}>
    <Icon name={sec.id.slice(4)} /><span>{sec.title}</span>
  </button>}</For>;

// Right end of the bar: Update and What's new, without a way through Build.
const BarBtn = (p: { id: string; icon: string; name: string; tip: string; onGo: () => void }) =>
  <button class="bar-btn" id={p.id} data-tip={p.tip} aria-label={p.tip} onClick={() => p.onGo()}><Icon name={p.icon} /><span>{p.name}</span></button>;
const BarEnd = () => <Show when={layout().length}>
  <BarBtn id="navUpdate" icon="download" name="Update" tip="Update mentat" onGo={() => send({ type: "action", action: "update" })} />
  <Show when={s.rows["info:version"]?.news}><BarBtn id="navNews" icon="gift" name="What's new" tip="What's new" onGo={() => send({ type: "action", action: "news" })} /></Show>
</Show>;

// Tabs: one section shows at a time and the last one is remembered, so a tab never scrolls (person, Dec 19).
function showTab(want: string): void {
  const [tab, sub] = want.replace("sec-access", "sec-security").split("/");  // Access was a section of its own
  const id = layout().find((sec) => sec.id === tab)?.id || "sec-agent";
  if (sub !== undefined) setPart(sub);
  set((d) => { d.tab = id; });
  flush();
  piece("setTitle").textContent = layout().find((sec) => sec.id === id)?.title || "";
  host.saveTab(id + "/" + part());
  listPrs();
}
const sectionOf = (key: string): string | undefined => layout().find((sec) => sec.cards.some((c) => c.keys.includes(key)))?.id;

function onTabKey(e: KeyboardEvent): void {
  const step = ["ArrowRight", "ArrowDown"].includes(e.key) ? 1 : ["ArrowLeft", "ArrowUp"].includes(e.key) ? -1 : 0, all = layout();
  if (!step || !all.length) return;
  e.preventDefault();
  const to = all[(all.findIndex((sec) => sec.id === s.tab) + step + all.length) % all.length];
  if (!to) return;
  showTab(to.id);
  root.querySelector<HTMLElement>(`#secNav [data-sec="${to.id}"]`)?.focus();
}

let statusTimer: number | undefined;
function flashStatus(t: string): void {
  const el = piece("status");
  el.textContent = t;
  el.classList.add("on");
  clearTimeout(statusTimer);
  statusTimer = window.setTimeout(() => el.classList.remove("on"), 1600);
}

function focusRow(want: string): void {
  // One row for each AI agent on this computer: "otherAgents" is the first of them.
  const key = s.rows[want] ? want : Object.keys(s.rows).find((k) => k.startsWith(want + ".")) ?? want,
    tab = sectionOf(key);
  if (!tab) return;
  showTab(partsOf(layout().find((sec) => sec.id === tab)!).length > 1 ? tab + "/" + partOf(key) : tab);
  const el = document.getElementById("set-" + key);
  if (!el) return;
  el.classList.add("flash");
  setTimeout(() => el.classList.remove("flash"), 900);
  if (key === PR_ROW) return;  // Try a PR from the chat menu: showing it loads the list
  (el.querySelector<HTMLElement>("input") || el.querySelector<HTMLElement>(".toggle, .seg button"))?.focus();
}

function onHost(m: HostMsg): void {
  switch (m.type) {
    case "state": if (applyState(m)) showTab(host.savedTab() || "sec-agent"); break;
    case "models": set((d) => { d.models = m.models || []; }); flush(); break;
    case "saved": flashStatus("Saved"); break;
    case "prs": if (sectionOf(PR_ROW)) prs.fill(m); break;
    case "pr_done": if (sectionOf(PR_ROW)) prs.done(m); break;
    case "focus": focusRow(m.key); break;
  }
}

/** The page opens (again): long lists are short once more, and an old list of pull requests loads anew. */
export function visit(): void {
  setVisits((n) => n + 1);
  flush();
  listPrs();
}
/** Draws Settings into `into`, panel.html's #settingsPage. Returns the function that takes the host's messages. */
export function mount(into: HTMLElement, h: Host): (m: HostMsg) => void {
  root = into;
  connect(h);
  render(() => <Tabs />, piece("secNav"));
  render(() => <Sections />, piece("sections"));
  render(() => <BarEnd />, piece("barEnd"));
  piece("secNav").addEventListener("keydown", onTabKey);
  return onHost;
}
