import { render } from "@solidjs/web";
import { For, Show } from "solid-js";
import { since } from "../chat";
import { post } from "../host";
import { isOpen, jobSteps, openSplit, stepsDone } from "../jobs";
import type { Job } from "../store";
import { jobOf, markEl, put, s } from "../store";

// The step popover: one element, positioned over the chat under the mark. Hover shows it, click pins it.
let pop: HTMLDivElement | undefined;
export const popEl = () => pop;

export function showPop(id: number, pinned: boolean): void {
  put((x) => { x.now = Date.now(); x.pop = { job: id, pinned }; });
  const mark = markEl.get(id);
  if (!pop || !mark?.isConnected) return;
  const r = mark.getBoundingClientRect(), w = Math.min(280, window.innerWidth - 16);
  pop.style.width = w + "px";
  pop.style.left = Math.max(8, Math.min(r.left - 12, window.innerWidth - w - 8)) + "px";
  const h = pop.offsetHeight;
  pop.style.top = (r.bottom + 4 + h > window.innerHeight - 8 ? Math.max(8, r.top - h - 4) : r.bottom + 4) + "px";
  steady();
}
export function hidePop(): void {
  if (!s.pop) return;
  if (pop?.contains(document.activeElement)) markEl.get(s.pop.job)?.focus();
  put((x) => { x.pop = null; });
}
/** Opened with a key: Tab goes on in it, though it stands at the end of the page. */
export function enterPop(): void { pop?.querySelector("button")?.focus(); }
/** A new spinner is pinned to the page's clock, so it carries on where the last one was (issue 529). */
export function steady(): void {
  for (const a of pop?.getAnimations({ subtree: true }) ?? []) if (a instanceof CSSAnimation && a.animationName === "wp-spin") a.startTime = 0;
}

const calls = (n: number) => n + (n === 1 ? " call" : " calls");
/** The current step counts its own calls and time, so a long exploring step visibly moves (issue 300). */
const spent = (j: Job, _now: number) => (j.steps.length ? calls(j.stepTools) + " · " + since(j.stepAt) : calls(j.tools) + " · " + since(j.start));

// Checkpoints: one commit per finished step in the worker's worktree. "Undo to here" puts the files back as they were
// at that point (as a new commit, so it can be redone from the list too).
const Checkpoints = (p: { job: Job }) => {
  const rows = () => [...(p.job.base ? [{ sha: p.job.base, label: "Before the worker started", n: 0 }] : []), ...p.job.cps.slice(-6)];
  const stuck = () => s.busy && s.curJob === p.job.id;
  const undo = (e: MouseEvent, sha: string) => { e.stopPropagation(); post({ type: "restore_checkpoint", sha }); hidePop(); };
  return <>
    <div class="wp-head wp-cphead"><span class="wp-title">Checkpoints</span><span class="wp-count wp-branch">{p.job.branch}</span></div>
    <For each={rows()} keyed={false}>{(c, i) => (
      <div class="wp-cp" data-tip={c().label}>
        <span class="wp-cpn">{c().n}</span><span class="wp-tx">{c().label}</span>
        <Show when={i < rows().length - 1}>
          <button class="wp-undo" disabled={stuck()} data-tip={stuck() ? "Stop the worker first" : "Restore the files here"} onClick={(e) => undo(e, c().sha)}>Undo to here</button>
        </Show>
      </div>)}</For>
  </>;
};

const Body = (p: { job: Job }) => {
  const steps = () => jobSteps(p.job);
  return <>
    <div class="wp-head"><span class="wp-title">{p.job.steps.length ? "Steps" : "Progress"}</span><span class="wp-count">{stepsDone(steps()) + "/" + steps().length}</span></div>
    <For each={steps()} keyed={false}>{(x) => (
      <div class={["wp-step", x().state]} data-tip={x().text}>
        <span class="wp-ic" /><span class="wp-tx">{x().text}</span>
        <Show when={isOpen(p.job) && x().state === "cur"}><span class="wp-sub">{spent(p.job, s.now)}</span></Show>
      </div>)}</For>
    <Show when={p.job.cps.length}><Checkpoints job={p.job} /></Show>
    <div class="wp-now">{p.job.status === "needs" ? "Waiting for you in the chat" : p.job.now ? "Now: " + p.job.now : p.job.status === "working" ? "Thinking" : ""}</div>
    <button class="wp-open" onClick={(e) => { e.stopPropagation(); openSplit(p.job.id); }}>Open transcript</button>
  </>;
};

export function mountStepPop(): void {
  const job = () => (s.pop ? jobOf(s.pop.job) : undefined);
  render(() => (
    <div ref={(e) => { pop = e; }} role="dialog" class={["wpop", { open: !!s.pop, pinned: !!s.pop?.pinned }]}><Show when={job()}>{(j) => <Body job={j()} />}</Show></div>
  ), document.body);
  document.addEventListener("click", (e) => { if (s.pop && !(e.target instanceof Node && pop?.contains(e.target))) hidePop(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") hidePop(); });
}
