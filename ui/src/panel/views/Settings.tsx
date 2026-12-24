// Settings, a page of the panel (docs/full-screen-dedicated.md): over the chat, and in full screen over the right side
// too, with the chats on the left still there. The page itself is ui/src/settings; the extension answers it.
import { byId, watch } from "../../shared/dom";
import type { HostMsg } from "../../settings/messages";
import { mount, visit } from "../../settings/page";
import { post, save, saved } from "../host";
import { input } from "./Composer";
import { sideSync } from "./FullScreen";
import { waiting } from "./Overview";
import { hidePop } from "./StepPop";

const body = document.body.classList;
const page = byId("settingsPage"), back = byId("setBack");
let tell: ((m: HostMsg) => void) | undefined;  // the page, drawn when it is first opened
let row = "";                                  // the row to show once the values are in

export const settingsOpen = (): boolean => body.contains("set-open");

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
  sideSync();
  visit();
  post({ type: "settings", msg: { type: "ready" } });  // the values as they are now
  back.focus();
}
/** Back to the same chat: what was typed, its place and its run never changed. */
export function closeSettings(): void {
  if (!settingsOpen()) return;
  body.remove("set-open");
  sideSync();
  input.focus();
}
export function onSettings(m: HostMsg): void {
  tell?.(m);
  if (m.type !== "state" || !row) return;
  tell?.({ type: "focus", key: row });
  row = "";
}

export function mountSettings(): void {
  watch(() => waiting() > 0, (on) => {
    back.classList.toggle("needs", on);
    back.dataset.tip = on ? "Back: mentat needs you" : "Back to chat";
    back.setAttribute("aria-label", back.dataset.tip);
  });
  back.onclick = closeSettings;
  // Esc goes back, wherever the keyboard is, and never reaches the run or a covered page. A control that used it comes first.
  page.addEventListener("keydown", (e) => {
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
