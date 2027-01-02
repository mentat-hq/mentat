// Lists to pick from, questions, the folder browser and the notices. One at a time, over the page; Esc and a click
// beside it close it with null.
import { render } from "@solidjs/web";
import type { JSX } from "@solidjs/web";
import { createSignal, flush, Show } from "solid-js";
import { AskBox, ConfirmBox, FolderBox, PickBox } from "./dialogBoxes";
import { notice, Notices, watchChat } from "./dialogNotices";
import { hear, post } from "./host";
import { openNews } from "./News";
import { home, mark } from "./places";

export type IconName = string;
export interface Button { icon: IconName; tip: string; danger?: boolean; press: () => void | Promise<void> }
export interface Item {
  value: string; label: string; about?: string; icon?: IconName; on?: boolean;
  whole?: true;  // about is never cut, the label is: a date tells two chats apart
  buttons?: Button[];  // the list is drawn again after one
}
/** many: the button that takes the ticked ones (danger: it deletes them). tools: icons beside the title. stay: a click on a row does nothing, only its buttons do. */
export interface Pick { title: string; hint?: string; items: Item[] | (() => Item[]); many?: string; empty?: string; danger?: boolean; tools?: Button[]; stay?: boolean }
export interface Confirm { text: string; yes: string; icon?: IconName; calm?: boolean }  // calm: nothing is lost, so Enter alone is a yes
export interface Ask { title: string; hint?: string; check?: (v: string) => string; yes?: string }  // check: why not, or ""
export interface PickFolder { title: string; yes: string; from?: string }  // from: the folder to start in, else home
/** act: one thing to press, icon: drawn in place of its label. Such a line stays until it is used or closed; stays: mentat takes it away.
 *  link: more about it, opened by press. Its line stays too. news: What's new of this mentat, opened by the whole line; tried: only the sign on the left is lit, the line has no words. */
export interface Notice { notice?: string; text: string; level?: "info" | "warn" | "error"; percent?: number | null; stop?: boolean; gone?: boolean; act?: { label: string; icon?: IconName; press: () => void; stays?: boolean }; link?: { tip: string; press: () => void }; news?: { tried: boolean; press: () => void }; closed?: () => void }

const root = document.createElement("div"), news = document.createElement("div");
interface Open { draw: () => JSX.Element; end: () => void }
const [now, setNow] = createSignal<Open | null>(null);
let from: Element | null = null;  // had the keyboard before
let away = false;
/** The open box steps aside, so that the page behind it can be seen and used, and comes back as it was. */
export function aside(on: boolean): void { away = on; root.classList.toggle("aside", on); behind(); }

/** Behind a dialog nothing takes a click or the keyboard, nor behind Settings (panel/views/Settings.tsx has the same rule). */
function behind(): void {
  const settings = document.body.classList.contains("set-open");
  for (const el of document.body.children) if (el instanceof HTMLElement && el !== root && el.id !== "mTip") el.inert = (now() !== null && !away) || (settings && el.id !== "settingsPage" && el !== news);
  root.inert = away;
}
function back(): void {
  if (from instanceof HTMLElement && from.isConnected && from.checkVisibility()) from.focus();
  if (document.activeElement === document.body || !document.activeElement)
    document.querySelector<HTMLElement>(document.body.classList.contains("set-open") ? '#settingsPage .tab[aria-selected="true"]' : "#input")?.focus();
  from = null;
}
const land = (): void => { (root.querySelector<HTMLElement>("[autofocus]") ?? root.querySelector("input") ?? root.querySelector("button"))?.focus(); };
export function show<T>(box: (done: (v: T | null) => void) => JSX.Element): Promise<T | null> {
  now()?.end();
  return new Promise((ok) => {
    const done = (v: T | null) => {
      if (now() !== me) return;
      setNow(null); flush();
      aside(false); back();
      ok(v);
    };
    const me: Open = { draw: () => box(done), end: () => done(null) };
    from = document.activeElement;
    setNow(me); flush();
    behind(); land();
  });
}

