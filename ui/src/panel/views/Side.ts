// The column beside the chat, and what mentat's section of VS Code's Explorer shows and does (chats.js draws it).
import { createSignal, flush } from "solid-js";
import type { ChatRow } from "../../shared/chats";
import { byId, watch } from "../../shared/dom";
import { isKey } from "../../shared/keys";
import type { Ev } from "../events";
import { post } from "../host";
import { focusFirst } from "../first";
import { emptyChat } from "../run";
import { inTab, isDetails } from "../place";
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
  if (on) listChats(); else if (!isDetails) askChats();
}
const askChats = (): void => post({ type: "list_sessions" });

const free = (): boolean => document.activeElement === document.body && !settingsOpen() && (getSelection()?.isCollapsed ?? true);
let had = document.hasFocus();  // has this page had the keyboard since it loaded?
let finding = false;  // Ctrl+F: VS Code's find box hands the keyboard to the page for a moment at each match, and sometimes leaves it here
/** VS Code can stop at the frame around this page, which then never hears that it has the keyboard.
 *  late: sent once the page is up. By then the person can be in VS Code's find box, which keeps the keyboard. */
export function takeKeyboard(late = false): void {
  if (late && (had || document.hasFocus())) return;
  finding = false;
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
/** A click in mentat's section of VS Code's Explorer. */
export function chatsAct(act: string, id: string): void {
  if (act === "new") newChat(); else if (act === "find") findChat(); else if (act === "ghost") ghostChat(); else if (act === "overview") overview(); else if (act === "open") openChat(id);
  else if (act === "mode") nextMode(); else if (act === "stop") stopRun(); else if (act === "last") chat.step(-1); else if (act === "next") chat.step(1);
}

export function mountSide(): void {
  window.addEventListener("mentat-side", sideSync);  // a file opened or closed
  if (!isDetails) watch(() => ({ rows: chats(), waiting: waiting() > 0, busy: s.busy, ghost: s.incognito, faded: faded() }), (all) => { if (all.rows) post({ type: "chats", ...all }); });
  byId("swapSides").onclick = () => post({ type: "swap_sides" });
  const show = byId("showChats");
  show.dataset.tip = "Show chats (" + (/Mac/.test(navigator.platform) ? "⌃⌘B" : "Alt+B") + ")";
  show.onclick = () => post({ type: "show_chats" });
  // For the shortcuts' "when" in package.json: VS Code's own focusedView stays empty while a webview has the keyboard.
  for (const on of [true, false]) window.addEventListener(on ? "focus" : "blur", () => post({ type: "panel_focus", on }));
  window.addEventListener("focus", () => { had = true; });
  if (document.hasFocus()) post({ type: "panel_focus", on: true });
  if (inTab) {  // a tab that gets the keyboard hands it to the message box, unless a click brought it
    let clicked = 0;
    window.addEventListener("pointerdown", () => { clicked = Date.now(); finding = false; }, true);
    window.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && isKey(e, "f")) finding = true;
      else if (e.key === "Escape") finding = false;
    }, true);
    // The page isn't told when the find box closes, so while finding is set typing brings the message box back. Enter doesn't:
    // it can be meant for the next match, and would send.
    window.addEventListener("keydown", (e) => {
      const text = e.key.length === 1 && (!(e.ctrlKey || e.metaKey || e.altKey) || e.getModifierState("AltGraph"));
      const paste = (e.ctrlKey || e.metaKey) && isKey(e, "v");
      if (!finding || e.defaultPrevented || !(text || paste) || document.activeElement !== document.body || settingsOpen()) return;
      finding = false;
      input.focus();
    });
    const take = () => setTimeout(() => { if (document.hasFocus() && !finding && free() && Date.now() - clicked > 200) input.focus(); }, 60);
    window.addEventListener("focus", take);
    take();
  }
  // Does mentat most likely fill the window? Then VS Code opens no diff by itself: any editor that opens would shrink it.
  const bigMq = matchMedia("(min-width: 900px)");
  const tellHost = () => post({ type: "panel_big", on: bigMq.matches });
  tellHost();
  bigMq.addEventListener("change", tellHost);
}
