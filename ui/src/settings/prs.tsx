// Try a PR (App, its second part): a git graph. main is the trunk at the bottom; each open PR with green CI has its own
// lane that branches off main and points back with a dashed merge arrow. The one whose window is open has a filled head
// node, and a stop icon beside the card's refresh icon ends it, or an install. The list loads when the part shows.
import { createMemo, createStore, flush, For, Show } from "solid-js";
import { type PrList, type Running, send, type Spec } from "./messages";
import { Check, Icon } from "./icons";
import { tf } from "./store";

const low = matchMedia("(max-height: 599px)");
const max = () => (low.matches ? 3 : 6);  // more pull requests would make the tab scroll (rule: Settings never scrolls)
interface Item {
  ref: string; label: string; on: boolean;
  num?: string; age?: string; draft?: boolean; update?: boolean; main?: boolean; stale?: string;
}
const [g, set] = createStore<{
  runs: boolean;                   // the tried one, also when the list is unknown
  view: "" | "loading" | "error" | "list"; items: Item[]; total: number; shown: number; error: string; offline: boolean; spin: boolean;
  waiting?: boolean;               // aria-busy; not there before the first load
  busy: string; clock: string;     // the PR being installed, and for how long
  hot: string;                     // its lane, which stays lit after a failure until the list loads again
  failed: Record<string, string>;  // why an install failed, by PR
}>({ runs: false, view: "", items: [], total: 0, shown: 0, error: "", offline: false, spin: false, busy: "", clock: "0:00", hot: "", failed: {} });

let last: PrList | null = null, loadedAt = 0, timer: number | undefined;

const ago = (iso: string): string => {
  const sec = (Date.now() - Date.parse(iso)) / 1000;
  if (!(sec >= 0)) return "";
  return sec < 3600 ? Math.max(1, Math.round(sec / 60)) + "m" : sec < 86400 ? Math.round(sec / 3600) + "h" : Math.round(sec / 86400) + "d";
};
const lastLine = (e: string): string => (e.split("\n").pop() || "").slice(0, 60);

export function load(): void {
  if (g.busy || g.spin) return;
  loadedAt = Date.now();
  set((d) => { d.spin = true; d.waiting = true; if (!last) d.view = "loading"; });
  flush();
  send({ type: "pr_list" });
}

/** On tab show: load once, then again only when a minute old (a stale list is refused at install anyway). */
export function shown(): void { if (!g.busy && Date.now() - loadedAt > 60000) load(); }

/** What runs and what is being installed: every answer says both. */
function follow(m: PrList): void {
  if ((m.busy || "") !== g.busy) {
    clearInterval(timer);
    if (m.busy) begin(m.busy); else set((d) => { d.busy = ""; });
  }
  set((d) => { d.runs = Boolean(m.current?.sha); d.waiting = Boolean(m.busy); });
  flush();
}

export function fill(m: PrList): void {
  follow(m);
  if (m.error) {
    last = null;
    const { error, offline } = m;
    set((d) => { d.spin = false; d.view = "error"; d.error = String(error); d.offline = Boolean(offline); });
    flush();
    return;
  }
  last = m;
  const cur = m.current || {}, all = m.prs || [];
  // The PR that runs may be merged, closed or no longer green: keep it in view, marked, not installable.
  const gone = Boolean(cur.pr) && !all.some((p) => p.number === cur.pr);
  const shown = all.slice(0, gone ? max() - 1 : max());
  const items: Item[] = shown.map((p) => ({
    ref: String(p.number), num: "#" + p.number, label: p.title, age: p.updated ? ago(p.updated) : "",
    draft: Boolean(p.draft), on: cur.pr === p.number, update: Boolean(cur.pr === p.number && cur.head && cur.sha && cur.head !== cur.sha),
  }));
  if (gone) items.push({ ref: String(cur.pr), num: "#" + cur.pr, label: cur.title || cur.label || "", age: "", on: true, stale: cur.status || "open" });
  items.push({ ref: "main", main: true, label: "main", on: cur.label === "main" });
  set((d) => { d.spin = false; d.view = "list"; d.items = items; d.total = all.length; d.shown = shown.length; d.failed = {}; d.hot = d.busy; });
  flush();
}

