// Before a script beside a saved analysis runs for the first time: what it reads, and all of its text. Only a click on its button says yes
// (src/mentat/analysispage.py, _script). Names and text come from the file, which may be a stranger's: they are only ever text here. Before a query: QueryPage.tsx.
import { createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import { run } from "./analyses";
import type { Analysis, Script } from "./analyses";
import { FileIcon } from "./fileicons";
import type { FileIconName } from "./fileicons";

const LINE = 19;  // px, as in analysis.css
const SLIP = 300;  // ms after which a click is meant for what stands here now
export const Fact = (p: { icon: FileIconName; says: string }): JSX.Element => <span><FileIcon name={p.icon} /><bdi>{p.says}</bdi></span>;

/** A click on a button that stood there long enough to be read, not one meant for what was there before, or a page's own. */
export const meant = (e: MouseEvent, since: number): boolean => e.isTrusted && e.detail <= 1 && performance.now() - since >= SLIP;

/** What the person says yes to, line by line, and how much of it is below. */
function Lines(p: { name: string; of: Script["code"]; open: boolean }): JSX.Element {
  const [more, setMore] = createSignal(0);
  let box: HTMLDivElement | undefined;
  const below = (): void => { setMore(box?.clientHeight ? Math.floor((box.scrollHeight - box.clientHeight - box.scrollTop) / LINE) : 0); flush(); };
  onSettled(() => { const size = new ResizeObserver(below); if (box) size.observe(box); return () => size.disconnect(); });
  return <div class={["an-query", { shut: !p.open }]} ref={(el) => { box = el; }} tabindex="0" role="group" aria-label={p.name} onScroll={below}><For each={p.of}>{(one) => <><Show when={one.name}><b>{one.name}</b></Show><For each={one.lines}>{(line) => <pre>{line}</pre>}</For></>}</For>
    <Show when={more()}><button type="button" class="an-more" onClick={() => { if (box) box.scrollTop = box.scrollHeight; }}><FileIcon name="fold" />{more()} more {more() === 1 ? "line" : "lines"}</button></Show></div>;
}

/** The script is one click away. No key says yes, since Enter in an input above runs the analysis. */
export function RunScript(p: { of: Analysis; its: Script }): JSX.Element {
  const { of, its } = untrack(() => ({ of: p.of, its: p.its })), since = performance.now(), [open, setOpen] = createSignal(false);
  return <section class="an-sign an-script" aria-label={`Run ${its.name}?`}>
    <div class="an-to"><h2><bdi>{its.name}</bdi></h2><button type="button" class="fv-btn" aria-pressed={open() ? "true" : "false"} aria-label="The script" data-tip="The script" onClick={() => { setOpen((was) => !was); flush(); }}><FileIcon name="find" /></button></div>
    <p class="an-facts"><Fact icon="eye" says={its.reads.join(", ") || "no files"} /><Fact icon="offline" says="no internet" /></p>
    <div class="an-way"><button type="button" class="yn" aria-label="Don't run it" data-tip="Don't run it" onClick={() => of.set({ script: undefined, yes: [] })}><FileIcon name="close" /></button>
      <button type="button" class="yn yes" onClick={(e) => { if (meant(e, since)) void run(of, [], true, { database: its.name, mark: its.mark }); }}><FileIcon name="run" /><span class="yn-word">Run script</span></button></div>
    <Lines name="The script" of={its.code} open={open()} />
  </section>;
}
