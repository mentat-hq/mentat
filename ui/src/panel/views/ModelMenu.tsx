import type { Ev } from "../events";
import { byId } from "../../shared/dom";
import { saved } from "../host";
import { put } from "../store";

// STUB, lane B: the model's name under the input and its menu.
const badge = byId("modelBadge");
export function setModel(name: string): void { put((x) => { x.modelName = name; }); fitModel(); }
/** Called again when the input's width changes. */
export function fitModel(): void {}
export function onModelsList(_ev: Ev<"models_list">): void {}
export function mountModelMenu(): void { setModel(saved().model || badge.textContent); }
