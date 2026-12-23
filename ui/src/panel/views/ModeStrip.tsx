import type { Mode } from "../events";
import { post } from "../host";
import { put, s, v } from "../store";
import { syncHint } from "./Composer";
import { paintWelcomeGhost } from "./Welcome";

// STUB, lane B: the mode buttons and the ghost chat switch.
const ACCENT: Record<Mode, string> = { ask: "m-ask", edit: "m-edit", auto: "m-auto", "shai-hulud": "m-worm" };
let shownMode = "";  // last mode told to the host (the Settings tab takes its accent from it)
/** The mode changed: its accent, every composer card (the worker view's too) and the host. */
export function updatePlanBtn(): void {
  document.body.classList.remove(...Object.values(ACCENT));
  document.body.classList.add(ACCENT[s.curMode]);
  if (s.curMode !== shownMode) { shownMode = s.curMode; post({ type: "mode_shown", mode: s.curMode }); }
}
export function setMode(m: Mode): void {
  v.pickedMode = m; v.isPlan = m === "ask";
  put((x) => { x.curMode = m; });
  updatePlanBtn();
  post({ type: "set_mode", mode: m });
}
export function setIncognito(on: boolean): void { put((x) => { x.incognito = on; }); syncHint(); paintWelcomeGhost(); }
export function mountModeStrip(): void { document.body.classList.add("m-edit"); }
