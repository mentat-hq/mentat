// A chart of an answer in a tab beside the chat: what it says, its colors, and the picture (../chart/paint.ts). mentat works the numbers out
// (src/mentat/chartpage.py) each time it is opened. Until they are here the last ones stay, or an empty frame of the same size.
import { createMemo, createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import { cut, paint, tones, inOrder } from "../chart/paint";
import type { Boxes, Dots, Line, Painted, Tip } from "../chart/paint";
import { controls, outside, thinned, unjudged } from "../chart/control";
import type { Control, Plane } from "../chart/control";
import { bars, histogram, scatter } from "../chart/plain";
import { glider } from "../chart/glide";
import type { Glider, Sheet } from "../chart/glide";
import { NOTE, note } from "../chart/note";
import type { Inside } from "../chart/note";
import type { Bars, Histogram, Scatter } from "../chart/plain";
import type { Chart } from "../shared/charts";
import { nameOf } from "../shared/charts";
import { FileIcon } from "./fileicons";
import { ask } from "./host";

interface Its { title?: string; about?: string; inside?: Inside; compare?: Boxes; line?: Line; control?: Control; histogram?: Histogram; bars?: Bars; scatter?: Scatter; pick?: string; dots?: boolean; changed?: boolean; why?: string }
let kept = new Map<string, Its>();  // of the open tabs, so that going back to one shows it at once
export const forget = (key: string): void => { kept.delete(key); };
export const forgetAll = (): void => { kept = new Map(); };

const some = (n: number, one: string): string => `${n.toLocaleString("en")} ${one}${n === 1 ? "" : "s"}`;
/** Of subgroups one group is shown at a time: its place among them. */
const picked = (its: Its): number => (its.control && paired(its.control) ? Math.max(0, its.control.panels.findIndex((q) => q.name === its.pick)) : -1);
const paired = (c: Control): boolean => c.panels.some((q) => q.planes[0]?.what);
const turned = (its: Its): Control | undefined => (its.control?.group && paired(its.control) ? its.control : undefined);
const left = (c: Control): string => `${c.left_out.toLocaleString("en")} not drawn${c.left_outside ? `, ${c.left_outside.toLocaleString("en")} beyond limits` : ""}`;
const beyond = (planes: readonly Plane[]): string[] => { const n = planes.reduce((sum, q) => sum + q.beyond, 0); return n ? [`${some(n, "point")} beyond the axis`] : []; };
/** Under the title for rows of groups. */
function about(c: Control): string[] {
  return [...(c.left_out ? [`${some(c.left_out, "more group")} not drawn${c.left_outside ? `, ${c.left_outside.toLocaleString("en")} with points outside` : ""}`] : []), ...beyond(c.panels.flatMap((q) => q.planes))];
}
/** What to know about the one group that is shown, before the line that may be cut. */
function first(its: Its): string {
  const c = its.control, pick = picked(its), all = !c || pick < 0 && c.group ? [] : c.panels[Math.max(0, pick)]?.planes ?? [], few = all.filter((q) => !q.judged);
  return [...(few.length && few.length === all.length ? ["too few to judge"] : few.map(unjudged)), ...(pick < 0 ? [] : beyond(all)), ...all.map(thinned)].filter(Boolean).map((x) => x.charAt(0).toUpperCase() + x.slice(1) + ". ").join("");
}
/** Of very many readings only some are drawn. */
const thin = (d: Dots | undefined): string[] => (d && d.points.length < d.of ? [`${d.points.length.toLocaleString("en")} of ${d.of.toLocaleString("en")} readings drawn`] : []);
/** How many points of the shown charts lie outside. Those with too few to judge say so over their own chart. */
const outOf = (c: Control, pick: number): string => {
  const planes = (pick < 0 ? c.panels : c.panels.slice(pick, pick + 1)).flatMap((q) => q.planes).filter((q) => q.judged), sum = (some: readonly Plane[], of: (q: Plane) => number): string => some.reduce((n, q) => n + of(q), 0).toLocaleString("en");
  const each = [...new Set(planes.map((q) => q.what))].map((what) => { const some = planes.filter((q) => q.what === what); return `${sum(some, (q) => q.out)} of ${sum(some, (q) => q.of)}${what && ` ${what}`}`; });  // a mean and a range are no two points
  return each.length ? `${each.join(", ")} outside` : "too few points to judge";
};
/** What the colors mean, and what isn't drawn. */
function legend(its: Its): { names: [string, string][]; more: string[] } {
  if (its.control) return { names: [], more: picked(its) < 0 ? about(its.control) : [] };
  const plain = its.histogram ?? its.bars ?? its.scatter;
  if (plain) {
    const out = "beyond" in plain ? plain.beyond : 0, g = its.scatter, names = g?.group ? g.names : [], color = [...tones(names.slice(0, 4), new Set())], grey = [...names.slice(4), ...(g?.left_out ? [some(g.left_out, "more group")] : [])];
    return { names: [...color, ...(grey.length ? [[grey.join(", "), "g0"] satisfies [string, string]] : [])],
      more: [...(plain.left_out && !g ? [its.bars ? `${some(plain.left_out, "bar")} in the middle not drawn` : `${some(plain.left_out, "more group")} not drawn`] : []), ...(out ? [`${some(out, "reading")} beyond the axis`] : []), ...thin(g?.dots)] };
  }
  const { compare, line } = its, all = compare?.boxes ?? line?.lines ?? [], color = tones(all.map((x) => x.name), new Set((compare?.boxes ?? []).filter((b) => b.apart).map((b) => b.name)));
  const names = all.length > 1 ? [...color].filter(([, t]) => t !== "g0").sort(([a], [b]) => inOrder(a, b)) : [], rest = all.length - names.length, without = compare && line ? line.left_out : 0;
  const beyond = [...(compare?.beyond ? [some(compare.beyond, "reading")] : []), ...(line?.beyond ? [some(line.beyond, "point")] : [])], out = compare?.left_out ?? line?.left_out ?? 0;
  if (all.length > 1 && rest) names.push([(!names.length ? some(rest, "group") : rest > 1 ? "the others" : [...color].find(([, t]) => t === "g0")?.[0] ?? "") + (without ? `, ${without} without a line` : ""), "g0"]);
  return { names, more: [...(out ? [`${some(out, "more group")} not drawn`] : []), ...(beyond.length ? [`${beyond.join(", ")} beyond the axis`] : []), ...(its.dots ? [...thin(line?.dots), ...(line?.dots?.aside ? [`${some(line.dots.aside, "reading")} before or after the lines`] : [])] : [])] };
}

export function ChartTab(p: { chart: Chart; id: string }): JSX.Element {
  const id = untrack(() => p.id), chart = untrack(() => p.chart), file = chart.path.split("/").pop() ?? chart.path;
  const [its, setIts] = createSignal<Its>(kept.get(id) ?? {}), [tip, setTip] = createSignal<Tip | null>(null), key = createMemo(() => legend(its()));
  let box: HTMLDivElement | undefined, seen: Painted | undefined, glide: Glider | undefined, open = true;
  const draw = (smooth = true): void => {
    const now = untrack(its);
    seen = glide?.show(now.title ?? chart.head, (all) => {
      const on: Sheet = { ...all, y: NOTE, h: Math.max(0, all.h - NOTE) }, its = now.histogram ? histogram(on, now.histogram) : now.bars ? bars(on, now.bars) : now.scatter ? scatter(on, now.scatter) : now.control ? controls(on, now.control, picked(now)) : paint(on, now.compare, now.line, now.dots);
      if (!now.inside) return its;
      const out = now.control && outOf(now.control, picked(now)), over = note(all, out === undefined ? now.inside : { ...now.inside, key: out, ...(out.startsWith("too") ? { test: "" } : {}) }, now.compare ? [] : legend(now).names.filter(([, tone]) => tone !== "g0"), its);
      return { ...its, at: (x, y) => { its.at(-1, -1); return over(x, y) ?? its.at(x, y); } };
    }, smooth) ?? seen;
  };
  const show = (now: Its): void => {
    if (now.why) kept.delete(id); else kept.set(id, now);
    setIts(now); setTip(null); flush(); draw();
  };
  onSettled(() => {
    const size = new ResizeObserver(() => { setTip(null); flush(); draw(false); });
    if (box) size.observe(box);
    draw();
    void ask<Its>({ type: "chart_open", path: chart.path, what: chart.what, was: chart.was }).then((got) => {
      if (!open) return;  // closed meanwhile, or another project
      show(got.why ? got : { ...got, pick: untrack(its).pick, dots: untrack(its).dots });
    });
    return () => { open = false; size.disconnect(); glide?.end(); };
  });
  const move = (e: PointerEvent & { currentTarget: HTMLElement }): void => {
    const r = e.currentTarget.getBoundingClientRect();
    setTip(seen?.at(e.clientX - r.left, e.clientY - r.top) ?? null); flush();
  };
  return <Show when={!its().why} fallback={<div class="fv-why"><p>{its().why}</p></div>}><section class="ch" aria-label={nameOf(chart)}>
    <div class="ch-top"><div><h2>{its().title ?? chart.head}</h2><p>{its().title === undefined ? `Reading ${file}` : first(its()) + (its().about ?? "")}</p></div>
      <Show when={its().changed}><span class="ch-new" role="img" tabindex="0" aria-label={`${file} changed since the answer`} data-tip={`${file} changed since the answer`}><FileIcon name="warn" /></span></Show>
      <Show when={chart.what.chart === "compare"}><button type="button" class="fv-btn ch-dots" aria-pressed={its().dots ? "true" : "false"} data-tip="Single readings" aria-label="Single readings" disabled={!its().line?.dots} onClick={() => show({ ...its(), dots: !its().dots })}><FileIcon name="dots" /></button></Show></div>
    <div class="ch-legend"><Show when={turned(its())}>{(c) => <><span class="fv-turn" role="group" aria-label={c().group ?? ""}><For each={c().panels}>{(q, i) =>
      <button type="button" class="fv-btn" aria-pressed={picked(its()) === i() ? "true" : "false"} data-tip={cut(q.name, 64) === q.name ? undefined : q.name} aria-label={`${q.name}, ${q.planes.some((l) => l.judged) ? `${outside(q)} outside` : "too few to judge"}`} onClick={() => show({ ...its(), pick: q.name })}>{cut(q.name, 64)}<small>{q.planes.some((l) => l.judged) ? outside(q) : ""}</small></button>}</For></span><Show when={c().left_out}><em role="img" tabindex="0" aria-label={left(c())} data-tip={left(c())}>+{c().left_out.toLocaleString("en")}</em></Show></>}</Show><For each={key().names}>{([name, tone]) => <span><i class={tone} />{name}</span>}</For><For each={key().more}>{(text) => <em>{text}</em>}</For></div>
    <div class="ch-plot" onPointerMove={move} onPointerLeave={() => { seen?.at(-1, -1); setTip(null); flush(); }}><div class="ch-box" ref={(el) => { glide?.end(); box = el; glide = glider(el); }} />
      <Show when={tip()}>{(t) => <div class={["ch-tip", { says: !t().rows.length, left: t().x > (box?.clientWidth ?? 0) / 2 }]} style={{ "--x": t().x + "px", "--y": t().y + "px" }}><b>{t().head}</b>
        <For each={t().rows}>{(r) => <span><Show when={r.tone}><i class={r.tone} /></Show>{r.name}<em>{r.says}</em></span>}</For></div>}</Show></div>
  </section></Show>;
}
