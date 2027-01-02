// The left side: the open project, the ways to the rest, the chats by day, and Settings. The panel sends the rows ("chats")
// and does what is clicked here (panel/views/Side.ts chatsAct); this part keeps nothing. Where the chat and the column beside
// it stand is in page/left.css. From 900px the left side is always there; below that #showChats opens it over the chat.
import { createMemo, createSignal, For, flush, Show } from "solid-js";
import type { JSX } from "@solidjs/web";
import { render } from "@solidjs/web";
import type { ChatRow } from "../shared/chats";
import { COG, LineIcon, PROMPT } from "../shared/chat/icons";
import { closest, watch } from "../shared/dom";
import { withKey } from "../shared/keys";
import { Icon } from "./dialogIcons";
import { hear, local, post, tell } from "./host";
import { setTitle } from "./look";
import { BUSY, closePopup, mountProjects, popupOpen, projectKey, projectName, ProjectRow, step, TrustBox } from "./leftProjects";
import { asRows, setWaiting } from "./leftRows";
import { terminalOn, terminalRuns, turnTerminal } from "./Terminal";
import { changedCount, focusTree, mountTree, showTree, Tree, treeKey, treeMode } from "./Tree";

const ROW = 30;  // a chat's height, and a day label's (left.css)
const SWAP = "mentat-swapped";
const MAC = navigator.platform.startsWith("Mac");
const wide = matchMedia("(min-width: 900px)");
const body = document.body.classList;
const [got, setGot] = createSignal(asRows({ type: "chats" }));
const [high, setHigh] = createSignal(0);
/** A run is on, so nothing may leave the open chat. */
export const leftBusy = (): boolean => got().busy;
let old = false;  // the rows are still the last project's, until the new one has sent its own
let list: HTMLDivElement | undefined, side: HTMLElement | undefined;
let dropped = -1;  // the row that the keyboard was on when its chat was deleted

/** Only whole rows, and no scrolling: the rest is behind Search. The open chat always shows, if need be as the last one. */
function fit(): ChatRow[] {
  let left = high();
  const rows = got().rows, end = rows.findIndex((r) => (left -= r.head ? 2 * ROW : ROW) < 0);
  if (end < 0) return rows;
  const at = rows.findIndex((r) => r.on), open = rows[at];
  return open && at >= end && end > 0 ? [...rows.slice(0, end - 1), { ...open, head: "" }] : rows.slice(0, end);
}

// ---------- over the chat, below 900px ----------

const over = (): boolean => body.contains("left-open");
function show(): void { body.add("left-open"); side?.querySelector<HTMLElement>(".row")?.focus(); }
function hide(): void {
  closePopup();
  if (!over()) return;
  body.remove("left-open");
  toChat();
}
/** The keyboard goes back to the message box. */
function toChat(): void {
  if (document.activeElement instanceof HTMLElement && side?.contains(document.activeElement)) document.activeElement.blur();
  tell({ type: "keyboard" });
}

// ---------- clicks ----------

export function act(what: string, id = ""): void {
  const busy = got().busy;
  if (busy && (id || what === "new" || what === "ghost")) return;  // nothing leaves the chat while its worker runs
  if (what === "files" || what === "changes") { showTree(treeMode() === what ? "" : what); return; }  // the lit one again: back to the chats
  if (what === "terminal") { hide(); turnTerminal(true); return; }
  if (what === "delete") { post({ type: "delete_sessions", ids: [id] }); return; }
  hide();
  if (what === "settings") tell({ type: "open_settings" });
  else tell({ type: "chats_act", act: what, id });
}
/** Files, with the keyboard in it. */
export function showFiles(): void {
  if (treeMode() !== "files") showTree("files");
  tell({ type: "left_open" });
  focusTree();
}
/** The keyboard to the left side: where it is lit, or its first row. */
export const focusLeft = (): void => (side?.querySelector<HTMLElement>(".chat.on") ?? side?.querySelector<HTMLElement>(".row"))?.focus();
function remove(id: string): void {
  dropped = [...(list?.querySelectorAll(".row") ?? [])].findIndex((r) => r.contains(document.activeElement));
  act("delete", id);
}
function key(e: KeyboardEvent & { currentTarget: HTMLElement }, id: string): void {
  if (e.target !== e.currentTarget) return;
  if (e.key === "Enter" || e.key === " ") { e.preventDefault(); act("open", id); }
  else if (e.key === "Delete" && id) { e.preventDefault(); remove(id); }
}

