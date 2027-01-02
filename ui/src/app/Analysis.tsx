// A saved analysis (NAME.mentat) in the column beside the chat: its inputs, its charts, and what they were made from. Run and Stop stand in the path's
// row (Files.tsx). Names, questions and sentences come from the file, which may be anyone's: they are only ever text here.
import { createEffect, createMemo, createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import { LIST, analysisOf, footOf, formAt, isList, lacking, openIt, others, queryShown, run, screens, stop, tooLong } from "./analyses";
import { changed, filters, keyOf, plain, words } from "./asking";
import type { Analysis, Drawn, Input } from "./analyses";
import { Face } from "./ChartTab";
import { Turning } from "./Copying";
import { pick } from "./Dialogs";
import { FileIcon } from "./fileicons";
import { ListBox } from "./ListBox";
import { many } from "./Many";
import { QueryPage } from "./QueryPage";
import { meant, RunScript } from "./RunScript";

const named = (name: string): number => name.length * 8 + 198;  // px that a box takes with its name, where the query can have filters
const AROUND = 122;  // px of that row for its edges and the button to the query

/** "1:05" since the run began, once it goes on for 10 seconds without a number to show. */
function Far(p: { of: Analysis; large?: boolean }): JSX.Element {
  const [time, setTime] = createSignal(Date.now()), s = (): number => Math.floor((time() - p.of.now().since) / 1000);
  onSettled(() => { const each = window.setInterval(() => { setTime(Date.now()); flush(); }, 1000); return () => clearInterval(each); });
  const big = (): string => p.of.now().far.big || (s() >= 10 ? `${Math.floor(s() / 60)}:${String(s() % 60).padStart(2, "0")}` : "");
  return <span class={p.large ? "cp-wait" : "an-say"} role="status" aria-label="Running"><Turning /><b>{big()}</b><span>{p.of.now().far.line}</span></span>;
}
/** Run, and Stop in its place. How far a run is stands beside them while the charts of the last one are still there. */
export function RunIt(p: { tab: string; path: string; keep: () => void }): JSX.Element {
  const a = untrack(() => analysisOf(p.tab, p.path)), now = a.now, can = (): boolean => Boolean(now().holds && !now().holds?.missing && !now().holds?.open.length && !tooLong(now()));
  /** With the query in sight this click is the yes to it. */
  const press = (e: MouseEvent): void => { const s = untrack(now), f = untrack(() => queryShown(s)) ? formAt(s) : undefined; p.keep(); void run(a, [], true, f && !f.signs && a.seen && meant(e, a.seen) ? { database: f.database, mark: f.mark } : undefined); };
  const ready = (): boolean => can() && queryShown(now()) && !formAt(now())?.signs;
  return <><Show when={now().late && now().ran}><Far of={a} /></Show>
    <button type="button" class={["fv-btn an-run", { ready: ready() }]} disabled={!can() && !now().late} aria-label={now().late ? "Stop" : "Run"} data-tip={now().late ? "Stop" : "Run"} onClick={(e) => { if (now().late) stop(a); else press(e); }}><FileIcon name={now().late ? "stop" : "run"} /></button></>;
}

/** One box. Enter runs it, leaving it or choosing looks whether the charts are already there for it. */
function Box(p: { input: Input; of: Analysis; look: () => void; keep: () => void }): JSX.Element {
  const { input, of } = untrack(() => ({ input: p.input, of: p.of })), value = (): string => of.now().typed[input.name] ?? "";
  const put = (v: string): void => of.set({ typed: { ...untrack(of.now).typed, [input.name]: v } });
  const choose = async (): Promise<void> => {
    const [v] = await pick({ title: input.ask, items: input.choices.map((c) => ({ value: c, label: c, on: c === untrack(value) })) }) ?? [];
    if (v !== undefined) { put(v); p.look(); }
  };
  return <Show when={input.choices.length} fallback={<label><span>{input.ask}</span><input type="text" class={input.type} spellcheck="false" autocomplete="off" value={value()} onInput={(e) => put(e.currentTarget.value)} onChange={() => p.look()}
    onKeyDown={(e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); p.keep(); void run(of, [], true); } }} /></label>}>
    <span class="an-ask"><span>{input.ask}</span><button type="button" class="an-box" style={{ "--longest": String(Math.max(0, ...input.choices.map((c) => c.length))) }} aria-label={`${input.ask}: ${value()}`} onClick={() => void choose()}><span>{value()}</span><FileIcon name="fold" /></button></span></Show>;
}

