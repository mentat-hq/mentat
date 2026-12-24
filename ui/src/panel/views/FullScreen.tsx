// The column beside the chat, and mentat in full screen (issue 762; layout in panel.css). The left side's state is the
// person's, for every window (the extension keeps it); the right side comes back when they open something in it.
import { createSignal, flush, For, Show } from "solid-js";
import { render } from "@solidjs/web";
import type { ChatRow } from "../../shared/chats";
import { byId, closest, watch } from "../../shared/dom";
import type { Ev } from "../events";
import { post } from "../host";
import { closeSplit, workerView } from "../jobs";
import { emptyChat } from "../run";
import { inTab, isDetails } from "../place";
import { all, put, s, v } from "../store";
import { input } from "./Composer";
import { cxClose } from "./Context";
import { fileHide, fileOpen } from "./FilePage";
import { chat } from "./Log";
import { ovClose, ovPress, tabsOpen, waiting } from "./Overview";
import { closeSettings, openSettings, settingsCover, settingsOpen } from "./Settings";

type RightPage = "wv-open" | "ov-open" | "cx-open" | "fl-open";

const NARROW = 600;
const RIGHT: readonly RightPage[] = ["wv-open", "ov-open", "cx-open"];  // and a file over them, in full screen only
const fsMq = matchMedia(byId("fullCss").getAttribute("media") ?? "");  // the width full.css starts at
const body = document.body.classList;
let leaving = false;
const [faded, setFaded] = createSignal(false);  // behind Settings, as this page is
const [chats, setChats] = createSignal<ChatRow[] | null>(null);  // null: the agent hasn't said yet

export const fullScreen = (): boolean => fsMq.matches;
/** Is the list of chats or files away? mentat's tab has none: its chats are a section of VS Code's Explorer. */
export const leftHidden = (): boolean => !fsMq.matches || body.contains("fs-noleft");
const rightHas = (): boolean => RIGHT.some((c) => body.contains(c)) || fileOpen();
/** Opens the right column on a page. Call sideSync() when the page is ready. */
export function showRight(page: RightPage): void { v.rightHidden = false; if (page !== "fl-open") fileHide(); body.add(page); }
// Beside the chat, Esc closes the column only when the keyboard is in it; over the chat (narrow), always.
export const escFor = (id: string, e: KeyboardEvent): boolean =>
  window.innerWidth < NARROW || (e.target instanceof Node && byId(id).contains(e.target)) || e.target === document.body || e.target === document;

