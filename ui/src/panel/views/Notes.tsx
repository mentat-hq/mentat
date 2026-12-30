import { For, onSettled, Show, untrack } from "solid-js";
import { LineIcon, REDO, UNDO } from "../../shared/chat/icons";
import { post } from "../host";
import { s } from "../store";
import type { ActsSummary, Item } from "../store";
import { jumpToAsk } from "../chat";

type Of<K extends Item["k"]> = Extract<Item, { k: K }>;

/** The actions a run took, each after a dot. */
export const ActsParts = (p: { acts: ActsSummary | null; lead: boolean }) => (
  <For each={p.acts?.parts ?? []} keyed={false}>{(x, i) => <>
    <Show when={p.lead || i > 0}> · </Show><span class={x().bad ? "acts-bad" : undefined}>{x().t}</span>
  </>}</For>
);

/** What the run changed, to look at beside the chat before it is undone (app/RunPage.tsx). It comes when it is first seen:
 *  reading what every run of a long chat changed would take a while. */
const RunButton = (p: { mid: string }) => {
  let here: HTMLSpanElement | undefined;
  onSettled(() => {
    if (!here || untrack(() => s.runs[p.mid])) return undefined;
    const seen = new IntersectionObserver((all) => { if (all.some((e) => e.isIntersecting)) { seen.disconnect(); post({ type: "run_changes", mid: p.mid, brief: true }); } });
    seen.observe(here);
    return () => seen.disconnect();
  });
  const its = () => s.runs[p.mid], back = () => (its()?.undone ?? 0) > 0;
  const files = () => { const n = its()?.files ?? 0, done = its()?.undone ?? 0; return (done && done < n ? `${done} of ` : "") + (n === 1 ? "1 file" : n + " files"); };
  return <span class="run-at" ref={(el) => { here = el; }}><Show when={its()?.files} fallback={<Show when={its()?.why}>
      <span class="run-btn off" data-tip={/no longer kept/.test(its()?.why ?? "") ? "Kept 5 days only" : /any more|gone|damaged/.test(its()?.why ?? "") ? "Not kept any more" : "Can't be read, reload to retry"}>Undo</span></Show>}>
    <button type="button" class={["run-btn", { past: back(), on: s.shownRun === p.mid }]} aria-label={(back() ? "Redo " : "Undo ") + files()} aria-pressed={s.shownRun === p.mid ? "true" : "false"} data-tip={back() ? "Look, then redo" : "Look, then undo"}
      onClick={() => post({ type: "open_run", mid: p.mid })}>
      <LineIcon d={back() ? REDO : UNDO} w={1.4} /><b>{files()}</b><Show when={its()?.added}>{(n) => <span class="stat-add">+{n()}</span>}</Show><Show when={its()?.removed}>{(n) => <span class="stat-del">−{n()}</span>}</Show>
    </button></Show></span>;
};

// The tooltip is a list of what ran, one line each: data, so exempt from the six-word cap (data-tip-kind).
export const Foot = (p: { item: Of<"foot"> }) => (
  <div class={["done-foot", p.item.cls]}><span data-tip={p.item.acts ? "Actions taken:\n" + p.item.acts.title : undefined}
    data-tip-kind={p.item.acts ? "list" : undefined}>{p.item.text}<ActsParts acts={p.item.acts} lead={true} /></span><Show when={p.item.mid}>{(mid) => <RunButton mid={mid()} />}</Show></div>
);

// "Replying to" header (like the Claude app): a reply that lands after the person wrote again goes to the bottom of
// the chat with one small line above it, a curved connector and what it answers. A click scrolls back to the ask and
// marks it for a moment. A reply right under its question gets no header.
export const ReplyHead = (p: { item: Of<"head"> }) => (
  <button class="re-head" data-tip="Jump to the question" aria-label={"Replying to: " + (p.item.title || "earlier request") + ". Jump to the question"}
    onClick={() => jumpToAsk(p.item.ask)}>
    <svg class="re-curve" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"><path d="M2.5 13V9.5a5 5 0 0 1 5-5H12" /></svg>
    <span class="re-title">{p.item.title || "Earlier request"}</span>
  </button>
);

/** A rocket, picked by the person. The mode switch has the same one (panel.html). */
export const HandsOffIcon = () => (
  <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">
    <path d="M13.6 2.4c-4.2 0-6.8 2.1-8.2 5.4l2.8 2.8c3.3-1.4 5.4-4 5.4-8.2z" /><path d="M5.6 7.4 2.6 8 4.4 5.6 7 5.2M8.6 10.4 8 13.4l2.4-1.8.4-2.6M4.6 11.4 2.6 13.4" /><circle cx="10.2" cy="5.8" r=".8" fill="currentColor" stroke="none" /></svg>
);

// A mode change is a status line in the chat, not something the assistant said.
export const ModeNote = (p: { item: Of<"mode"> }) => (
  <div class={["mode-note", { "hands-off": p.item.handsOff }]} role="status" data-tip={p.item.folders.length ? p.item.folders.join("\n") : undefined}>
    <Show when={p.item.handsOff}><HandsOffIcon /></Show><span>{p.item.text}</span></div>
);

export const RewindNote = (p: { text: string }) => (
  <div class="mode-note rewind-note" role="status">
    <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3v4h4" /><path d="M3.5 7A5 5 0 1 1 5 11.5" /></svg>
    <span>{p.text}</span></div>
);

export const Summary = (p: { html: string }) => (
  <details class="work"><summary>Earlier conversation compacted</summary><div class="work-body" innerHTML={p.html} /></details>
);
