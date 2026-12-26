// Worker transcript. The chat panel keeps every worker event on its job and shows this view inside itself: a drill-down
// page with a back button in a narrow sidebar, a second column beside the chat when the view is wide (panel.css @media).
// The same view fills an editor tab ("Open in editor", page.ts).
import { createEffect, createMemo, createStore, flush, For, Match, Show, Switch } from "solid-js";
import { render } from "@solidjs/web";
import type { JSX } from "@solidjs/web";
import { LEFT } from "../shared/chat/icons";
import { Composer, fmtElapsed, LineIcon, Live, ModelIcon, playFrom, Rail, Ring, scroller, turnDue, WORK_TURN } from "../shared/chat";
import type { ComposerHandle, Turns } from "../shared/chat";
import { textClick } from "../shared/textclick";
import type { TextMsg } from "../shared/textclick";
import { apply, curRow, emptyLog } from "./model";
import type { WorkerEvent, WorkerJob, WorkerLog, WorkerMeta, WorkerStep } from "./model";
import { Transcript } from "./Transcript";

export interface WorkerOptions {
  /** An editor tab: it names the tab, and gets no progress events, only the job itself. */
  standalone?: boolean;
  post?: (m: { type: "worker_reply"; job: number; text: string } | TextMsg) => void;
  onBack?: () => void;
  onPopOut?: (job: number) => void;
  /** The live line was pressed while the worker waits for an answer. */
  onNeeds?: () => void;
}
export interface WorkerState {
  job: number; title: string; status: string; check: string[]; model: string; groups: string[];
  live: string; steps: string[]; says: string[]; runs: string[]; canReply: boolean;
}
export interface WorkerView {
  load(job: WorkerJob): void;
  event(id: number, meta: WorkerMeta | null, ev: WorkerEvent | null): void;
  state(): WorkerState;
  reply(text: string): void;
  /** Is the person using this view right now? */
  reading(): boolean;
  live(line: { act: string; detail: string } | null): void;
  /** What the live line's logo plays, told by the chat panel. An editor tab keeps its own time. */
  play(next: string): void;
  sync(): void;
  focus(): void;
  readonly job: number;
  stop(): void;
}

interface Store {
  meta: WorkerMeta | null;
  log: WorkerLog;
  /** Nothing has happened yet. */
  empty: boolean;
  live: { on: boolean; act: string; detail: string | undefined; time: string; play: string };
  /** How many jobs this view has shown: a new one starts its steps at the current one again. */
  loads: number;
}

const STEPS_SHOWN = 6;    // a longer list keeps this height and follows the current step
const TOUCH_MS = 4000;

const isOpen = (m: WorkerMeta | null): boolean => !!m && (m.status === "working" || m.status === "needs");
const since = (t: number): string => fmtElapsed(Math.max(0, Math.round((Date.now() - t) / 1000)));
const plain = (e: Element): string => (e.textContent || "").replace(/\s+/g, " ").trim();

const StepIcon = (p: { state: string }): JSX.Element =>
  <Switch fallback={<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="8" r="6.2" stroke-dasharray="1.6 2.3" /></svg>}>
    <Match when={p.state === "done"}><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="8" r="6.2" /><path d="m5.4 8.2 1.8 1.8 3.4-3.7" /></svg></Match>
    <Match when={p.state === "cur"}><LineIcon d="M8 1.8a6.2 6.2 0 1 1-6.2 6.2" w={1.6} /></Match>
    <Match when={p.state === "skip"}><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="8" r="6.2" /><path d="M5.5 8h5" /></svg></Match>
    <Match when={p.state === "stopped"}><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="4.5" y="4.5" width="7" height="7" rx="1.2" fill="currentColor" /></svg></Match>
  </Switch>;

/** The list keeps the current step in sight, and its spinner on the page's clock, so it never restarts (issue 529). */
function followSteps(list: HTMLElement, steps: readonly WorkerStep[]): void {
  list.scrollTop = 0;
  const at = steps.findIndex((s) => s.state === "cur" || s.state === "stopped" || s.state === "todo");
  const row = list.children[at < 0 ? steps.length - 1 : at], first = list.children[0];
  if (steps.length > STEPS_SHOWN && row instanceof HTMLElement && first instanceof HTMLElement)
    list.scrollTop = row.offsetTop - first.offsetTop - row.offsetHeight * (STEPS_SHOWN - 2);
  for (const a of list.getAnimations({ subtree: true })) if (a instanceof CSSAnimation && a.animationName === "wp-spin") a.startTime = 0;
}

function Steps(p: { steps: WorkerStep[]; loads: number }): JSX.Element {
  let list: HTMLElement | undefined;
  createEffect(() => ({ loads: p.loads, steps: p.steps.map((s) => ({ text: s.text, state: s.state })) }), ({ steps }) => { if (list) followSteps(list, steps); });
  return <section class="wk-check" aria-label="Steps" ref={(el) => { list = el; }}>
    <For each={p.steps} keyed={false}>{(s) => <div class={["ck", s().state]} data-tip={s().text}><StepIcon state={s().state} /><span>{s().text}</span></div>}</For>
  </section>;
}

