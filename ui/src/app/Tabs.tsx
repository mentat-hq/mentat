// The files that are open beside the chat, one tab each. A file that was only looked at has the one tab that the next file
// takes over (its name leans); it stays once the person types in it or clicks twice. The order never changes by itself.
import { createSignal, flush, For, onSettled, Show } from "solid-js";
import type { JSX } from "@solidjs/web";
import { nameOf as chartName } from "../shared/charts";
import type { Chart } from "../shared/charts";
import { analysisName } from "./analyses";
import { pick } from "./Dialogs";
import { typedIn } from "./Editor";
import { FileIcon } from "./fileicons";
import { TypeIcon } from "./filetypes";

export type View = "file" | "change" | "chart" | "copy";
/** card: the approval whose change this is. chart: what a chart's tab shows; its path is no file's (chartKey). */
export interface Tab { path: string; view: View; card: string; keep: boolean; chart?: Chart }
/** What stands for a chart where a file has its path. No path holds a NUL, so it can't be one. */
export const chartKey = (c: Chart): string => "\0" + JSON.stringify([c.path, c.what, c.step, c.made]);
const MOST = 10;

const [tabs, setTabs] = createSignal<readonly Tab[]>([]);
export const openTabs = tabs;
let used: string[] = [];  // paths, the one used last at the end
let shut: Tab[] = [];  // closed ones, to open again
export const tabOf = (path: string): Tab | undefined => tabs().find((t) => t.path === path);

/** This file is the one shown now. */
export function show(path: string, view: View, card: string, stays = false, chart?: Chart): void {
  const was = tabOf(path);
  if (was) { if (was.view !== view || was.card !== card || was.chart !== chart) setTabs((all) => all.map((t) => (t === was ? { ...t, view, card, chart } : t))); }
  else {
    const next: Tab = { path, view, card, keep: stays, chart }, looked = stays ? undefined : tabs().find((t) => !t.keep);
    if (looked) { used = used.filter((p) => p !== looked.path); setTabs((all) => all.map((t) => (t === looked ? next : t))); }
    else {
      const old = tabs().length < MOST ? undefined : used.find((p) => !typedIn(p));
      if (old) take(old);
      setTabs((all) => [...all, next]);
    }
  }
  used = [...used.filter((p) => p !== path), path];
  flush();
}
export function keep(path: string): void {
  if (tabOf(path)?.keep !== false) return;
  setTabs((all) => all.map((t) => (t.path === path ? { ...t, keep: true } : t)));
  flush();
}
/** Takes a tab away. The one to show instead, if this was shown: the one used before it. */
export function take(path: string): Tab | undefined {
  const t = tabOf(path);
  if (t) shut = [...shut.filter((s) => s.path !== path), t].slice(-MOST);
  used = used.filter((p) => p !== path);
  setTabs((all) => all.filter((x) => x !== t)); flush();
  return tabOf(used.at(-1) ?? "");
}
/** For good: nothing opens it again. */
export function discard(path: string): Tab | undefined { const next = take(path); shut = shut.filter((s) => s.path !== path); return next; }
export const lastUsed = (): Tab | undefined => tabOf(used.at(-1) ?? "");
/** The one used before the one that is shown. */
export const usedBefore = (): Tab | undefined => tabOf(used.at(-2) ?? "");
/** The one closed last, once. */
export function takeBack(): Tab | undefined {
  const t = shut.at(-1);
  shut = shut.slice(0, -1);
  if (t) show(t.path, t.view, "", true, t.chart);
  return t && tabOf(t.path);
}
export function beside(path: string, step: number): Tab | undefined {
  const all = tabs(), i = all.findIndex((t) => t.path === path);
  return all[(i + step + all.length) % all.length];
}
/** Another project, or the ones from before a reload. */
export function setAll(all: readonly Tab[]): void { used = all.map((t) => t.path); shut = []; setTabs(all); flush(); }

const nameOf = (path: string): string => { const c = tabOf(path)?.chart; return c ? chartName(c) : analysisName(path) || path.split(/[\\/]/).pop() || path; };
/** The name, with its folder where another tab has the same one. */
function label(path: string): string {
  const name = nameOf(path);
  return !tabOf(path)?.chart && tabs().some((t) => t.path !== path && nameOf(t.path) === name) ? path.split(/[\\/]/).slice(-2).join("/") : name;
}