// The column beside the chat holds one thing at a time: a worker, the Overview or the context (panel.css .side-open).
export function sideSync(): void {
  fsSync();
  setFaded(settingsOpen() && !settingsCover());
  body.toggle("side-open", rightHas() && !(v.rightHidden && fsMq.matches));
  chat.syncSoon();
}
function fsSync(): void {
  const has = rightHas();
  if (!has && !leaving && (v.rightHidden || body.contains("fs-full"))) {  // not at once: a worker opened from the Overview closes one and opens the other
    leaving = true;
    queueMicrotask(() => {
      leaving = false;
      if (rightHas()) return;
      body.remove("fs-full"); v.rightHidden = false;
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
  btn("fsLeft", inTab ? "Show chats" : (leftHidden() ? "Show" : "Hide") + " left side", mac ? "⌃⌘B" : "Alt+B", true);
  const covered = settingsCover();  // the right side is under it
  btn("fsRight", (v.rightHidden || !has ? "Show" : "Hide") + " right side", mac ? "⇧⌃⌘B" : "Alt+Shift+B", has && !covered);
  btn("fsWide", body.contains("fs-full") ? "Back to half" : "Full width", mac ? "⌃⌘M" : "Alt+M", has && !v.rightHidden && !covered);
  byId("ovBtn").classList.toggle("open", tabsOpen());
  byId("fsOv").classList.toggle("on", tabsOpen() && !fileOpen());
  byId("fsSet").classList.toggle("on", covered);
}
export function fsToggle(what: string): void {
  if (inTab && what === "left") { post({ type: "show_chats" }); return; }
  if (settingsOpen() && (what !== "left" || !settingsCover())) return;
  if (!fsMq.matches) return;
  const has = rightHas(), on = document.activeElement;
  if (what === "left") post({ type: "left_side", hidden: body.toggle("fs-noleft") });
  else if (what === "right" && has) v.rightHidden = !v.rightHidden;
  else if (what === "wide" && has && !v.rightHidden) body.toggle("fs-full");
  sideSync();
  // The keyboard never stays in a part that is covered or put away.
  if (what === "left" || !has) return;
  if (v.rightHidden) { if (!on || on.closest(".ov, .worker-view")) input.focus(); }
  else if (body.contains("fs-full")) {
    const right = byId(fileOpen() ? "filePage" : body.contains("cx-open") ? "cxPage" : body.contains("ov-open") ? "overview" : "workerView");
    if (right.id === "workerView") workerView.focus();
    if (!right.contains(document.activeElement)) (right.querySelector<HTMLElement>(".tb.on") ?? right.querySelector("button"))?.focus();
  }
}

// Past chats by day. The open chat keeps its place until a message is sent in it.
export function fsChats(): void {
  const first = all("user")[0];
  const now = s.incognito || !first ? null : s.chatNow || { ts: Date.now() / 1000, title: first.said.replace(/\s+/g, " ").trim().slice(0, 80) };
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
/** The agent's list; "current" is the open chat as it has it, null for a new one. */
export function onSessions(ev: Ev<"sessions">): void {
  put((x) => { x.pastChats = ev.sessions ?? []; x.chatNow = ev.current ?? null; });
  fsChats();
}
// A message moves the chat to the top of the list at once; when the answer is in, the agent's own list replaces it.
export function fsTurn(on: boolean): void {
  if (on) put((x) => { if (x.chatNow) x.chatNow.ts = Date.now() / 1000; });
  if (on) fsChats(); else if (!isDetails) fsAsk();
}
const fsAsk = (): void => post({ type: "list_sessions" });

const newChat = (): void => { closeSettings(); post({ type: "clear" }); emptyChat(true); input.focus(); };
const findChat = (): void => post({ type: "show_history" });
const ghostChat = (): void => { if (s.busy) return; closeSettings(); post({ type: "set_incognito", on: true }); input.focus(); };
function overview(): void {
  const back = settingsOpen();
  closeSettings();
  if (tabsOpen() && v.rightHidden && !fileOpen()) fsToggle("right"); else if (!back || !tabsOpen()) ovPress();
}
function openChat(id: string, del: boolean): void {
  if (!id) { closeSettings(); return; }  // the open chat
  if (s.busy) return;  // the agent would only do it when the run ends
  if (del) post({ type: "delete_sessions", ids: [id] });
  else { closeSettings(); post({ type: "load_session", id }); input.focus(); }
}
/** A click in mentat's section of VS Code's Explorer. */
export function chatsAct(act: string, id: string): void {
  if (act === "new") newChat(); else if (act === "find") findChat(); else if (act === "ghost") ghostChat(); else if (act === "overview") overview(); else if (act === "open") openChat(id, false);
}
function chatKey(e: KeyboardEvent & { currentTarget: HTMLElement }, id: string): void {
  if (e.target !== e.currentTarget) return;
  if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.currentTarget.click(); }
  else if (e.key === "Delete" && id) { e.preventDefault(); e.currentTarget.querySelector<HTMLElement>(".r-del")?.click(); }
}

export function mountFullScreen(): void {
  watch(() => s.incognito, (on) => byId("fsGhost").classList.toggle("on", on));
  if (!isDetails) watch(() => ({ rows: chats(), waiting: waiting() > 0, busy: s.busy, ghost: s.incognito, faded: faded() }), (all) => { if (all.rows) post({ type: "chats", ...all }); });
  render(() => <For each={chats() ?? []} keyed={(c) => c.id}>{(c) => <>
    <Show when={c().head}><div class="fs-h">{c().head}</div></Show>
    <div class={["fs-row", "fs-chat", { on: c().on }]} aria-current={c().on ? "true" : undefined} data-sid={c().on ? undefined : c().id} role="button" tabindex="0"
      onClick={(e) => openChat(c().id, !!closest(e, ".r-del"))} onKeyDown={(e) => chatKey(e, c().id)}>
      <span>{c().title}</span>
      <Show when={!c().on}><button class="r-del" data-tip="Delete chat" aria-label="Delete chat"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8" /></svg></button></Show>
    </div></>}</For>, byId("fsList"));
  byId("fsNew").onclick = newChat;
  byId("fsFind").onclick = findChat;
  byId("fsGhost").onclick = ghostChat;
  byId("fsOv").onclick = overview;
  byId("fsSet").onclick = () => { if (settingsOpen()) closeSettings(); else openSettings(); };
  byId("swapSides").onclick = () => post({ type: "swap_sides" });
  byId("fsLeft").onclick = () => fsToggle("left");
  byId("fsRight").onclick = () => fsToggle("right");
  byId("fsWide").onclick = () => fsToggle("wide");
  // For the shortcuts' "when" in package.json: VS Code's own focusedView stays empty while a webview has the keyboard.
  for (const on of [true, false]) window.addEventListener(on ? "focus" : "blur", () => post({ type: "panel_focus", on }));
  if (document.hasFocus()) post({ type: "panel_focus", on: true });
  if (inTab) {  // a tab that gets the keyboard hands it to the message box, unless a click brought it
    let clicked = 0;
    window.addEventListener("pointerdown", () => { clicked = Date.now(); }, true);
    const free = () => document.hasFocus() && document.activeElement === document.body && !settingsOpen() && (getSelection()?.isCollapsed ?? true);
    const take = () => setTimeout(() => { if (free() && Date.now() - clicked > 200) input.focus(); }, 60);
    window.addEventListener("focus", take);
    take();
  }
  // big: mentat most likely fills the window. In a small or zoomed one that is under 1200 px, too narrow for the full screen layout.
  const bigMq = matchMedia("(min-width: 900px)");
  const tellHost = () => post({ type: "full_screen", on: fsMq.matches, big: bigMq.matches });
  tellHost();
  bigMq.addEventListener("change", tellHost);
  fsMq.addEventListener("change", () => {
    tellHost();
    if (!fsMq.matches && v.rightHidden) { closeSplit(true); ovClose(); cxClose(); fileHide(); }  // narrow has one column: the chat, not what was put away
    sideSync(); if (fsMq.matches) fsAsk();
  });
  fsSync();
}
