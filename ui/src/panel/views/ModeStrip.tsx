import { render } from "@solidjs/web";
import { createSignal, Show } from "solid-js";
import { byId, watch } from "../../shared/dom";
import type { Mode } from "../events";
import { post } from "../host";
import { put, s, v } from "../store";
import { card, syncHint } from "./Composer";
import { toggleModePop } from "./ModePop";
import { paintWelcomeGhost } from "./Welcome";

// The mode buttons, the accent the mode gives the panel, and the ghost chat switch.

export const modeBtn: Record<Mode, HTMLElement> = { ask: byId("askModeBtn"), edit: byId("editModeBtn"), auto: byId("autoModeBtn"), "hands-off": byId("handsOffModeBtn") };
const LOOK: Record<Mode, { accent: string; card: string; btn: string }> = {
  ask: { accent: "m-ask", card: "plan-mode", btn: "plan" }, edit: { accent: "m-edit", card: "edit-mode", btn: "edit" },
  auto: { accent: "m-auto", card: "auto-mode", btn: "auto" }, "hands-off": { accent: "m-hands-off", card: "hands-off-mode", btn: "" },
};
const MODES: Mode[] = ["ask", "edit", "auto", "hands-off"];
const HANDS_OFF_TIP = modeBtn["hands-off"].dataset.tip ?? "", AUTO_TIP = modeBtn.auto.dataset.tip ?? "";
const ghost = byId("ghostSwitch");

/** The mode changed: its button, its accent, every composer card (the worker view's too). */
export function updatePlanBtn(): void {
  const cards = document.querySelectorAll(".composer-card");
  for (const m of MODES) {
    const on = m === s.curMode, look = LOOK[m];
    modeBtn[m].className = (m === "hands-off" ? "hands-off " : "") + (on ? "active " + look.btn : "");
    document.body.classList.toggle(look.accent, on);
    for (const c of cards) c.classList.toggle(look.card, on);
  }
}
export function setMode(m: Mode): void {
  if (m === "hands-off") { toggleModePop("hands-off"); return; }  // pick folders first; the agent's "mode" event switches us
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

/** The eye: does VS Code's editor follow mentat's edits? A dot says that an edit waits, because the person uses the editor. Null: no edit yet. */
export const [following, setFollowing] = createSignal<{ on: boolean; dot: boolean } | null>(null);
const Eye = () =>
  <Show when={following()}>{(f) => {
    const tip = () => (f().dot ? "Show the new edit" : f().on ? "Stop showing edits" : "Show edits as they happen");
    return <button class={["st-btn on eye", { open: f().on, late: f().dot }]} data-tip={tip()} aria-label={tip()} aria-pressed={f().on ? "true" : "false"} onClick={() => post({ type: "follow" })}>
      <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M1.6 8S4 3.6 8 3.6 14.4 8 14.4 8 12 12.4 8 12.4 1.6 8 1.6 8z" /><circle cx="8" cy="8" r="2" /></svg>
    </button>;
  }}</Show>;

export function mountModeStrip(): void {
  document.body.classList.add("m-edit");  // the mode accent before the agent reports its mode
  modeBtn.auto.textContent = "";
  render(() => <AutoLabel />, modeBtn.auto);
  render(() => <Eye />, byId("followEye"));
  watch(() => (own() ? "Auto: " + own()?.label + " preset" : s.curMode === "auto" ? "Click to pick a preset" : AUTO_TIP), (tip) => { modeBtn.auto.dataset.tip = tip; });
  watch(() => (s.handsOffFolders ? "Hands-off in:\n" + s.handsOffFolders.join("\n") : HANDS_OFF_TIP), (tip) => { modeBtn["hands-off"].dataset.tip = tip; });
  watch(() => s.incognito, (on) => {
    ghost.classList.toggle("on", on);
    ghost.setAttribute("aria-checked", String(on));
    byId("fsGhost").classList.toggle("on", on);
    card.classList.toggle("ghost", on);
  });
  modeBtn.ask.onclick = () => setMode("ask");
  modeBtn.edit.onclick = () => setMode("edit");
  modeBtn.auto.onclick = (e) => { if (s.curMode === "auto") { e.stopPropagation(); toggleModePop("auto"); } else setMode("auto"); };
  modeBtn["hands-off"].onclick = (e) => { e.stopPropagation(); toggleModePop("hands-off"); };
  ghost.onclick = (e) => { e.stopPropagation(); if (s.welcome) post({ type: "set_incognito", on: !s.incognito }); };
}
