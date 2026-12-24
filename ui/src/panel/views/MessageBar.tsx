import { createSignal, For } from "solid-js";
import { startEdit } from "../edit";
import type { ReplyItem, UserItem } from "../store";
import { itemEl } from "../store";
import { setReplyQuote } from "./Composer";

// Message bar (issue 674): time, quote, copy and, on the person's own messages, edit. The time is drawn by CSS from
// data-ago, so it is never part of the text.
const ACTS = {
  quote: { tip: "Quote in your message", svg: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M6.5 3.5 2.8 7.2l3.7 3.7M3 7.2h6.2a4 4 0 0 1 4 4v1"/></svg>' },
  copy: { tip: "Copy message", svg: window.mentatMd.COPY_SVG },
  edit: { tip: "Edit and rerun", svg: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M10.5 2.5l3 3L6 13H3v-3z"/></svg>' },
};
type Act = keyof typeof ACTS;
const SENT: Act[] = ["quote", "copy", "edit"], GOT: Act[] = ["quote", "copy"];

/** Text selected inside this message is quoted instead of the whole message. */
function pickedIn(el: HTMLElement | undefined): string {
  const sel = window.getSelection();
  return el && sel && !sel.isCollapsed && el.contains(sel.anchorNode) && el.contains(sel.focusNode) ? sel.toString().trim() : "";
}

export const MessageBar = (p: { id: number; text: string; sent: boolean }) => {
  const [copied, setCopied] = createSignal(false);
  const act = (k: Act) => {
    if (k === "edit") startEdit(p.id);
    else if (k === "quote") setReplyQuote(pickedIn(itemEl.get(p.id)) || p.text);
    else navigator.clipboard?.writeText(p.text).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1200); });
  };
  return (
    <div class="msg-bar">
      <For each={p.sent ? SENT : GOT}>{(k) =>
        <button class={"msg-" + k} data-act={k} data-tip={ACTS[k].tip} aria-label={ACTS[k].tip} onClick={() => act(k)}
          innerHTML={k === "copy" && copied() ? window.mentatMd.CHECK_SVG : ACTS[k].svg} />}</For>
    </div>
  );
};

/** A sent message's id starts with when it was sent, so its time survives a reload. Replies know theirs only live. */
function sentAt(i: UserItem | ReplyItem): number {
  const t = i.k === "user" && i.mid ? parseInt(i.mid.slice(1, 9), 36) : i.at;
  return t > 1.6e12 && t <= Date.now() + 60000 ? t : 0;
}
function ago(t: number): string {
  const m = Math.max(0, Math.floor((Date.now() - t) / 60000));
  return m < 1 ? "now" : m < 60 ? m + "m" : m < 1440 ? Math.floor(m / 60) + "h" : Math.floor(m / 1440) + "d";
}
/** Under the pointer or the keyboard, the bar shows how long ago it was. */
export function stamp(el: HTMLElement, item: UserItem | ReplyItem): void {
  const bar = el.querySelector<HTMLElement>(":scope > .msg-bar"), t = bar ? sentAt(item) : 0;
  if (bar && t && bar.dataset.ago !== ago(t)) bar.dataset.ago = ago(t);
}
