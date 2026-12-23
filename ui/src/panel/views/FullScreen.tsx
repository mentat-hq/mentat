// The column beside the chat, and mentat in full screen (issue 762; layout in panel.css). The left side's state is the
// person's, for every window (the extension keeps it); the right side comes back when they open something in it.
import { createSignal, flush, For, Show } from "solid-js";
import { render } from "@solidjs/web";
import { byId } from "../../shared/dom";
import { post } from "../host";
import { chat, closeSplit, emptyChat, focusInput, put, s, workerView } from "../store";
import { cxClose } from "./Context";
import { ovClose, ovIsOpen, ovPress } from "./Overview";
import { within } from "./OvParts";

export interface PastChat { id: string; title?: string; ts: number }
interface ChatRow { id: string; title: string; on: boolean; head: string }
type RightPage = "wv-open" | "ov-open" | "cx-open";
export type Side = "left" | "right" | "wide";

const NARROW = 600;
const RIGHT: readonly RightPage[] = ["wv-open", "ov-open", "cx-open"];
const fsMq = matchMedia("(min-width: 1200px)");
const body = document.body.classList;
const log = byId("log");
let rightHidden = false, leaving = false;
let chatNow: Partial<PastChat> & { ts: number } | null = null;
const [chats, setChats] = createSignal<ChatRow[]>([]);

const rightHas = (): boolean => RIGHT.some((c) => body.contains(c));
export const rightIsHidden = (): boolean => rightHidden;
/** Opens the right column on a page. Call sideSync() when the page is ready. */
export function showRight(page: RightPage): void { rightHidden = false; body.add(page); }
// Beside the chat, Esc closes the column only when the keyboard is in it; over the chat (narrow), always.
export const escFor = (id: string, e: KeyboardEvent): boolean =>
  window.innerWidth < NARROW || (e.target instanceof Node && byId(id).contains(e.target)) || e.target === document.body || e.target === document;

// The column beside the chat holds one thing at a time: a worker, the Overview or the context (panel.css .side-open).
export function sideSync(): void {
  fsSync();
  body.toggle("side-open", rightHas() && !(rightHidden && fsMq.matches));
  chat.syncSoon();
}
function fsSync(): void {
  const has = rightHas();
  if (!has && !leaving && (rightHidden || body.contains("fs-full"))) {  // not at once: a worker opened from the Overview closes one and opens the other
    leaving = true;
    queueMicrotask(() => {
      leaving = false;
      if (rightHas()) return;
      body.remove("fs-full"); rightHidden = false;
      fsSync();
    });
  }
  const mac = /Mac/.test(navigator.platform);
  const btn = (id: string, tip: string, keys: string, on: boolean) => {
    const b = byId(id);
    b.dataset.tip = tip + (keys ? " (" + keys + ")" : "");
    b.setAttribute("aria-label", tip);
    b.setAttribute("aria-disabled", String(!on));
  };
  btn("fsLeft", (body.contains("fs-noleft") ? "Show" : "Hide") + " left side", mac ? "⌃⌘B" : "Alt+B", true);
  btn("fsRight", (rightHidden || !has ? "Show" : "Hide") + " right side", mac ? "⇧⌃⌘B" : "Alt+Shift+B", has);
  btn("fsWide", body.contains("fs-full") ? "Back to half" : "Full width", mac ? "⌃⌘M" : "Alt+M", has && !rightHidden);
  btn("fsFiles", "Your files", "", true);
  byId("fsOv").classList.toggle("on", body.contains("ov-open"));
}
export function fsToggle(what: Side): void {
  if (!fsMq.matches) return;
  const has = rightHas(), on = document.activeElement;
  if (what === "left") post({ type: "left_side", hidden: body.toggle("fs-noleft") });
  else if (what === "right" && has) rightHidden = !rightHidden;
  else if (what === "wide" && has && !rightHidden) body.toggle("fs-full");
  sideSync();
  // The keyboard never stays in a part that is covered or put away.
  if (what === "left" || !has) return;
  if (rightHidden) { if (!on || on.closest(".ov, .worker-view")) focusInput(); }
  else if (body.contains("fs-full")) {
    const right = byId(body.contains("cx-open") ? "cxPage" : body.contains("ov-open") ? "overview" : "workerView");
    if (right.id === "workerView") workerView.focus();
    if (!right.contains(document.activeElement)) right.querySelector("button")?.focus();
  }
}

