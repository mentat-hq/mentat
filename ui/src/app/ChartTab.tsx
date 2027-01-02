// A chart of an answer in a tab beside the chat: what it says, its colors, and the picture (../chart/paint.ts). mentat works the numbers out
// (src/mentat/chartpage.py) each time it is opened. Until they are here the last ones stay, or an empty frame of the same size.
import { createMemo, createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import { outside } from "../chart/control";
import { cut } from "../chart/paint";
import { first, large, left, legend, picked, turned } from "../chart/view";
import type { Its } from "../chart/view";
import type { Chart } from "../shared/charts";
import { nameOf } from "../shared/charts";
import { Builder, forgetDraft, forgetDrafts, hasDraft, Ramp } from "./Builder";
import { FileIcon } from "./fileicons";
import { ask, post } from "./host";
import { many } from "./Many";
import type { Many } from "./Many";
import { fitOf, FitSwitch } from "./FitSwitch";
import { Plot } from "./Plot";
import { chartKey } from "./Tabs";

let kept = new Map<string, Its>();  // of the open tabs, so that going back to one shows it at once
/** good: it can't be opened again. */
export const forget = (key: string, good = false): void => { kept.delete(key); forgetDraft(key, good); };
export const forgetAll = (): void => { kept = new Map(); forgetDrafts(); };

/** A chart with what it says and its colors. side: which of many charts is looked at. head, waits: what stands there before its numbers are here. dots: single readings can lie over it. children: in front of its second line. */
export function Face(p: { its: Its; side: Many; name: string; head: string; waits: string; dots: boolean; show: (its: Its) => void; marks?: JSX.Element; acts?: JSX.Element; children?: JSX.Element }): JSX.Element {
  const its = (): Its => p.its, key = createMemo(() => legend(its())), side = untrack(() => p.side), face = createMemo<Its>(() => large(side.its()) ?? its());
  return <section class="ch" aria-label={p.name}>
    <div class="ch-top"><div><h2>{face().title ?? p.head}</h2><p>{p.children}{its().title === undefined ? p.waits : first(face()) + (face().about ?? "")}</p></div>
      {p.marks}
      <Show when={p.dots}><button type="button" class="fv-btn ch-dots" aria-pressed={its().dots ? "true" : "false"} data-tip="Single readings" aria-label="Single readings" disabled={!(its().split?.tiles[0] ?? its()).line?.dots} onClick={() => p.show({ ...its(), dots: !its().dots })}><FileIcon name="dots" /></button></Show>
      {p.acts}</div>
    <div class="ch-legend"><Show when={its().split}>{(s) => <span class="ch-many" role="group" aria-label={`One chart per ${s().of}`}><side.Bar /></span>}</Show><Show when={turned(its())}>{(c) => <><span class="fv-turn" role="group" aria-label={c().group ?? ""}><For each={c().panels}>{(q, i) =>
      <button type="button" class="fv-btn" aria-pressed={picked(its()) === i() ? "true" : "false"} data-tip={cut(q.name, 64) === q.name ? undefined : q.name} aria-label={`${q.name}, ${q.planes.some((l) => l.judged) ? `${outside(q)} outside` : "too few to judge"}`} onClick={() => p.show({ ...its(), pick: q.name })}>{cut(q.name, 64)}<small>{q.planes.some((l) => l.judged) ? outside(q) : ""}</small></button>}</For></span><Show when={c().left_out}><em role="img" tabindex="0" aria-label={left(c())} data-tip={left(c())}>+{c().left_out.toLocaleString("en")}</em></Show></>}</Show><Ramp of={key().key} /><For each={key().names}>{([name, tone]) => <span><i class={tone} />{name}</span>}</For><For each={key().more}>{(text) => <em>{text}</em>}</For></div>
    <Plot its={side.its()} label={p.head} drawn={side.drawn} pick={side.pick} />
  </section>;
}

/** Which fit the person has switched to, as long as its tab is open. */
const refitted = (its: Its): string | undefined => fitOf(its)?.kind;

/** A chart without a kind is a new one of its file: it begins in the builder, and ends with it. */
export function ChartTab(p: { chart: Chart; id: string; end: () => void }): JSX.Element {
  const id = untrack(() => p.id), chart = untrack(() => p.chart), end = untrack(() => p.end), fresh = !chart.what.chart, file = chart.path.split("/").pop() ?? chart.path;
  const [its, setIts] = createSignal<Its>(kept.get(id) ?? {}), [building, setBuilding] = createSignal(fresh || hasDraft(id)), side = many(its);
  const what = createMemo<Chart["what"]>(() => ({ ...chart.what, ...(refitted(its()) !== undefined && { fit: refitted(its()) }) }));
  let open = true, asking = 0;
  const show = (now: Its): void => {
    if (now.why) kept.delete(id); else kept.set(id, now);
    setIts(now); flush();
  };
  const load = (now: Chart["what"]): void => {
    const mine = ++asking;
    void ask<Its>({ type: "chart_open", path: chart.path, what: now, was: chart.was, step: chart.step, made: chart.made }).then((got) => {
      if (!open || mine !== asking) return;  // closed meanwhile, or another project, or switched once more
      show(got.why ? got : { ...got, pick: untrack(its).pick, dots: untrack(its).dots });
    });
  };
  onSettled(() => {
    if (fresh) return undefined;
    load(untrack(what));
    return () => { open = false; };
  });
  return <Show when={!building()} fallback={<Builder id={id} chart={{ ...chart, what: untrack(what) }} its={untrack(its)} leave={(made) => {
    if (!fresh) { setBuilding(false); flush(); }
    if (made) { kept.set(chartKey(made.chart), { ...made.its, builder: true }); post({ type: "chart_show", chart: made.chart }); post({ type: "chart_made", chart: made.chart }); }
    if (fresh) end(); else if (!made) document.querySelector<HTMLElement>(".ch-pen")?.focus();
  }} />}><Show when={!its().why} fallback={<div class="fv-why"><p>{its().why}</p></div>}><Face its={its()} side={side} show={show} name={nameOf(chart)} head={chart.head} waits={`Reading ${file}`} dots={chart.what.chart === "compare"}
    marks={<Show when={its().changed}><span class="ch-new" role="img" tabindex="0" aria-label={`${file} changed since the answer`} data-tip={`${file} changed since the answer`}><FileIcon name="warn" /></span></Show>}
    acts={<><FitSwitch its={its()} set={(fit) => load({ ...chart.what, fit: fit || "least squares" })} /><Show when={its().builder}><button type="button" class="fv-btn ch-pen" data-tip="Change this chart" aria-label="Change this chart" onClick={() => { setBuilding(true); flush(); }}><FileIcon name="pen" /></button></Show></>} /></Show></Show>;
}
