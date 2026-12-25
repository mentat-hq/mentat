import { Show } from "solid-js";
import { since } from "../chat";
import { isOpen, jobSteps, openSplit, stepsDone } from "../jobs";
import type { Job } from "../store";
import { markEl, s } from "../store";
import { ActsParts } from "./Notes";
import { hidePop, showPop } from "./StepPop";

const MARK = { working: "", needs: "needs you", done: "✓", stopped: "■", failed: "!", unfinished: "!" };
const HOW = { working: "", needs: "", done: "", stopped: "Stopped", failed: "Failed", unfinished: "Not finished" };

/** While it works: "2/6 · 4m 12s", or just the time before a checklist (issues 313, 303). */
const running = (j: Job, _now: number) => {
  const steps = j.steps.length ? jobSteps(j) : [];
  return (steps.length ? stepsDone(steps) + "/" + steps.length + " · " : "") + since(j.start);
};
/** How it ended and how far it got, before what it did. */
const ended = (j: Job) => [HOW[j.status], j.steps.length && j.status !== "done" ? Math.min(j.done, j.steps.length) + "/" + j.steps.length : ""].filter(Boolean).join(" · ");

// One fixed-height line per worker: a hook, the task title and a small status mark. Hover or click the mark for the
// steps (an overlay, no layout shift); click the line for the full transcript. Finished, it says what the worker did,
// failures included (issue 570). The time stands under the answer; a failed run and an opened chat, which
// have none there, show it here.
export const JobLine = (p: { job: Job }) => {
  const mark = (e: MouseEvent) => {
    e.stopPropagation();
    if (s.pop?.job === p.job.id && s.pop.pinned) hidePop(); else showPop(p.job.id, true);
  };
  return (
    <div class={["wchip", p.job.status, { viewing: s.splitJob === p.job.id }]} data-job={p.job.id} onClick={() => openSplit(p.job.id)}>
      <svg class="wc-hook" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"><path d="M3 1.5v4.5a4 4 0 0 0 4 4h5" /></svg>
      <button class="wc-title" data-tip="Open the worker's transcript">{p.job.title}</button>
      <button class="wc-ind" ref={(e) => { markEl.set(p.job.id, e); }} aria-label={"Worker " + p.job.status + " · steps"}
        onMouseEnter={() => showPop(p.job.id, false)} onMouseLeave={() => { if (!s.pop?.pinned) hidePop(); }} onClick={mark}>
        <span class="wc-dots"><i /><i /><i /></span><span class="wc-mark">{MARK[p.job.status]}</span></button>
      <Show when={!isOpen(p.job)} fallback={<span class="wc-meta">{running(p.job, s.now)}</span>}>
        <span class="wc-meta" data-tip={p.job.acts?.title || ""} data-tip-kind="list">
          {ended(p.job)}<ActsParts acts={p.job.acts} lead={!!ended(p.job)} />
          <Show when={p.job.status === "failed" || p.job.old}><span class="wc-took">{" · " + since(p.job.start + p.job.waited, p.job.end)}</span></Show></span>
      </Show>
      <span class="wc-more"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="m6 4 4 4-4 4" /></svg></span>
    </div>
  );
};
