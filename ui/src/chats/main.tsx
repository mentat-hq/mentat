// mentat's section in VS Code's Explorer (media/chats.html): New chat, Search, Ghost chat, Overview, Settings and the past
// chats. The chat page sends the rows and does what is clicked here (vscode-extension/chats.js); this page keeps nothing.
import { createSignal, For, Show } from "solid-js";
import { render } from "@solidjs/web";
import { byId, closest } from "../shared/dom";
import type { ChatRow, ChatRows } from "../shared/chats";

const ROW = 30;  // a chat's height, and a day label's (chats.css)
const vscode = acquireVsCodeApi();
const act = (what: string, id = ""): void => { vscode.postMessage({ type: "chats_act", act: what, id }); };
const list = byId("list");
const short = matchMedia("(max-height: 300px)");  // no day labels (chats.css)
const [got, setGot] = createSignal<ChatRows>({ rows: [], waiting: false, busy: false, ghost: false, faded: false });
const BUSY = "Stop the run first";  // on what would leave the open chat
const leaves = [...document.querySelectorAll<HTMLElement>('[data-act="new"], [data-act="ghost"]')].map((b) => ({ b, tip: b.dataset.tip ?? "" }));
const [high, setHigh] = createSignal(0);

/** Only whole rows, and no scrolling: the rest is behind Search. The open chat always shows, if need be as the last one. */
function fit(): ChatRow[] {
  let left = high();
  const rows = got().rows, end = rows.findIndex((r) => (left -= r.head && !short.matches ? 2 * ROW : ROW) < 0);
  if (end < 0) return rows;
  const at = rows.findIndex((r) => r.on), open = rows[at];
  return open && at >= end && end > 0 ? [...rows.slice(0, end - 1), { ...open, head: "" }] : rows.slice(0, end);
}
function press(e: Event, id: string): void {
  if (closest(e, ".r-del")) act("delete", id); else act("open", id);
}
function key(e: KeyboardEvent & { currentTarget: HTMLElement }, id: string): void {
  if (e.target !== e.currentTarget) return;
  if (e.key === "Enter" || e.key === " ") { e.preventDefault(); act("open", id); }
  else if (e.key === "Delete" && id) { e.preventDefault(); act("delete", id); }
}

render(() => <For each={fit()} keyed={(c) => c.id}>{(c) => <>
  <Show when={c().head}><div class="day">{c().head}</div></Show>
  <div class={["row", "chat", { on: c().on }]} role="button" tabindex="0" aria-current={c().on ? "true" : undefined}
    aria-disabled={got().busy && !c().on ? "true" : undefined} data-tip={got().busy && !c().on ? BUSY : undefined}
    onClick={(e) => press(e, c().id)} onKeyDown={(e) => key(e, c().id)}>
    <span>{c().title}</span>
    <Show when={c().on}><b class="state"><Show when={got().waiting}><i role="img" aria-label="Waiting for you" /></Show>
      <Show when={got().busy && !got().waiting}><svg class="work" role="img" aria-label="Working" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M8 2.4a5.6 5.6 0 1 1-5.6 5.6" /></svg></Show></b></Show>
    <Show when={!c().on}><button class="r-del" data-tip="Delete chat" aria-label="Delete chat"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8" /></svg></button></Show>
  </div></>}</For>, list);
for (const b of document.querySelectorAll<HTMLElement>("[data-act]")) b.onclick = () => act(b.dataset.act ?? "");
new ResizeObserver(() => setHigh(list.clientHeight)).observe(list);
window.addEventListener("message", ({ data }: MessageEvent<ChatRows>) => {
  setGot(data);
  document.body.classList.toggle("busy", data.busy);
  for (const { b, tip } of leaves) { b.dataset.tip = data.busy ? BUSY : tip; b.ariaDisabled = data.busy ? "true" : null; }
  document.body.classList.toggle("ghost", data.ghost);
  document.body.classList.toggle("faded", data.faded);
});
vscode.postMessage({ type: "webview_ready" });