function Model(p: { name: string }): JSX.Element {
  return <div class="wk-model"><Show when={p.name}>
    <ModelIcon name={p.name} /><span data-tip={p.name}>{p.name.split("/").pop()}</span>
  </Show></div>;
}

/** Where the chat has its mode switch and context ring. A worker has no mode of its own, so only the ring. */
function Strip(p: { on: boolean; pct: number }): JSX.Element {
  const label = () => Math.round(p.pct * 100) + "%";
  return <div class="mode-strip"><Show when={p.on}><span class="status-cluster">
    <span class={["ctx-usage", { warn: p.pct >= 0.7 && p.pct < 0.85, crit: p.pct >= 0.85 }]} role="img" aria-label={"Context: " + label()} data-tip={"Context: " + label()}><Ring pct={p.pct} /><span>{label()}</span></span>
  </span></Show></div>;
}

/** Draws the view into root. load(job) shows a job, event(id, meta, ev) adds one live event. */
export function mountWorker(root: HTMLElement, opts: WorkerOptions = {}): WorkerView {
  const [s, set] = createStore<Store>({ meta: null, log: emptyLog(), empty: false, live: { on: false, act: "Thinking", detail: undefined, time: "", play: "" }, loads: 0 });
  // Every change is drawn at once: the code after it reads and measures the page.
  function put(change: (d: Store) => void): void { set((d) => { change(d); }); flush(); }
  let logEl: HTMLElement | undefined, railEl: HTMLElement | undefined, composer: ComposerHandle | undefined;
  let jobId = 0;

  function View(): JSX.Element {
    const title = () => s.meta?.title || "", model = () => s.meta?.model || "";
    const pct = () => (s.meta?.ctx ? Math.min(1, s.meta.ctx.used / s.meta.ctx.total) : 0);
    // Only steps the worker set itself. The guessed phases say nothing the tool lines don't.
    const steps = createMemo((): WorkerStep[] => (!s.meta || s.meta.auto || !Array.isArray(s.meta.steps) ? [] : s.meta.steps.map((x) => ({ text: x.text, state: x.state }))),
      { equals: (a, b) => JSON.stringify(a) === JSON.stringify(b) });
    createEffect(() => ({ closed: !!s.meta && !isOpen(s.meta), needs: s.meta?.status === "needs", title: s.meta ? title() || "Worker" : "" }), (x) => {
      root.classList.toggle("closed", x.closed);
      root.classList.toggle("needs", x.needs);
      if (opts.standalone && x.title) document.title = x.title;
    });
    return <>
      <header class="wk-head">
        <Show when={opts.onBack}><button class="wk-back" data-tip="Back to the chat (Esc)" aria-label="Back to the chat" onClick={() => opts.onBack?.()}><LineIcon d={LEFT} w={1.4} /></button></Show>
        {/* An editor tab already says it, so the row stays blank there, like the chat's. */}
        <Show when={!opts.standalone}><span class="wk-title" data-tip={s.meta ? title() : undefined}>{s.meta ? title() || "Worker" : ""}</span></Show>
        <Show when={opts.onPopOut}><button class="wk-pop" data-tip="Open in an editor tab" aria-label="Open in an editor tab" onClick={() => opts.onPopOut?.(jobId)}>
          <LineIcon d="M9 2.5h4.5V7M13.5 2.5 8 8M6.5 3.5H3a.5.5 0 0 0-.5.5v9a.5.5 0 0 0 .5.5h9a.5.5 0 0 0 .5-.5V9.5" w={1.5} /></button></Show>
      </header>
      <div class="wk-body">
        <Show when={steps().length}><Steps steps={steps()} loads={s.loads} /></Show>
        <div class="wk-log" ref={(el) => { logEl = el; }} onClick={(e) => textClick(e, (m) => opts.post?.(m))}>
          {/* Last in the log whatever is added after it (order: 1) */}
          <div class="wk-live"><Live on={s.live.on} act={s.live.act} detail={s.live.detail} time={s.live.time} play={s.live.play}
            button={s.meta?.status === "needs" && !!opts.onNeeds} onClick={() => { if (s.meta?.status === "needs") opts.onNeeds?.(); }} /></div>
          {/* Drawn afresh for another job: its rows count from 1 again, and nothing selected or scrolled may carry over */}
          <Show when={s.meta?.id ?? "none"} keyed>{(_job) => <Transcript items={s.log.items} toggle={toggle} />}</Show>
          <Show when={s.empty}><div class="wk-empty">The worker is starting...</div></Show>
        </div>
        <Rail ref={(el) => { railEl = el; }} />
      </div>
      <Composer placeholder="Reply to worker" disabled={!!s.meta && !isOpen(s.meta)} cls={{ card: "wk-card", input: "wk-input", send: "wk-send" }}
        top={<Strip on={!!model()} pct={pct()} />}
        onSend={(text) => opts.post?.({ type: "worker_reply", job: jobId, text })} handle={(h) => { composer = h; }}>
        <Model name={model()} />
      </Composer>
    </>;
  }

  function toggle(id: number) {
    put((d) => { const g = d.log.items.find((x) => x.id === id); if (g?.kind === "group") g.open = !g.open; });
  }

  root.classList.add("wk");
  const dispose = render(() => <View />, root);
  flush();
  if (!logEl || !railEl || !composer) throw new Error("the worker view did not draw");
  const log = logEl, input = composer.input, sendText = composer.sendText;
  // Turns here are later runs and the person's replies.
  const chat = scroller(log, { rail: railEl, turns: ".wk-run, .msg.user" });

  root.addEventListener("keydown", (e) => { if (e.key === "Escape" && opts.onBack) { e.stopPropagation(); opts.onBack(); } });
  let touched = 0;
  for (const t of ["pointerdown", "wheel", "keydown"]) root.addEventListener(t, () => { touched = Date.now(); }, { passive: true });
  // Text typed or selected, scrolled up, a line's details open, or a touch in the last 4 s.
  function reading(): boolean {
    flush();
    const sel = window.getSelection();
    return Date.now() - touched < TOUCH_MS || !!log.querySelector(".wk-group.open") || !!input.value.trim() || log.scrollHeight - log.scrollTop - log.clientHeight > 40
      || (!!sel && !sel.isCollapsed && root.contains(sel.anchorNode));
  }

  // The same clock as the worker's line in the chat.
  function tick(d: Store): void {
    if (!d.meta || d.meta.end) return;
    if (d.meta.start) d.live.time = since(d.meta.start);
    const row = curRow(d.log);
    if (row && d.log.cur) row.time = since(d.log.cur.start);
  }
  const timer = setInterval(() => { if (root.isConnected && root.offsetParent !== null) { put(tick); workTurn(); } }, 1000);

  const turns: Turns = { last: 0, act: "" };
  let playTimer = 0;
  function play(next: string): void {
    clearTimeout(playTimer);
    if (next) playFrom(root.querySelector<SVGElement>(".wk-live .work-icon"));
    put((d) => { d.live.play = next; });
  }
  function workTurn(): void {
    if (!opts.standalone) return;
    const rest = !s.live.on || s.meta?.status === "needs", due = turnDue(turns, s.live.act, s.meta?.start || 0, !rest && !s.live.play);
    if (rest && s.live.play) play("");
    if (!due) return;
    play("work");
    playTimer = window.setTimeout(() => play(""), WORK_TURN);
  }

  function setLive(d: Store, line: { act: string; detail: string } | null): void {
    if (!line || !isOpen(d.meta)) { d.live.on = false; return; }
    d.live.act = line.act;
    d.live.detail = line.detail;
    tick(d);
    d.live.on = true;
  }
  function metaChanged(d: Store): void {
    const m = d.meta;
    if (!m) return;
    if (!isOpen(m)) d.live.on = false;
    // An editor tab gets no progress events, only the job itself.
    else if (opts.standalone) setLive(d, m.status === "needs" ? { act: "Needs you", detail: "in the chat" } : { act: m.now || "Working", detail: "" });
    tick(d);
  }

  function load(job: WorkerJob): void {
    const meta = job.meta || null, next = emptyLog();
    jobId = meta ? meta.id : 0;
    for (const ev of job.events || []) apply(next, ev, false, meta?.start);
    chat.auto = true;
    put((d) => {
      d.meta = meta;
      d.log = next;
      d.empty = !next.items.length;
      d.live.on = false;
      d.loads++;
      metaChanged(d);
    });
    chat.toLatestSoon();
    chat.syncSoon();
  }
  function event(id: number, meta: WorkerMeta | null, ev: WorkerEvent | null): void {
    if (id !== jobId) return;
    put((d) => {
      if (ev) { d.empty = false; apply(d.log, ev, true, d.meta?.start); }
      if (meta) { d.meta = meta; metaChanged(d); }
    });
    workTurn();
    chat.scroll();
    chat.syncSoon();
  }
  function state(): WorkerState {
    flush();
    const all = (selector: string) => Array.from(root.querySelectorAll(selector));
    const live = root.querySelector(".live-status.on");
    return { job: jobId, title: opts.standalone ? document.title : root.querySelector(".wk-title")?.textContent || "", status: s.meta ? s.meta.status : "",
      check: all(".ck").map((r) => r.className.replace("ck ", "") + ":" + r.textContent),
      model: root.querySelector(".wk-model")?.textContent || "", groups: all(".wk-group > button").map((r) => r.textContent || ""),
      live: live ? plain(live) : "", steps: all(".st").map(plain), says: all(".msg").map((r) => plain(r).slice(0, 200)),
      runs: all(".wk-run").map((r) => r.textContent || ""), canReply: !input.disabled };
  }
  return { load, event, state, reading,
    reply: (text) => { flush(); sendText(text); flush(); },
    // The live line, fed by the chat panel from the worker's progress events (the same text as the chat's own line),
    // so the view shows what the model is doing between steps instead of sitting still. null hides it.
    live: (line) => put((d) => setLive(d, line)),
    play, sync: () => { flush(); chat.sync(); }, focus: () => { flush(); input.focus(); },
    get job() { return jobId; },
    stop: () => { clearInterval(timer); clearTimeout(playTimer); dispose(); } };
}
