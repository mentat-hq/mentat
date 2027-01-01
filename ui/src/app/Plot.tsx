// The picture of a chart and the words under the pointer, for the chart tab and the Chart Builder. New numbers glide in.
import { createEffect, createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import { glider } from "../chart/glide";
import type { Glider } from "../chart/glide";
import type { Painted, Tip } from "../chart/paint";
import { draw, large } from "../chart/view";
import type { Its } from "../chart/view";

export function Plot(p: { its: Its; label: string; drawn?: (its: Painted) => void; pick?: (name: string) => void }): JSX.Element {
  const [tip, setTip] = createSignal<Tip | null>(null), [cell, setCell] = createSignal("");
  let box: HTMLDivElement | undefined, seen: Painted | undefined, glide: Glider | undefined, drawn = "";
  const size = (): string => `${box?.clientWidth} ${box?.clientHeight}`;
  const show = (now: Its, smooth: boolean): void => {
    setTip(null); flush();
    drawn = size();
    seen = glide?.show(large(now)?.title ?? now.title ?? untrack(() => p.label), (on) => draw(on, now), smooth) ?? seen;
    if (seen) p.drawn?.(seen);
  };
  createEffect(() => p.its, (now) => { queueMicrotask(() => show(now, true)); });
  onSettled(() => {
    // it also reports once at the start: by then a quick answer may be gliding in already
    const watch = new ResizeObserver(() => { if (size() !== drawn) show(untrack(() => p.its), false); });
    if (box) watch.observe(box);
    return () => { watch.disconnect(); glide?.end(); glide = undefined; };
  });
  const over = (e: MouseEvent & { currentTarget: HTMLElement }): string => { const r = e.currentTarget.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; return seen?.page?.cells.find((c) => x >= c.x && x <= c.x + c.w && y >= c.y && y <= c.y + c.h)?.name ?? ""; };
  const move = (e: PointerEvent & { currentTarget: HTMLElement }): void => {
    const r = e.currentTarget.getBoundingClientRect();
    setCell(over(e)); setTip(seen?.at(e.clientX - r.left, e.clientY - r.top) ?? null); flush();
  };
  return <div class={["ch-plot", { opens: cell() !== "" }]} onPointerMove={move} onClick={(e) => { const name = over(e); if (name) { setCell(""); setTip(null); p.pick?.(name); } }} onPointerLeave={() => { seen?.at(-1, -1); setTip(null); setCell(""); flush(); }}><div class="ch-box" ref={(el) => { glide?.end(); box = el; glide = glider(el); }} />
    <Show when={tip()}>{(t) => <div class={["ch-tip", { says: !t().rows.length, left: t().x > (box?.clientWidth ?? 0) / 2 }]} style={{ "--x": t().x + "px", "--y": t().y + "px" }}><b>{t().head}</b>
      <For each={t().rows}>{(r) => <span><Show when={r.tone}><i class={r.tone} /></Show>{r.name}<em>{r.says}</em></span>}</For></div>}</Show></div>;
}