/** Its row shows a clock until `done`. */
function begin(ref: string): void {
  const t0 = Date.now();
  set((d) => { d.busy = d.hot = ref; d.clock = "0:00"; d.waiting = true; delete d.failed[ref]; });
  flush();
  timer = window.setInterval(() => {
    const sec = Math.round((Date.now() - t0) / 1000);
    set((d) => { d.clock = Math.floor(sec / 60) + ":" + String(sec % 60).padStart(2, "0"); });
  }, 1000);
}

function install(it: Item): void {
  if (g.busy || it.stale) return;
  begin(it.ref);
  send({ type: "pr_try", ref: it.ref });
}

/** An install ended, or the tried one did. The one from before may be gone too, also when this one failed. */
export function done(m: { ref?: string; error?: string; current?: Running; busy?: string }): void {
  const { ref, error } = m;
  if (last) fill({ ...last, busy: m.busy, current: m.current }); else follow(m);
  if (error && ref) set((d) => { d.failed[ref] = lastLine(String(error)); d.hot = ref; });
  flush();
}

export const Stop = () => <Show when={g.busy || g.runs}><button class="bar-btn mini pr-stop" data-tip="Stop the tried one" aria-label="Stop the tried one" onClick={() => send({ type: "pr_stop" })}><Icon name="stop" /></button></Show>;
export const Refresh = () => <button class={["bar-btn mini pr-refresh", { spin: g.spin }]} data-tip="Refresh PRs" aria-label="Refresh PRs" disabled={Boolean(g.busy) || g.spin} onClick={() => load()}><Icon name="reset" /></button>;

const Note = (p: { text: string; tip?: string; danger?: boolean }) => <span class={["pr-note", { danger: Boolean(p.danger) }]} role="status" data-tip={p.tip}>{p.text}</span>;
const Tag = (p: { text: string; tip: string; cls?: string }) => <span class={["pr-tag", p.cls]} data-tip={p.tip}>{p.text}</span>;

function Tags(p: { it: Item }) {
  const failed = () => g.failed[p.it.ref];
  return <Show when={!p.it.stale} fallback={<Tag text={p.it.stale === "open" ? "CI not green" : p.it.stale || ""} tip="No longer on the list" cls="warn" />}>
    <Show when={g.busy !== p.it.ref} fallback={<><Tag text={g.clock} tip="Installing" cls="clock" /><span class="pr-prog" /></>}>
      <Show when={failed() === undefined} fallback={<Tag text="Failed" tip={failed() || ""} cls="danger" />}>
        <Show when={p.it.update} fallback={<Show when={p.it.on}><Tag text="running" tip="Runs in its own window" /></Show>}>
          <Tag text="update" tip="New commits since you installed" />
        </Show>
      </Show>
    </Show>
  </Show>;
}

const Opt = (p: { it: Item }) => <button class={["pr-opt", { on: p.it.on, main: Boolean(p.it.main), stale: Boolean(p.it.stale), installing: g.busy === p.it.ref }]}
  role="option" aria-selected={tf(p.it.on)} aria-disabled={p.it.stale || (g.busy && g.busy !== p.it.ref) ? "true" : undefined} data-ref={p.it.ref} onClick={() => install(p.it)}>
  <Show when={p.it.main} fallback={<span class="pr-num">{p.it.num}</span>}><span class="pr-num pr-ico"><Icon name="home" /></span></Show>
  <span class="pr-title" data-tip={p.it.main ? undefined : p.it.label}>{p.it.label}</span>
  <Tags it={p.it} />
  <Show when={!p.it.main && !p.it.stale}><span class="pr-ci" data-tip="CI green"><Check /></span></Show>
  <Show when={p.it.age}><span class="pr-age">{p.it.age}</span></Show>
</button>;

// Lanes: row height H, trunk at X0, one lane per PR; the top row takes the outermost lane.
const H = 40, X0 = 14;
const lane = (n: number) => Math.min(24, 72 / Math.max(1, n - 1));  // the drawing takes at most the width of three lanes, so titles keep theirs at 300 px