/** One line, moved only as far as it takes to see the shown tab. */
export const Tabs = (p: { on: string; gone: (path: string) => boolean; tip: (path: string) => string; go: (t: Tab) => void; close: (path: string) => void; children: JSX.Element }): JSX.Element => {
  let row: HTMLDivElement | undefined;
  const [more, setMore] = createSignal(0);
  const fit = (): void => {
    const shown = row?.querySelector<HTMLElement>("[aria-selected=true]");
    if (!row || !shown) return;
    const from = shown.offsetLeft, to = from + shown.offsetWidth;
    if (from < row.scrollLeft) row.scrollLeft = from; else if (to > row.scrollLeft + row.clientWidth) row.scrollLeft = to - row.clientWidth;
    const { left, right } = row.getBoundingClientRect();
    setMore([...row.children].filter((el) => { const r = el.getBoundingClientRect(); return r.left < left - 1 || r.right > right + 1; }).length);
  };
  onSettled(() => {
    if (!row) return undefined;
    const size = new ResizeObserver(fit), change = new MutationObserver(fit);
    size.observe(row); change.observe(row, { childList: true, subtree: true, characterData: true, attributeFilter: ["aria-selected"] });
    return () => { size.disconnect(); change.disconnect(); };
  });
  const list = async (): Promise<void> => {
    const [path] = await pick({ title: "Open files", items: tabs().map((t) => ({ value: t.path, icon: "file", label: nameOf(t.path), about: t.chart ? t.chart.path : t.path.split(/[\\/]/).slice(0, -1).join("/"), on: t.path === p.on })) }) ?? [];
    const t = tabOf(path ?? "");
    if (t) p.go(t);
  };
  const key = (e: KeyboardEvent, t: Tab): void => {
    const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0, to = step ? beside(t.path, step) : t;
    if (e.ctrlKey || e.altKey || e.metaKey || !to || !(step || e.key === "Enter" || e.key === "Delete")) return;
    e.preventDefault(); e.stopPropagation();
    if (e.key === "Delete") { p.close(t.path); return; }
    p.go(to);
    if (step) row?.querySelector<HTMLElement>("[aria-selected=true]")?.focus();
  };
  return <div class="fv-head">
    <div class="fv-tabs" role="tablist" aria-label="Open files" ref={(el) => { row = el; }}>
      <For each={tabs()}>{(t) => {
        const on = (): boolean => t.path === p.on;
        return <div class={["fv-tab", { look: !t.keep, gone: p.gone(t.path), typed: typedIn(t.path) }]} role="tab" tabindex={on() ? "0" : "-1"} aria-selected={on() ? "true" : "false"} aria-label={nameOf(t.path) + (typedIn(t.path) ? ", not saved yet" : "")} data-tip={t.chart ? t.chart.path : p.tip(t.path)}
          onClick={() => { if (!on()) p.go(t); }} onDblClick={() => keep(t.path)} onAuxClick={(e) => { if (e.button === 1) { e.preventDefault(); p.close(t.path); } }} onKeyDown={(e) => key(e, t)}>
          <Show when={t.chart} fallback={<Show when={analysisName(t.path)} fallback={<TypeIcon path={t.path} />}><span class="fv-ic"><FileIcon name="histogram" /></span></Show>}><span class="fv-ic"><FileIcon name="chart" /></span></Show><span data-name={label(t.path)}><bdi>{label(t.path)}</bdi></span>
          <button type="button" tabindex="-1" aria-label={"Close " + nameOf(t.path)} onClick={(e) => { e.stopPropagation(); p.close(t.path); }}><i class={["ed-dot", { on: typedIn(t.path) }]} /><FileIcon name="close" /></button>
        </div>;
      }}</For>
    </div>
    <button type="button" class={["fv-btn fv-more", { none: !more() }]} disabled={!more()} aria-label={`${more()} more open files`} data-tip="All open files" onClick={() => void list()}><Show when={more()}>{(n) => <>+{n()}</>}</Show></button>
    {p.children}
  </div>;
};
