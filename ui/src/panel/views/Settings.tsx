// Settings (docs/full-screen-dedicated.md): a box over the faded panel, or, where there is no room for one, a page over
// the chat and the right side. The page itself is ui/src/settings; the extension answers it.
import { flush } from "solid-js";
import { byId, watch } from "../../shared/dom";
import { corner, Place } from "../../shared/place";
import type { HostMsg } from "../../settings/messages";
import { mount, visit } from "../../settings/page";
import { pop, room, setPop } from "../../settings/store";
import { post, save, saved } from "../host";
import { input } from "./Composer";
import { sideSync } from "./FullScreen";
import { waiting } from "./Overview";
import { hidePop } from "./StepPop";

const body = document.body.classList;
const page = byId("settingsPage"), back = byId("setBack"), needs = byId("setNeeds");
let tell: ((m: HostMsg) => void) | undefined;  // the page, drawn when it is first opened
let fresh = false;                             // opened, and its values not in yet
let row = "";                                  // the row to show once the values are in

export const settingsOpen = (): boolean => body.contains("set-open");
/** As a page it hides the chat; as a box the chat stays in view behind it. */
export const settingsCover = (): boolean => settingsOpen() && !pop();

// Behind the box nothing takes a click or the keyboard.
function behind(): void {
  for (const el of document.body.children) if (el instanceof HTMLElement && el !== page && el.id !== "mTip") el.inert = settingsOpen() && pop();
}
/** The keyboard goes to the open section, or Back; its ring shows only for who came by keyboard. */
function land(): void {
  if (document.activeElement !== back) page.classList.toggle("quiet", !document.activeElement?.matches("#fsSet:focus-visible"));
  ((pop() && page.querySelector<HTMLElement>('.tab[aria-selected="true"]')) || back).focus();
}
function fit(): void {
  setPop(room.matches);
  flush();
  body.toggle("set-pop", pop());
  page.setAttribute("role", pop() ? "dialog" : "region");
  page.setAttribute("aria-modal", String(pop()));
  byId("secNav").setAttribute("aria-orientation", pop() ? "vertical" : "horizontal");
  behind();
  sideSync();
  if (settingsOpen() && !page.contains(document.activeElement)) land();
}

// The box stands in the middle of VS Code's window where mentat's tab reaches that far, else in the middle of the tab. It is
// placed once, when it opens; after that it only gives way when the tab gets too small for it (settings.css).
const place = new Place();
const mouse = (e: PointerEvent): void => {
  if (e.isTrusted) place.moved({ atX: e.screenX - window.screenX, atY: e.screenY - window.screenY, cX: e.clientX, cY: e.clientY });
};
function centre(): void {
  const size = { width: innerWidth, height: innerHeight };
  const at = corner(place.middle({ width: outerWidth, height: outerHeight }, size), { width: 700, height: 560 }, size);
  for (const [name, v] of [["--box-x", at?.x], ["--box-y", at?.y]] as const) if (v === undefined) page.style.removeProperty(name); else page.style.setProperty(name, v + "px");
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
  if (!settingsOpen()) centre();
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
  fit();
  room.addEventListener("change", fit);
  for (const type of ["pointermove", "pointerdown"] as const) window.addEventListener(type, mouse, { capture: true, passive: true });
  let ratio = devicePixelRatio;
  window.addEventListener("resize", () => { if (ratio === devicePixelRatio) place.resized(); else place.rescaled(); ratio = devicePixelRatio; });
  watch(() => [waiting() > 0, pop()] as const, ([on, box]) => {
    back.classList.toggle("needs", on);
    needs.hidden = !on;
    back.dataset.tip = box ? "Close (Esc)" : on ? "Back: mentat needs you" : "Back to chat";
    back.setAttribute("aria-label", box ? "Close" : back.dataset.tip);
  });
  back.onclick = needs.onclick = closeSettings;
  page.addEventListener("mousedown", (e) => { if (e.target === page && pop()) { e.preventDefault(); closeSettings(); } });  // beside the box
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
