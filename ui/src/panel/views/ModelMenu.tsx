import { render } from "@solidjs/web";
import { Show } from "solid-js";
import { ModelIcon } from "../../shared/chat";
import { byId, watch } from "../../shared/dom";
import type { Ev } from "../events";
import { saved } from "../host";
import { put, s } from "../store";

// The model's name under the input. It is only a label (issue 832): the model is picked in Settings.

const badge = byId("modelBadge");
export function setModel(name: string): void { put((x) => { x.modelName = name; }); fitModel(); }

/** A name that does not fit loses its registry and owner first, then the middle: the tag always shows. The tooltip has
 *  it in full. Called again when the input's width changes. */
export function fitModel(): void {
  const name = s.modelName, at = name.lastIndexOf(":"), cut = at > name.lastIndexOf("/") ? at : name.length;
  const part = (cls: string, text: string) => { const e = document.createElement("span"); e.className = cls; e.textContent = text; return e; };
  const stem = part("mn-stem", name.slice(0, cut));
  badge.replaceChildren(stem, part("mn-tag", name.slice(cut)));
  // Fractions of a pixel count: scrollWidth rounds, and VS Code then cuts the name itself and leaves a gap.
  const text = document.createRange();
  const over = () => { text.selectNodeContents(stem); return text.getBoundingClientRect().width > stem.getBoundingClientRect().width + 0.05; };
  if (over()) stem.textContent = name.slice(name.lastIndexOf("/", cut) + 1, cut);
  for (let t = stem.textContent; t.length > 1 && over();) { t = t.slice(0, -1); stem.textContent = t + "…"; }
}
/** The menu is gone (PR 861); this goes with the message's name in events.json. */
export function onModelsList(_ev: Ev<"models_list">): void {}

export function mountModelMenu(): void {
  const pill = byId("serverBtn");
  render(() => <Show when={s.modelName}><ModelIcon name={s.modelName} /></Show>, byId("modelIconEl"));
  watch(() => s.modelName, (name) => { pill.dataset.tip = name; });
  setModel(saved().model || "");
}
