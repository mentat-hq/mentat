// The column beside the chat, and what the left side (app/Left.tsx) shows and does.
import { createSignal, flush } from "solid-js";
import type { ChatRow } from "../../shared/chats";
import { byId, watch } from "../../shared/dom";
import type { Ev } from "../events";
import { post } from "../host";
import { focusFirst } from "../first";
import { emptyChat } from "../run";
import { all, put, s } from "../store";
import { input, nextMode, stopRun } from "./Composer";
import { chat } from "./Log";
import { ovPress, tabsOpen, waiting } from "./Overview";
import { closeSettings, settingsOpen } from "./Settings";

type RightPage = "wv-open" | "ov-open" | "cx-open" | "fv-open";  // fv: a file or a change, over one of the others (app/Files.tsx)

const NARROW = 600;
const RIGHT: readonly RightPage[] = ["wv-open", "ov-open", "cx-open", "fv-open"];
const body = document.body.classList;
const [faded, setFaded] = createSignal(false);  // behind Settings, as this page is
const [chats, setChats] = createSignal<ChatRow[] | null>(null);  // null: the agent hasn't said yet

const rightHas = (): boolean => RIGHT.some((c) => body.contains(c));
/** Opens the right column on a page. Call sideSync() when the page is ready. */
export function showRight(page: RightPage): void { body.remove("fv-open"); body.add(page); }
// Beside the chat, Esc closes the column only when the keyboard is in it; over the chat (narrow), always.
export const escFor = (id: string, e: KeyboardEvent): boolean =>
  window.innerWidth < NARROW || (e.target instanceof Node && byId(id).contains(e.target)) || e.target === document.body || e.target === document;

// The column beside the chat holds one thing at a time: a worker, the Overview or the context (panel.css .side-open).
export function sideSync(): void {
  setFaded(settingsOpen());
  body.toggle("side-open", rightHas());
  byId("ovBtn").classList.toggle("open", tabsOpen());
  chat.syncSoon();
}

// Past chats by day. The open chat keeps its place until a message is sent in it.
export function listChats(): void {
  const first = all("user")[0];
  const now = s.incognito || !first ? null : s.chatNow || { ts: Date.now() / 1000, title: first.said.replace(/\s+/g, " ").trim().slice(0, 80) };
  // Without a message of yours on the screen: mentat still starts and will open this chat again (it can't be opened or deleted
  // yet), or the chat was compacted.
  const last = !s.incognito && !first && s.chatNow ? [{ id: "", title: s.chatNow.title, ts: s.chatNow.ts, on: s.log.length > 0 }] : [];
  const day = new Date(); day.setHours(0, 0, 0, 0);
  const today = day.getTime() / 1000; day.setDate(day.getDate() - 1);
  const yesterday = day.getTime() / 1000;
  const group = (t: number) => (t >= today ? "Today" : t >= yesterday ? "Yesterday" : "Earlier");
  const rows = [...(now ? [{ id: "", title: now.title, ts: now.ts, on: true }] : last), ...s.pastChats.map((x) => ({ id: x.id, title: x.title, ts: x.ts, on: false }))].sort((a, b) => b.ts - a.ts);
  let shown = "";
  setChats(rows.map((x) => {
    const g = group(x.ts), head = g === shown ? "" : g;
    shown = g;
    return { id: x.id, title: x.title || "Untitled chat", on: x.on, head };
  }));
  flush();
}
/** The agent's list; "current" is the open chat as it has it, null for a new one. */
export function onSessions(ev: Ev<"sessions">): void {
  put((x) => { x.pastChats = ev.sessions ?? []; x.chatNow = ev.current ?? null; });
  listChats();
}
// A message moves the chat to the top of the list at once; when the answer is in, the agent's own list replaces it.
export function turnChats(on: boolean): void {
  if (on) put((x) => { if (x.chatNow) x.chatNow.ts = Date.now() / 1000; });
  if (on) listChats(); else post({ type: "list_sessions" });
}

const free = (): boolean => document.activeElement === document.body && !settingsOpen() && (getSelection()?.isCollapsed ?? true);
/** The keyboard comes back to the page, and to the message box unless something else has it. */
export function takeKeyboard(): void {
  window.focus();
  if (free()) { focusFirst(); input.focus(); }
}
// Nothing leaves the chat while its worker runs: the list says so on hover, and the agent refuses too.
const newChat = (): void => { if (s.busy) return; closeSettings(); post({ type: "clear" }); emptyChat(true); input.focus(); };
const findChat = (): void => post({ type: "show_history" });
const ghostChat = (): void => { if (s.busy) return; closeSettings(); post({ type: "set_incognito", on: true }); input.focus(); };
function overview(): void {
  const back = settingsOpen();
  closeSettings();
  if (!back || !tabsOpen()) ovPress();
}
function openChat(id: string): void {
  if (!id) { closeSettings(); return; }  // the open chat
  if (s.busy) return;  // the agent would only do it when the run ends
  closeSettings(); post({ type: "load_session", id }); input.focus();
}
/** A click on the left side, or a shortcut (app/keys.ts). */
export function chatsAct(act: string, id: string): void {
  if (act === "new") newChat(); else if (act === "find") findChat(); else if (act === "ghost") ghostChat(); else if (act === "overview") overview(); else if (act === "open") openChat(id);
  else if (act === "mode") nextMode(); else if (act === "stop") stopRun(); else if (act === "last") chat.step(-1); else if (act === "next") chat.step(1);
}

export function mountSide(): void {
  window.addEventListener("mentat-side", sideSync);  // a file opened or closed
  watch(() => ({ rows: chats(), waiting: waiting() > 0, busy: s.busy, ghost: s.incognito, faded: faded() }), (all) => { if (all.rows) post({ type: "chats", ...all }); });
  byId("swapSides").onclick = () => post({ type: "swap_sides" });
  byId("showChats").onclick = () => post({ type: "show_chats" });
}