const Act = (p: { act: string; name: string; tip?: string; leaves?: boolean; on?: boolean; children: JSX.Element; end?: JSX.Element }) => {
  const off = () => Boolean(p.leaves && got().busy);
  return <button class={["row", { on: p.on }]} aria-pressed={p.on === undefined ? undefined : p.on ? "true" : "false"} aria-disabled={off() ? "true" : undefined} data-tip={off() ? BUSY : p.tip} onClick={() => act(p.act)}>{p.children}<span>{p.name}</span>{p.end}</button>;
};
const Chat = (p: { c: ChatRow }) => {
  const off = () => got().busy && !p.c.on;
  return <div class={["row", "chat", { on: p.c.on }]} role="button" tabindex="0" aria-current={p.c.on ? "true" : undefined} aria-disabled={off() ? "true" : undefined} data-tip={off() ? BUSY : undefined}
    onClick={(e) => { if (closest(e, ".l-x")) remove(p.c.id); else act("open", p.c.id); }} onKeyDown={(e) => key(e, p.c.id)}>
    <span>{p.c.title}</span>
    <Show when={p.c.on}><b class="state"><Show when={got().waiting}><i role="img" aria-label="Waiting for you" /></Show>
      <Show when={got().busy && !got().waiting}><svg class="work" role="img" aria-label="Working" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M8 2.4a5.6 5.6 0 1 1-5.6 5.6" /></svg></Show></b></Show>
    <Show when={!p.c.on && p.c.id}><button class="l-x" data-tip="Delete chat" aria-label={"Delete " + p.c.title}><LineIcon d="M4 4l8 8M12 4l-8 8" w={1.8} /></button></Show>
  </div>;
};

const Left = () => {
  const rows = createMemo(fit);
  return <>
    <div class="l-back" onClick={hide} />
    <nav ref={(e) => { side = e; }} id="left" aria-label="mentat">
      <div class="l-acts">
        <Act act="new" name="New chat" leaves><LineIcon d="M8 3v10M3 8h10" w={1.4} /></Act>
        <Act act="find" name="Search" tip="Search chats"><LineIcon d="M11.4 7A4.4 4.4 0 1 1 2.6 7a4.4 4.4 0 0 1 8.8 0zM10.3 10.3l3.2 3.2" w={1.4} /></Act>
        <Act act="ghost" name="Ghost chat" tip="Ghost chat: saves nothing" leaves on={got().ghost}><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"><path d="M3 13.5V7.8a5 5 0 0 1 10 0v5.7c-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0z" /><g fill="currentColor" stroke="none"><circle cx="6.2" cy="7.8" r=".9" /><circle cx="9.8" cy="7.8" r=".9" /></g></svg></Act>
        <Act act="overview" name="Overview"><LineIcon d="M2.5 9.5 4.2 3.5h7.6l1.7 6M2.5 9.5h3.2l.9 1.6h2.8l.9-1.6h3.2v3.5h-11z" w={1.4} /></Act>
        <Act act="files" name="Files" tip={withKey("All files", "files", MAC)} on={treeMode() === "files"}><LineIcon d="M9 2H4.2v12h7.6V4.8zM9 2v2.8h2.8" w={1.4} /></Act>
        <Act act="changes" name="Changes" tip={withKey("Changed files", "changes", MAC)} on={treeMode() === "changes"} end={<small class="l-n">{changedCount() > 999 ? "999+" : changedCount() || ""}</small>}><LineIcon d="M8 2.6v6.8M4.6 6h6.8M4.6 13h6.8" w={1.4} /></Act>
        <Act act="terminal" name="Terminal" tip={withKey("Terminal", "terminal", MAC)} on={terminalOn()} end={<b class="state"><Show when={terminalRuns()}><i class="calm" role="img" aria-label="Running" /></Show></b>}><LineIcon d={PROMPT} w={1.4} /></Act>
      </div>
      <ProjectRow busy={got().busy} go={hide} open={Boolean(treeMode())} />
      <div ref={(e) => { list = e; }} class="l-list" role="group" aria-label="Chats">
        <For each={rows()} keyed={(c) => c.id}>{(c) => <><Show when={c().head}><div class="day">{c().head}</div></Show><Chat c={c()} /></>}</For>
      </div>
      <Tree go={hide} />
      <div class="l-foot"><Act act="settings" name="Settings" tip={withKey("Settings", "settings", MAC)}><LineIcon d={COG} w={1.3} /></Act>
        <button class="l-news" data-tip="What's new" aria-label="What's new" onClick={() => { hide(); post({ type: "open_news" }); }}><Icon name="news" /></button></div>
    </nav>
    <TrustBox />
  </>;
};