/** title: the file's name for it, where there are several. */
function One(p: { of: Analysis; name: string; several: boolean }): JSX.Element {
  const title = (): string => p.of.now().ran?.titles[p.name] ?? p.of.now().holds?.charts[p.name] ?? p.name, its = (): Drawn => p.of.now().ran?.charts[p.name] ?? {}, wrong = (): string => p.of.now().ran?.wrong[p.name] ?? "";
  const show = (next: Drawn): void => { const { ran } = untrack(p.of.now); if (ran) p.of.set({ ran: { ...ran, charts: { ...ran.charts, [p.name]: next } } }); };
  return <Show when={!wrong() && its().text === undefined} fallback={<section class="ch an-text" aria-label={title()}><h2>{its().title ?? title()}</h2><Show when={wrong()} fallback={<pre tabindex="0">{its().text}</pre>}><p>{wrong()}</p></Show></section>}>
    <Face its={its()} side={many(its)} show={show} name={title()} head={title()} waits="" dots={Boolean(its().compare ?? its().split?.tiles[0]?.compare)}><Show when={p.several && its().title !== undefined}><b>{title()}</b></Show></Face></Show>;
}

/** tab: its path as the tab has it. path: as mentat names it. fails: it can't be read as an analysis. */
export function AnalysisView(p: { tab: string; path: string; fails: (why: string) => void; keep: () => void; at: (again: () => void) => void }): JSX.Element {
  const a = untrack(() => analysisOf(p.tab, p.path)), now = a.now, [box, setBox] = createSignal({ w: 0, h: 0 }), [told, setTold] = createSignal("");
  let area: HTMLDivElement | undefined;
  const holds = createMemo(() => now().holds), pages = createMemo(() => { const { w, h } = box(); return w ? screens(holds()?.pages ?? [], w, h) : []; }, { equals: (x, y) => JSON.stringify(x) === JSON.stringify(y) });  // another size alone draws no chart anew
  const at = createMemo(() => Math.max(0, pages().findIndex((s) => s.rows.flat().includes(now().first)))), page = createMemo(() => pages()[at()]), shown = createMemo(() => page()?.rows.flat() ?? []);
  const old = (): boolean => now().late || others(now()).length > 0, empty = (): boolean => !now().ran;
  const asking = createMemo(() => queryShown(now())), on = createMemo(() => now().filters.filter((f) => filters(f) || now().ran?.filters.some((r) => filters(r) && keyOf(r.table, r.as) === keyOf(f.table, f.as))));  // one that is emptied keeps its box until the next run
  const shownFilters = createMemo(() => { let room = box().w - AROUND - (holds()?.inputs ?? []).reduce((sum, i) => sum + named(i.ask), 0); return on().filter((f) => (room -= named(f.name)) >= 0); }), hidden = (): number => on().length - shownFilters().length;
  const look = (): void => { void run(a, untrack(shown), false); };
  const open = (): void => { void openIt(untrack(() => p.tab), a, (why) => p.fails(why)); };
  // what is small or kept is there without a click, a page at a time
  createEffect(() => { const s = now(); return Boolean(holds() && !s.busy && !s.waits && !s.why && lacking(s, shown()).length); }, (need) => { if (need) queueMicrotask(look); });
  const busy_ = createMemo(() => now().busy);  // an effect runs again for the same value
  createEffect(busy_, (busy) => { if (!busy) queueMicrotask(open); });  // also after a run: a file may have changed meanwhile
  onSettled(() => {
    const size = new ResizeObserver(() => { if (area?.clientWidth) { setBox({ w: area.clientWidth, h: area.clientHeight }); flush(); } });
    if (area) size.observe(area);
    untrack(() => p.at(open));
    return () => size.disconnect();
  });
  const go = (by: number): void => { const name = untrack(pages)[untrack(at) + by]?.rows.flat()[0]; if (name) a.set({ first: name, waits: untrack(now).waits && !untrack(now).ran }); };
  const lists = (): { id: string; says: string; lines: readonly string[] }[] => { const out = holds()?.left_out ?? [], said = now().ran?.said ?? []; return [{ id: "out", says: `${out.length} left out`, lines: out }, { id: "said", says: `${said.length} ${said.length === 1 ? "note" : "notes"}`, lines: said }].filter((l) => l.lines.length); };
  const Turn = (t: { by: number; name: string; icon: "prev" | "next" }): JSX.Element => <button type="button" class="ch-nav" aria-label={t.name} aria-disabled={pages()[at() + t.by] ? "false" : "true"} onClick={() => go(t.by)}><FileIcon name={t.icon} /></button>;
  return <div class="an">
    <Show when={!asking() && (holds()?.inputs.length || holds()?.forms.length)}><div class={["an-in", { many: Boolean(holds()?.forms.length) }]}><For each={holds()?.inputs}>{(i) => (isList(i) ? <ListBox input={i} of={a} look={look} run={() => { p.keep(); void run(a, [], true); }} /> : <Box input={i} of={a} look={look} keep={() => p.keep()} />)}</For>
      <For each={shownFilters()} keyed={(f) => keyOf(f.table, f.as)}>{(f) => <Show when={plain(f())} fallback={<span class="an-ask"><span>{f().name}</span><button type="button" class="an-box an-filter" aria-label={`${f().name}: ${words(f())}`} onClick={() => a.set({ asks: true, at: keyOf(f().table, f().as) })}><span>{words(f())}</span><FileIcon name="fold" /></button></span>}>
        <ListBox input={{ name: "", ask: f().name, type: LIST, value: "", choices: [] }} of={a} look={look} run={() => { p.keep(); void run(a, [], true); }} filter={{ its: f, put: (values) => a.set({ filters: changed(untrack(now).filters, { ...untrack(f), values }) }) }} /></Show>}</For>
      <Show when={holds()?.forms.length}><button type="button" class="an-box an-query-open" aria-label={`Filters and the query${hidden() ? `, ${hidden()} more` : ""}`} data-tip="Filters and the query" onClick={() => a.set({ asks: true })}><FileIcon name="funnel" /><Show when={hidden()}><span>{hidden()} more</span></Show></button></Show></div></Show>
    <div class="an-charts" ref={(el) => { area = el; }}>
      <Show when={holds()?.missing}>{(name) => <div class="an-says"><h2>{name()} is missing</h2><p>It belongs in the folder of this analysis.</p></div>}</Show>
      <Show when={!holds()?.missing && holds()?.open.length}>{(n) => <div class="an-says"><h2>{n()} open {n() === 1 ? "question" : "questions"}</h2><For each={holds()?.open}>{(q) => <p>{q}</p>}</For></div>}</Show>
      <Show when={empty() && now().late}><Far of={a} large /></Show>
      <Show when={empty() && !now().busy && !asking() && now().why}>{(why) => <div class="fv-why"><p>{why()}</p></div>}</Show>
      <Show when={asking()}><QueryPage of={a} /></Show>
      <Show when={now().script} keyed>{(its) => <RunScript of={a} its={its} />}</Show>
      <Show when={!empty() && !asking() && !now().script}><div class={["an-page", { old: old() }]}><For each={page()?.rows}>{(row) => <div><For each={row}>{(name) => <One of={a} name={name} several={Object.keys(holds()?.charts ?? {}).length > 1} />}</For></div>}</For></div></Show>
      <Show when={lists().find((l) => l.id === told())}>{(l) => <div class="an-list" tabindex="0" role="group" aria-label={l().says}><For each={l().lines}>{(line) => <p>{line}</p>}</For></div>}</Show>
    </div>
    <div class="an-foot"><span class="an-from">{footOf(now())}</span>
      <Show when={pages().length > 1}><span class="an-pages" role="group" aria-label="Pages"><Turn by={-1} name="Previous page" icon="prev" /><output><Show when={holds()?.pages.length !== 1}><span>{page()?.title}, </span></Show>{at() + 1} of {pages().length}</output><Turn by={1} name="Next page" icon="next" /></span></Show>
      <For each={lists()} keyed={(l) => l.id}>{(l) => <button type="button" class="fv-btn" aria-pressed={told() === l().id ? "true" : "false"} onClick={() => { setTold((was) => (was === l().id ? "" : l().id)); flush(); }}><FileIcon name="text" /><span>{l().says}</span></button>}</For></div>
  </div>;
}
