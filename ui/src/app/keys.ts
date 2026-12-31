// What mentat's shortcuts do on the page. Which keys they are: shared/keys.ts.
import { actOf } from "../shared/keys";
import { focusTerminal, inTerminal, terminalOn, turnTerminal } from "./Terminal";
import { closeTab, focusFile, nextTab, columnUsed, tabAt, tabBack, tabBefore, turnColumn } from "./Files";
import { post, tell } from "./host";
import { act, focusLeft } from "./Left";
import { closePopup } from "./leftProjects";
import { newsKey } from "./News";
import { focusTree, treeMode } from "./Tree";

const MAC = navigator.platform.startsWith("Mac");
const page = document.body.classList;
const at = (sel: string): HTMLElement | null => document.querySelector<HTMLElement>(sel);
const inside = (el: HTMLElement | null): boolean => Boolean(el?.contains(document.activeElement));
const toBox = (): void => at("#input")?.focus();
const chat = (what: string): void => tell({ type: "chats_act", act: what, id: "" });
const COLUMN = "#fileView, .worker-view, .ov";

/** Files or Changes, with the keyboard in it. Pressed there again: back to the chats and the message box. */
function tree(what: "files" | "changes"): void {
  if (treeMode() === what && inside(at("#left"))) { act(what); toBox(); return; }
  if (treeMode() !== what) act(what);
  tell({ type: "left_open" });
  focusTree();
}
/** The left side, the chat, the column beside it and the way back to What's new, in turn. */
function part(): void {
  const column = page.contains("side-open") ? [...document.querySelectorAll<HTMLElement>(COLUMN)].find((el) => el.offsetWidth && (el.id === "fileView" || !page.contains("fv-open"))) : undefined;
  const stops: [boolean, () => void][] = [
    [inside(at("#left")), focusLeft], [inside(at("#log")) || inside(at(".composer-wrap")), toBox],
    ...(column && !(terminalOn() && !columnUsed()) ? [[inside(column) && !inTerminal(), () => { if (column.id === "fileView") focusFile(); else column.querySelector<HTMLElement>("button, [tabindex]")?.focus(); }] satisfies [boolean, () => void]] : []),
    ...(terminalOn() ? [[inTerminal(), focusTerminal] satisfies [boolean, () => void]] : []),
    ...(at("#notices .dn-news") ? [[inside(at("#notices")), () => at("#notices .dn-news")?.focus()] satisfies [boolean, () => void]] : [])];
  if (!at("#left")?.offsetWidth) stops.shift();
  stops[(stops.findIndex(([here]) => here) + 1) % stops.length]?.[1]();
}
const DOES: Record<string, () => void> = {
  find: () => post({ type: "open_file_pick" }), files: () => tree("files"), changes: () => tree("changes"), settings: () => act("settings"),
  new: () => act("new"), box: toBox, mode: () => chat("mode"), models: () => tell({ type: "open_settings", key: "model" }), stop: () => chat("stop"),
  last: () => chat("last"), next: () => chat("next"), close: () => { if (page.contains("set-open")) chat("open"); else closeTab(); }, part,
  "tab-last": () => nextTab(-1), "tab-next": () => nextTab(1), "tab-used": tabBefore, "tab-back": tabBack, column: turnColumn, terminal: turnTerminal,
};

export function mountKeys(): void {
  window.addEventListener("keydown", (e) => {
    const what = e.isComposing ? "" : actOf(e, document.activeElement?.id === "input", MAC);
    if (!what || (inTerminal() && what !== "terminal" && what !== "part")) return;  // there every other key is the shell's
    e.preventDefault(); e.stopImmediatePropagation();  // the browser would print, or close the window
    if (!e.repeat && newsKey(what)) return;
    if (at("#dialogs .dl-over, .l-trust") || (e.repeat && what !== "last" && what !== "next")) return;
    closePopup();
    // Settings lies over all of the page.
    if (page.contains("set-open") && !["settings", "find", "stop", "close"].includes(what)) { if (what === "part") return; chat("open"); }
    if (/^tab-\d$/.test(what)) tabAt(Number(what.slice(4)) - 1); else DOES[what]?.();
  }, true);
}