// ---------- from mentat and the panel ----------

/** Another project: the old chat and its rows go at once, before the new agent says anything. */
function onProject(): void {
  old = true;
  setGot(asRows({ type: "chats" }));
  tell({ type: "cleared", fresh: true, first: "" });
  tell({ type: "context_changed" });  // an open Context page asks again
}

export function mountLeft(): void {
  const root = document.createElement("div");  // display: contents, so that the page's own column stays as it is
  root.id = "leftRoot";
  document.body.prepend(root);
  render(() => <Left />, root);
  flush();
  if (list) new ResizeObserver(() => setHigh(list?.clientHeight ?? 0)).observe(list);

  mountProjects(onProject, () => got().busy);
  mountTree();
  hear("left_open", () => { if (!wide.matches && !over()) show(); });
  hear("sessions", () => { old = false; });  // the panel hears it after this, and then sends the rows
  local("chats", (m) => {
    if (old) return;
    const all = asRows(m); setGot(all); setWaiting(all.waiting);
    if (dropped < 0) return;
    flush();
    const rows = list?.querySelectorAll<HTMLElement>(".row");
    rows?.[Math.min(dropped, rows.length - 1)]?.focus();  // the keyboard stays in the list
    dropped = -1;
  });
  watch(() => [projectName(), "mentat", got().waiting ? "needs you" : ""].filter(Boolean).join(" · "), setTitle);

  // Chat and side column change places. The page's name differs at each start of mentat, and the browser's storage goes with
  // it, so this lasts for a reload only, until mentat's settings can keep it.
  const sides = (on: boolean) => body.toggle("swapped", on);
  sides(sessionStorage.getItem(SWAP) === "1");
  local("swap_sides", () => {
    sessionStorage.setItem(SWAP, sides(!body.contains("swapped")) ? "1" : "0");
    window.dispatchEvent(new Event("resize"));  // no width changed, but the rail beside the chat has to go along
  });

  local("show_chats", () => { if (over()) hide(); else show(); });
  wide.addEventListener("change", hide);
  // First of all listeners, so that Esc closes what is open here and never reaches the run or the page under it.
  window.addEventListener("keydown", (e) => {
    const inside = e.target instanceof Node && side?.contains(e.target);
    if (projectKey(e) || (inside && treeKey(e))) { /* it did it */ }
    else if (e.key === "Escape" && over()) hide();
    else if (e.key === "Escape" && inside) toChat();
    else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && inside && !popupOpen()) step(side, e.key === "ArrowDown" ? 1 : -1);
    else return;
    e.preventDefault(); e.stopImmediatePropagation();
  }, true);
  window.addEventListener("load", () => {
    const show = document.getElementById("showChats");  // gone with the rest when mentat has already stopped (host.js)
    if (!show) return;
    show.dataset.tip = "Show chats";  // the panel's tip names VS Code's shortcut
    tell({ type: "keyboard" });
  }, { once: true });
}