export const pick = (o: Pick): Promise<string[] | null> => show<string[]>((done) => <PickBox o={o} done={done} />);
export const confirm = async (text: string, yes: string, icon?: IconName, calm = false): Promise<boolean> => (await show<true>((done) => <ConfirmBox o={{ text, yes, icon, calm }} done={done} />)) === true;
export const askText = (o: Ask): Promise<string | null> => show<string>((done) => <AskBox o={o} done={done} />);
export const pickFolder = (o: PickFolder): Promise<string | null> => show<string>((done) => <FolderBox o={o} done={done} />);
export { notice };

/** Tab goes round inside the box. */
function tab(e: KeyboardEvent): void {
  const all = [...root.querySelectorAll<HTMLElement>("input, button")].filter((b) => b.tabIndex >= 0 && b.checkVisibility({ visibilityProperty: true }) && !b.matches(":disabled"));
  const at = all.findIndex((b) => b === document.activeElement), to = all[(at + (e.shiftKey ? -1 : 1) + all.length) % all.length];
  e.preventDefault();
  to?.focus();
}
const level = (v: unknown): Notice["level"] => (v === "warn" || v === "error" ? v : "info");

export function mountDialogs(): void {
  root.id = "dialogs";
  news.id = "notices";
  document.body.append(news, root);
  render(() => <Show when={now()} keyed>{(d) => <div class="dl-over">{d.draw()}</div>}</Show>, root);
  render(() => <Notices />, news);
  watchChat();
  // First of all listeners, so no key reaches the chat or a popover behind the box.
  window.addEventListener("keydown", (e) => {
    const open = now();
    if (!open || away) return;
    if (e.key === "Escape" && !e.isComposing) { e.preventDefault(); e.stopImmediatePropagation(); open.end(); }
    else if (e.key === "Tab") { e.stopImmediatePropagation(); tab(e); }
    else if (!(e.target instanceof Node && root.contains(e.target))) { e.stopImmediatePropagation(); land(); }
  }, true);
  let down: EventTarget | null = null;  // marking text can end beside the box
  root.addEventListener("pointerdown", (e) => { down = e.target; });
  root.addEventListener("mousedown", (e) => { if (!(e.target instanceof Element && e.target.closest("input, button, p"))) e.preventDefault(); });  // the keyboard stays in the filter line
  root.addEventListener("click", (e) => { if (e.target === down && e.target instanceof Element && e.target.matches(".dl-over")) now()?.end(); });
  for (const type of ["click", "keydown"]) for (const el of [root, news]) el.addEventListener(type, (e) => e.stopPropagation());  // a popover of the chat that asked stays open
  // Settings makes everything beside it inert when it opens. A notice can be closed there too.
  new MutationObserver(() => { if (news.inert && (away || !now())) news.inert = false; }).observe(news, { attributes: true, attributeFilter: ["inert"] });
  hear("notice", (m) => {
    if (typeof m.notice !== "string") return;
    const out = typeof m.out === "string" ? m.out : "";  // the newer version that it offers
    notice({ notice: m.notice, text: typeof m.text === "string" ? m.text : "", level: level(m.level), stop: m.stop === true, gone: m.gone === true,
      ...(typeof m.get === "string" ? { act: { label: "Download", press: () => post({ type: "engine", act: "get", name: m.get }) } } : {}),
      ...(out ? { act: { label: "Update", icon: "download", press: () => post({ type: "update" }), stays: true }, link: { tip: "What's new", press: () => void openNews(out) }, closed: () => post({ type: "update_later" }) } : {}),
      ...(m.news === true ? { news: { tried: m.tried === true, press: () => void openNews() }, closed: () => { post({ type: "update_seen" }); mark(home()); } } : {}),
      ...(m.percent === null || typeof m.percent === "number" ? { percent: m.percent } : {}) });
  });
  flush();
}
