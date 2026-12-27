// Settings (docs/settings-box.md): a box over the faded panel, at every size. What is in it is ui/src/settings; the
// extension answers it.
import { byId, watch } from "../../shared/dom";
import type { HostMsg } from "../../settings/messages";
import { mount, visit } from "../../settings/page";
import { post, save, saved } from "../host";
import { input } from "./Composer";
import { sideSync } from "./Side";
import { waiting } from "./Overview";
import { hidePop } from "./StepPop";

const body = document.body.classList;
const page = byId("settingsPage"), back = byId("setBack"), needs = byId("setNeeds");
let tell: ((m: HostMsg) => void) | undefined;  // the page, drawn when it is first opened
let fresh = false;                             // opened, and its values not in yet
let row = "";                                  // the row to show once the values are in

export const settingsOpen = (): boolean => body.contains("set-open");

// Behind the box nothing takes a click or the keyboard.
function behind(): void {
  for (const el of document.body.children) if (el instanceof HTMLElement && el !== page && el.id !== "mTip") el.inert = settingsOpen();
}
/** The keyboard goes to the open section, or Back; its ring shows once a key is pressed. */
function land(): void {
  if (document.activeElement !== back) page.classList.add("quiet");
  (page.querySelector<HTMLElement>('.tab[aria-selected="true"]') || back).focus();
}
const names = matchMedia("(max-width: 559px)");  // the sections in one row on top (settings.css)
function turn(): void {
  byId("secNav").setAttribute("aria-orientation", names.matches ? "horizontal" : "vertical");
  if (settingsOpen() && !page.contains(document.activeElement)) land();
}

/** key: the row to show, e.g. "model" or "action:try_pr". */
export function openSettings(key = ""): void {
  row = key;
  tell ||= mount(page, {
    post: (msg) => {
      if (msg.type === "action" && msg.action === "init") closeSettings();  // it runs in the chat
      post({ type: "settings", msg });
    },
    savedTab: () => saved().settingsTab,
    saveTab: (settingsTab) => save({ settingsTab }),
  });
  hidePop(); byId("lightbox").classList.remove("open");  // these float over every page
  body.add("set-open");
  fresh = true;
  behind();
  sideSync();
  visit();
  post({ type: "settings", msg: { type: "ready" } });  // the values as they are now
  land();
}
/** Back to the same chat: what was typed, its place and its run never changed. */
export function closeSettings(): void {
  if (!settingsOpen()) return;
  body.remove("set-open");
  behind();
  sideSync();
  input.focus();
}
export function onSettings(m: HostMsg): void {
  tell?.(m);
  if (m.type !== "state") return;
  if (fresh && document.activeElement === back) land();  // the first values bring the sections
  fresh = false;
  if (!row) return;
  tell?.({ type: "focus", key: row });
  row = "";
}

export function mountSettings(): void {
  turn();
  names.addEventListener("change", turn);
  watch(() => waiting() > 0, (on) => { needs.hidden = !on; });
  back.onclick = needs.onclick = closeSettings;
  page.addEventListener("mousedown", (e) => { if (e.target === page) { e.preventDefault(); closeSettings(); } });  // beside the box
  // Esc goes back, wherever the keyboard is, and never reaches the run or a covered page. A control that used it comes first.
  page.addEventListener("keydown", (e) => {
    page.classList.remove("quiet");
    if (e.key !== "Escape") return;
    e.stopPropagation();
    if (!e.defaultPrevented) closeSettings();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !settingsOpen() || (e.target instanceof Node && page.contains(e.target))) return;
    e.preventDefault(); e.stopImmediatePropagation();
    closeSettings();
  }, true);
}
