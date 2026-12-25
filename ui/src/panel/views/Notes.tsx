import { For, Show } from "solid-js";
import type { ActsSummary, Item } from "../store";
import { jumpToAsk } from "../chat";

type Of<K extends Item["k"]> = Extract<Item, { k: K }>;

/** The actions a run took, each after a dot. */
export const ActsParts = (p: { acts: ActsSummary | null; lead: boolean }) => (
  <For each={p.acts?.parts ?? []} keyed={false}>{(x, i) => <>
    <Show when={p.lead || i > 0}> · </Show><span class={x().bad ? "acts-bad" : undefined}>{x().t}</span>
  </>}</For>
);

// The tooltip is a list of what ran, one line each: data, so exempt from the six-word cap (data-tip-kind).
export const Foot = (p: { item: Of<"foot"> }) => (
  <div class={["done-foot", p.item.cls]} data-tip={p.item.acts ? "Actions taken:\n" + p.item.acts.title : undefined}
    data-tip-kind={p.item.acts ? "list" : undefined}>{p.item.text}<ActsParts acts={p.item.acts} lead={true} /></div>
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

// The MCP status line stays visible above the reply.
export const McpNote = (p: { text: string }) => <div class="mcp-note">{p.text}</div>;

export const RewindNote = (p: { text: string }) => (
  <div class="mode-note rewind-note" role="status">
    <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3v4h4" /><path d="M3.5 7A5 5 0 1 1 5 11.5" /></svg>
    <span>{p.text}</span></div>
);

export const Summary = (p: { html: string }) => (
  <details class="work"><summary>Earlier conversation compacted</summary><div class="work-body" innerHTML={p.html} /></details>
);