function Lane(p: { it: Item; i: number; n: number }) {
  const at = createMemo(() => {
    const x = X0 + lane(p.n) * (p.n - 1 - p.i), y = p.i * H + H / 2, my = y - 12, mainY = (p.n - 1) * H + H / 2, busy = g.hot === p.it.ref;
    const hot = p.it.on || busy;
    return { x, y, my, mainY, busy, hot, cls: "lane" + (hot ? " hot" : "") + (p.it.draft || p.it.stale ? " draft" : "") };
  });
  return <>
    <path class={at().cls} d={`M${X0} ${at().mainY}H${at().x - 8}Q${at().x} ${at().mainY} ${at().x} ${at().mainY - 8}V${at().y}`} />
    <Show when={!p.it.stale}>
      <path class={at().cls + " merge"} d={`M${at().x} ${at().y - 5}V${at().my + 6}Q${at().x} ${at().my} ${at().x - Math.min(6, at().x - X0 - 9)} ${at().my}H${X0 + 9}`} />
      <path class={at().cls + " head-arrow"} d={`M${X0 + 13} ${at().my - 3.5}L${X0 + 8} ${at().my}L${X0 + 13} ${at().my + 3.5}`} />
      <circle class="trunk-node" cx={X0} cy={at().my} r="3.5" />
    </Show>
    <Show when={!at().busy} fallback={<circle class="node installing" cx={at().x} cy={at().y} r="5.5" />}>
      <circle class={["node", { on: p.it.on, hot: at().hot }]} cx={at().x} cy={at().y} r="4.5" />
      <Show when={p.it.on}><circle class="halo" cx={at().x} cy={at().y} r="7.5" /></Show>
    </Show>
  </>;
}

function Graph() {
  const n = () => g.items.length, mainY = () => (n() - 1) * H + H / 2;
  return <svg class="graph" width={X0 + lane(n()) * (n() - 1) + 12} height={n() * H} aria-hidden="true">
    <path class="trunk" d={`M${X0} ${mainY() + 12}V5`} />
    <path class="trunk" d={`M${X0 - 4} 10 L${X0} 3 L${X0 + 4} 10`} />
    <For each={g.items} keyed={(it) => it.ref}>{(it, i) => <Show when={!it().main}><Lane it={it()} i={i()} n={n()} /></Show>}</For>
    <circle class={["node base", { on: Boolean(g.items[n() - 1]?.on) }]} cx={X0} cy={mainY()} r="5" />
  </svg>;
}

function onKey(e: KeyboardEvent & { currentTarget: HTMLElement }): void {
  const items = Array.from(e.currentTarget.querySelectorAll<HTMLElement>(".pr-opt"));
  const at = items.findIndex((o) => o === document.activeElement);
  const to = e.key === "ArrowDown" ? items[at + 1] : e.key === "ArrowUp" && at > 0 ? items[at - 1] : undefined;
  if (to) { e.preventDefault(); to.focus(); }
}

low.addEventListener("change", () => { if (last && !g.busy) fill(last); });

// The note stands above the list, which grows when it has loaded.
export const Prs = (p: { spec: Spec }) => <><p class="pr-about">{p.spec.description}</p><div class="pr-graph">
  <Show when={g.view === "list"}><Graph /></Show>
  <div class={["pr-list", { busy: Boolean(g.busy) }]} id="prList" role="listbox" aria-label="Pull requests" aria-busy={g.waiting === undefined ? undefined : tf(g.waiting)}
    style={{ "padding-left": g.view === "list" ? X0 + lane(g.items.length) * (g.items.length - 1) + 18 + "px" : undefined }} onKeyDown={onKey}>
    <Show when={g.view === "loading"}><Note text="Loading PRs" /></Show>
    <Show when={g.view === "error"}>
      <Show when={!g.offline} fallback={<Note text="Unavailable: offline mode is on" tip="Run mentat offline off first" />}>
        <Note text="Couldn't list PRs" tip={lastLine(g.error)} danger />
        <button class="pr-retry" aria-label="Try again" data-tip="Try again" onClick={() => load()}><Icon name="reset" /></button>
      </Show>
    </Show>
    <Show when={g.view === "list"}>
      <For each={g.items} keyed={(it) => it.ref}>{(it) => <Opt it={it()} />}</For>
      <Show when={g.total > g.shown}><Note text={"+" + (g.total - g.shown) + " more"} tip={"Newest " + g.shown + " shown"} /></Show>
      <Show when={!g.total}><Note text="No open PRs with green CI" /></Show>
    </Show>
  </div>
</div></>;
