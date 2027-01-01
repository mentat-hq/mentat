// The switch of a scatter plot between least squares and the line for two readings of one thing (src/mentat/erg/fit.py). Dimmed where that line would mean nothing.
import { createMemo, Show } from "solid-js";
import type { JSX } from "@solidjs/web";
import type { Fit } from "../chart/plain";
import type { Its } from "../chart/view";
import { FileIcon } from "./fileicons";

/** Of charts side by side one that can change is enough. */
export function fitOf(its: Its): Fit | undefined {
  const all = (its.split?.tiles ?? [its]).flatMap((t) => t.scatter?.fit ?? []);
  return all.find((f) => !f.no) ?? all[0];
}
export function FitSwitch(p: { its: Its; always?: boolean; set: (fit: "" | "orthogonal") => void }): JSX.Element {
  const fit = createMemo(() => fitOf(p.its)), on = (): boolean => fit()?.kind === "orthogonal", no = (): string => (on() ? "" : fit()?.no ?? "Needs a scatter of numbers");
  return <Show when={p.always || fit()}><button type="button" class="fv-btn ch-dots ch-fit" aria-pressed={on() ? "true" : "false"} aria-disabled={no() ? "true" : "false"} aria-label="Orthogonal fit" data-tip={no() || (on() ? "Least squares fit" : "Orthogonal fit")}
      onClick={() => { if (!no()) p.set(on() ? "" : "orthogonal"); }}><FileIcon name="fit" /></button></Show>;
}
