import { render } from "@solidjs/web";
import { Show } from "solid-js";
import { byId, watch } from "../../shared/dom";
import type { Mode } from "../events";
import { post } from "../host";
import { put, s, v } from "../store";
import { card, syncHint } from "./Composer";
import { toggleModePop } from "./ModePop";
import { paintWelcomeGhost } from "./Welcome";

// The mode buttons, the accent the mode gives the panel, and the ghost chat switch.

export const modeBtn: Record<Mode, HTMLElement> = { ask: byId("askModeBtn"), edit: byId("editModeBtn"), auto: byId("autoModeBtn"), "shai-hulud": byId("wormModeBtn") };
const LOOK: Record<Mode, { accent: string; card: string; btn: string }> = {
  ask: { accent: "m-ask", card: "plan-mode", btn: "plan" }, edit: { accent: "m-edit", card: "edit-mode", btn: "edit" },
  auto: { accent: "m-auto", card: "auto-mode", btn: "auto" }, "shai-hulud": { accent: "m-worm", card: "worm-mode", btn: "" },
};
const MODES: Mode[] = ["ask", "edit", "auto", "shai-hulud"];
const WORM_TIP = modeBtn["shai-hulud"].dataset.tip ?? "", AUTO_TIP = modeBtn.auto.dataset.tip ?? "";
const ghost = byId("ghostSwitch");

let shownMode = "";  // last mode told to the host (the Settings tab takes its accent from it)
/** The mode changed: its button, its accent, every composer card (the worker view's too) and the host. */
export function updatePlanBtn(): void {
  const cards = document.querySelectorAll(".composer-card");
  for (const m of MODES) {
    const on = m === s.curMode, look = LOOK[m];
    modeBtn[m].className = (m === "shai-hulud" ? "worm " : "") + (on ? "active " + look.btn : "");
    document.body.classList.toggle(look.accent, on);
    for (const c of cards) c.classList.toggle(look.card, on);
  }
  if (s.curMode !== shownMode) { shownMode = s.curMode; post({ type: "mode_shown", mode: s.curMode }); }
}
export function setMode(m: Mode): void {
  if (m === "shai-hulud") { toggleModePop("worm"); return; }  // pick folders first; the agent's "mode" event switches us
  v.pickedMode = m; v.isPlan = m === "ask";
  put((x) => { x.curMode = m; });
  updatePlanBtn();
  post({ type: "set_mode", mode: m });
}

// Ghost or not is picked with the ghost in the top right corner on the new-chat screen; lit, it is the sign of a ghost
// chat. Once the first message is sent the choice is locked. A saved chat has no ghost there.
export function setIncognito(on: boolean): void {
  put((x) => { x.incognito = on; });
  syncHint();
  paintWelcomeGhost();
}

/** The preset the person made or picked, where it isn't the default. */
const own = () => (s.autoPreset && s.autoPreset.name !== "default" ? s.autoPreset : null);
const AutoLabel = () => <>Auto<Show when={own()}>{(p) => <>{" "}
  <span class={["preset", { hot: p().name === "aggressive" }]}>{p().label.length > 12 ? p().label.slice(0, 11) + "…" : p().label}</span></>}</Show></>;

export function mountModeStrip(): void {
  document.body.classList.add("m-edit");  // the mode accent before the agent reports its mode
  modeBtn.auto.textContent = "";
  render(() => <AutoLabel />, modeBtn.auto);
  watch(() => (own() ? "Auto: " + own()?.label + " preset" : s.curMode === "auto" ? "Click to pick a preset" : AUTO_TIP), (tip) => { modeBtn.auto.dataset.tip = tip; });
  watch(() => (s.wormFolders ? "Shai-Hulud loose in:\n" + s.wormFolders.join("\n") : WORM_TIP), (tip) => { modeBtn["shai-hulud"].dataset.tip = tip; });
  watch(() => s.incognito, (on) => {
    ghost.classList.toggle("on", on);
    ghost.setAttribute("aria-checked", String(on));
    byId("fsGhost").classList.toggle("on", on);
    card.classList.toggle("ghost", on);
  });
  modeBtn.ask.onclick = () => setMode("ask");
  modeBtn.edit.onclick = () => setMode("edit");
  modeBtn.auto.onclick = (e) => { if (s.curMode === "auto") { e.stopPropagation(); toggleModePop("auto"); } else setMode("auto"); };
  modeBtn["shai-hulud"].onclick = (e) => { e.stopPropagation(); toggleModePop("worm"); };
  ghost.onclick = (e) => { e.stopPropagation(); if (s.welcome) post({ type: "set_incognito", on: !s.incognito }); };
}