// Past chats by day. The open chat keeps its place until a message is sent in it.
export function fsChats(): void {
  const first = log.querySelector<HTMLElement>(".msg.user");
  const now = s.incognito || !first ? null : chatNow || { ts: Date.now() / 1000, title: (first.dataset.turn || first.textContent || "").replace(/\s+/g, " ").trim().slice(0, 80) };
  const day = new Date(); day.setHours(0, 0, 0, 0);
  const today = day.getTime() / 1000; day.setDate(day.getDate() - 1);
  const yesterday = day.getTime() / 1000;
  const group = (t: number) => (t >= today ? "Today" : t >= yesterday ? "Yesterday" : "Earlier");
  const rows = [...(now ? [{ id: "", title: now.title, ts: now.ts, on: true }] : []), ...s.pastChats.map((x) => ({ id: x.id, title: x.title, ts: x.ts, on: false }))].sort((a, b) => b.ts - a.ts);
  let last = "";
  setChats(rows.map((x) => {
    const g = group(x.ts), head = g === last ? "" : g;
    last = g;
    return { id: x.id, title: x.title || "Untitled chat", on: x.on, head };
  }));
  flush();
}
/** The open chat as the agent's list has it; null for a new one. */
export function setChatNow(c: (Partial<PastChat> & { ts: number }) | null): void { chatNow = c; }
// A message moves the chat to the top of the list at once; when the answer is in, the agent's own list replaces it.
export function fsTurn(on: boolean): void {
  if (on && chatNow) chatNow = { ...chatNow, ts: Date.now() / 1000 };
  if (on) fsChats(); else if (fsMq.matches) fsAsk();
}
const fsAsk = (): void => post({ type: "list_sessions" });

function openChat(e: Event, id: string): void {
  if (!id || s.busy) return;  // the agent would only do it when the run ends
  if (within(e, ".r-del")) post({ type: "delete_sessions", ids: [id] });
  else { post({ type: "load_session", id }); focusInput(); }
}
function chatKey(e: KeyboardEvent & { currentTarget: HTMLElement }, id: string): void {
  if (e.target !== e.currentTarget) return;
  if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.currentTarget.click(); }
  else if (e.key === "Delete" && id) { e.preventDefault(); e.currentTarget.querySelector<HTMLElement>(".r-del")?.click(); }
}

export function mountFullScreen(): void {
  render(() => <For each={chats()} keyed={(c) => c.id}>{(c) => <>
    <Show when={c().head}><div class="fs-h">{c().head}</div></Show>
    <div class={["fs-row", "fs-chat", { on: c().on }]} aria-current={c().on ? "true" : undefined} data-sid={c().on ? undefined : c().id} role="button" tabindex="0"
      onClick={(e) => openChat(e, c().id)} onKeyDown={(e) => chatKey(e, c().id)}>
      <span>{c().title}</span>
      <Show when={!c().on}><button class="r-del" data-tip="Delete chat" aria-label="Delete chat"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8" /></svg></button></Show>
    </div></>}</For>, byId("fsList"));
  byId("fsNew").onclick = () => { post({ type: "clear" }); emptyChat(true); focusInput(); };
  byId("fsFind").onclick = () => post({ type: "show_history" });
  byId("fsGhost").onclick = () => { if (s.busy) return; post({ type: "set_incognito", on: true }); focusInput(); };
  byId("fsOv").onclick = (e) => { if (ovIsOpen() && rightHidden) fsToggle("right"); else { e.stopPropagation(); ovPress(); } };
  byId("fsSet").onclick = () => post({ type: "open_settings" });
  byId("fsLeft").onclick = () => fsToggle("left");
  byId("fsRight").onclick = () => fsToggle("right");
  byId("fsWide").onclick = () => fsToggle("wide");
  byId("fsFiles").onclick = () => post({ type: "show_files" });
  // For the shortcuts' "when" in package.json: VS Code's own focusedView stays empty while a webview has the keyboard.
  for (const on of [true, false]) window.addEventListener(on ? "focus" : "blur", () => post({ type: "panel_focus", on }));
  if (document.hasFocus()) post({ type: "panel_focus", on: true });
  fsMq.addEventListener("change", () => {
    if (!fsMq.matches && rightHidden) { closeSplit(true); ovClose(); cxClose(); }  // narrow has one column: the chat, not what was put away
    sideSync(); if (fsMq.matches) fsAsk();
  });
  fsSync();
}
