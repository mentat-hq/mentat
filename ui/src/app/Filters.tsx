// The filters of the Chart Builder: one card per column under the list, and each filter in words on the chart. What a filter is stands in filtering.ts,
// the counts come from mentat (src/mentat/chartfilter.py). Every change goes through the builder's one step, so undo takes filters back too.
import { createEffect, createMemo, createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import { calm } from "../chart/glide";
import { tones } from "../chart/paint";
import type { Column } from "./building";
import { FileIcon } from "./fileicons";
import { axisText, clocked, days, endsOf, figure, filtered, inOrder, kept, lastOf, nudged, ofEnds, ofWords, put, spots, stretches, toggled, told, touches, typed, valueAt } from "./filtering";
import type { Counts, Ends, Numbers, Times, Where, Words } from "./filtering";
import { ask } from "./host";

/** take: the parameter of a long table that is drawn. change: one step for undo, or with `same` a part of the last one. look: while a knob is held, null when it is let go without a change. */
interface Of { path: string; where: () => Where; columns: () => readonly Column[]; group: () => string | undefined; take: () => string | undefined; aimed: () => boolean; hot: () => string | null; aim: () => void;
  change: (where: Where, same?: string) => void; look: (where: Where | null) => void }
export interface Filters { open: (name: string) => void; on: (name: string) => boolean; letGo: () => boolean; Side: () => JSX.Element; Chips: () => JSX.Element; place: () => HTMLElement | undefined }

const TYPED = 180;
const UNIT: Record<string, string> = { day: "D", week: "W", month: "M", year: "Y" };
const isWords = (k: Words | Numbers | Times | undefined): k is Words => Boolean(k && "values" in k);

export function filters(o: Of): Filters {
  const [opened, setOpened] = createSignal<readonly string[]>([]), [folded, setFolded] = createSignal<readonly string[]>([]), [newest, setNewest] = createSignal(""), [tight, setTight] = createSignal(false);
  const [counts, setCounts] = createSignal<Counts>({}), [units, setUnits] = createSignal<Readonly<Record<string, string>>>({}), [finds, setFinds] = createSignal<Readonly<Record<string, string>>>({}), [seeking, setSeeking] = createSignal<readonly string[]>([]), [full, setFull] = createSignal<readonly string[]>([]);
  const [held, setHeld] = createSignal<{ name: string; end: 0 | 1; ends: Ends; before: Ends } | null>(null);
  let box: HTMLDivElement | undefined, spot: HTMLButtonElement | undefined, row: HTMLDivElement | undefined, next = "", busy = false, gone = false, mine = "";
  const pending = new Set<string>(), waits = new Map<string, number>();  // searches that become the filter as soon as they are found, and emptied ones
  const known = createMemo(() => { const now = filtered(o.where()); return [...opened(), ...now.filter((n) => !opened().includes(n))].filter((n) => o.columns().some((c) => c.name === n)); });
  const col = (name: string): Column | undefined => o.columns().find((c) => c.name === name), many = (name: string): boolean => col(name)?.kind === "words" && (col(name)?.different ?? 0) > 53;
  const on = (name: string): boolean => filtered(o.where()).includes(name), shut = (name: string): boolean => folded().includes(name) || tight() && name !== (known().includes(newest()) ? newest() : known().at(-1));
  const card = (name: string): HTMLElement | undefined => [...box?.querySelectorAll<HTMLElement>(".cb-card") ?? []].find((e) => e.dataset.card === name);

  // ---- Counts: one question at a time, and after it only the newest one
  const asked = createMemo(() => JSON.stringify({ where: o.where(), take: o.take(), cards: known().map((n) => ({ column: n, ...(units()[n] && { unit: units()[n] }), ...(finds()[n] && { find: finds()[n] }) })) }));
  async function count(): Promise<void> {
    if (busy || gone) return;
    busy = true;
    for (let now = next; now && !gone; now = next === now ? "" : next) {
      const q: Record<string, unknown> = JSON.parse(now), got = await ask<Counts>({ type: "chart_filter", path: o.path, ...q });
      if (gone || got.dropped || got.why) continue;
      setCounts((was) => ({ ...got, cards: { ...was.cards, ...got.cards } })); flush();
      if (now === next) for (const name of [...pending]) {  // what was typed is found: that is the filter now. Nothing found, or too much, is none
        const k = got.cards?.[name];
        if (isWords(k) && pending.delete(name)) { change(put(untrack(o.where), name, ofWords(name, k.keep ?? [])), "find:" + name); flush(); }
      }
    }
    busy = false;
  }
  const change = (where: Where, same?: string): void => { mine = JSON.stringify(where); o.change(where, same); }, look = (where: Where | null, back: Where = []): void => { mine = JSON.stringify(where ?? back); o.look(where); };
  // Undo: what was typed for another filter is over.
  createEffect(() => JSON.stringify(o.where()), (now) => { if (now !== mine) { mine = now; for (const t of waits.values()) clearTimeout(t); pending.clear(); setFinds({}); setFull([]); } });
  createEffect(() => (known().length ? asked() : ""), (now) => { next = now; if (now) void count(); });
  /** When not every card finds room only the one in use stays open, all at once. Their order never changes. */
  const fit = (): void => { if (!box) return; setTight(false); flush(); if (box.scrollHeight > box.clientHeight + 1) { setTight(true); flush(); } };
  createEffect(() => [known().join("\n"), newest(), folded().length, known().filter((n) => counts().cards?.[n]).length, seeking().length], () => queueMicrotask(() => { if (!gone) fit(); }));

  const set = (name: string, next: ReturnType<typeof ofWords>, same?: string): void => { setFull((x) => x.filter((n) => n !== name)); change(put(untrack(o.where), name, next), same); };
  const forget = (name: string): void => { setFinds(({ [name]: _, ...rest }) => rest); pending.delete(name); clearTimeout(waits.get(name)); };
  function open(name: string): void {
    setOpened((x) => (x.includes(name) ? x : [...untrack(known), name].filter((n, i, all) => all.indexOf(n) === i))); setFolded((x) => x.filter((n) => n !== name)); setNewest(name); flush();
    queueMicrotask(() => { const e = card(name); e?.scrollIntoView({ block: "nearest" }); if (!calm()) e?.animate([{ opacity: 0.3 }, { opacity: 1 }], { duration: 220, easing: "ease-out" }); });
  }
  function drop(name: string): void { forget(name); setOpened((x) => x.filter((n) => n !== name)); setSeeking((x) => x.filter((n) => n !== name)); if (untrack(() => on(name))) set(name, []); flush(); spot?.focus({ preventScroll: true }); }
  function clear(): void { pending.clear(); for (const t of waits.values()) clearTimeout(t); setFinds({}); setOpened([]); setFolded([]); setSeeking([]); setFull([]); if (untrack(o.where).length) change([]); flush(); }

  // ---- Words
  const wordsOf = (name: string): Words | undefined => { const k = counts().cards?.[name]; return isWords(k) ? k : undefined; };
  function pick(name: string, v: string, add: boolean): void {
    const all = untrack(() => wordsOf(name)?.values.map(([x]) => x) ?? []), had = untrack(() => kept(o.where(), name, all) ?? (full().includes(name) ? all : [])), whole = !untrack(() => many(name)) && !untrack(finds)[name];
    const now = !add ? (had.length === 1 && had[0] === v ? [] : [v]) : had.includes(v) ? had.filter((x) => x !== v) : [...all.filter((x) => had.includes(x) || x === v), ...had.filter((x) => !all.includes(x))], every = whole && now.length === all.length;
    set(name, every ? [] : ofWords(name, now));
    if (every && add) setFull((x) => [...x, name]);
    flush();
  }
  function type(name: string, v: string, at = TYPED): void {
    clearTimeout(waits.get(name)); setFinds((x) => ({ ...x, [name]: v })); if (v.trim()) pending.add(name); else pending.delete(name);  // asked at once; the filter follows when it is found
    if (!v.trim()) waits.set(name, window.setTimeout(() => { forget(name); set(name, [], "find:" + name); flush(); }, at));
    flush();
  }
  function stepped(name: string, by: 1 | -1): void {
    const k = untrack(counts).cards?.[name];
    if (k && "starts" in k) {
      const ends = endsOf(untrack(o.where), name, k.high), [a, b] = spots(k, ends), n = k.starts.length, i = ends ? (by > 0 ? Math.ceil(b * n - 1e-6) - 1 : Math.floor(a * n + 1e-6)) + by : by > 0 ? 0 : n - 1, from = k.starts[i], to = k.ends[i];
      if (from && to) set(name, ofEnds(name, [from, to], false));
    } else if (isWords(k)) {
      const all = k.values.map(([v]) => v), had = kept(untrack(o.where), name, all) ?? [], last = (by > 0 ? had.at(-1) : had[0]) ?? "", v = had.length ? all[all.indexOf(last) + by] : all.at(by > 0 ? 0 : -1);
      if (v !== undefined) set(name, ofWords(name, [v]));
    }
    flush();
  }
  const Choice = (p: { name: string }): JSX.Element => {
    const name = untrack(() => p.name), k = createMemo(() => wordsOf(name)), some = createMemo(() => k()?.values ?? []), stay = createMemo(() => kept(o.where(), name, some().map(([v]) => v))), all = createMemo(() => full().includes(name) && !stay());
    const color = createMemo(() => (o.group() === name && !many(name) && some().length <= 4 && !finds()[name] ? tones(some().map(([v]) => v), new Set()) : new Map<string, string>())), search = (): boolean => many(name) || seeking().includes(name);
    const says = createMemo(() => { const w = k(), q = finds()[name]?.trim(); if (!w) return ""; const no = w.missing ?? [];
      return [!q ? `${w.different.toLocaleString("en")} values` : w.keep === null ? "More than 500, type more" : `${w.found.toLocaleString("en")} found`, ...(q && no.length && w.found ? [`not ${no.slice(0, 2).join(", ")}${no.length > 2 ? ` and ${no.length - 2} more` : ""}`] : [])].join(", "); });
    return <><Show when={search()}><label class="cb-term"><FileIcon name="find" /><input type="text" spellcheck="false" autocomplete="off" aria-label={`Find in ${name}`} placeholder="Find, or paste a list" value={finds()[name] ?? ""} onInput={(e) => type(name, e.currentTarget.value)}
        onPaste={(e) => { const list = (e.clipboardData?.getData("text") ?? "").split(/[\r\n\t,;]+/).map((x) => x.trim()).filter(Boolean); if (list.length > 1) { e.preventDefault(); e.currentTarget.value = list.join(", "); type(name, list.join(", ")); } }} /></label><p class="cb-miss" role="status">{says()}</p></Show>
      <div class="cb-vals" role="group" aria-label={name} style={{ "--n": String(search() ? 0 : col(name)?.different ?? 0) }}><For each={some()} keyed={([v]) => v}>{(one) => { const v = untrack(() => one()[0]), ticked = (): boolean => all() || (stay()?.includes(v) ?? false);
        return <div class={["cb-val", { on: ticked(), none: !one()[1], out: Boolean(stay()) && !ticked() }]} data-val={v}>
          <button type="button" class="cb-box" role="checkbox" aria-checked={ticked() ? "true" : "false"} aria-label={v || "(empty)"} onClick={() => pick(name, v, true)}><FileIcon name="tick" /></button>
          <button type="button" class="cb-only" aria-label={`Only ${v || "(empty)"}, ${one()[1]} rows`} data-tip={`Only ${v || "(empty)"}`} onClick={(e) => pick(name, v, e.ctrlKey || e.metaKey)} onKeyDown={(e) => { const by = e.key === "ArrowDown" ? 1 : e.key === "ArrowUp" ? -1 : 0; if (!by) return; e.preventDefault(); e.stopPropagation(); stepped(name, by); const now = kept(untrack(o.where), name, []) ?? []; [...card(name)?.querySelectorAll<HTMLElement>(".cb-val") ?? []].find((x) => x.dataset.val === now[0])?.querySelector<HTMLElement>(".cb-only")?.focus(); }}>
            <Show when={color().get(v)}><i class={color().get(v)} /></Show><span>{v || "(empty)"}</span><em>{one()[1].toLocaleString("en")}</em></button></div>; }}</For></div></>;
  };

  // ---- Dates and numbers
  let start: Where = [];  // before the knob was taken: meanwhile `where` is what the chart is trying
  function release(drop: boolean): void {
    const h = untrack(held);
    if (!h) return;
    setHeld(null);
    if (drop && h.before.join("\n") !== h.ends.join("\n")) { setFull((x) => x.filter((n) => n !== h.name)); change(put(start, h.name, ofEnds(h.name, h.ends, untrack(() => col(h.name)?.kind === "number")))); } else look(null, start);
    flush();
  }
  const letGo = (): boolean => { const was = Boolean(untrack(held)); release(false); return was; };
  const Range = (p: { name: string }): JSX.Element => {
    const name = untrack(() => p.name), number = untrack(() => col(name)?.kind === "number"), k = createMemo(() => { const c = counts().cards?.[name]; return c && !isWords(c) ? c : undefined; }), ends = createMemo<Ends | null>(() => { const h = held(); return h?.name === name ? h.ends : endsOf(o.where(), name, k()?.high); });
    const stands = (): Ends => endsOf(untrack(o.where), name, untrack(k)?.high) ?? ["", ""], parts = createMemo(() => { const h = held(); return h?.name === name ? [h.ends] : stretches(o.where(), name, k()?.high); }), last = (): number => (held()?.name === name ? 0 : lastOf(o.where(), name));
    const at = createMemo<[number, number]>(() => { const c = k(); return c ? spots(c, ends()) : [0, 1]; }), most = createMemo(() => Math.max(1, ...k()?.counts ?? []));
    const numbers = (): Numbers | undefined => { const c = k(); return c && "edges" in c ? c : undefined; }, times = (): Times | undefined => { const c = k(); return c && "starts" in c ? c : undefined; };
    const shownAt = (end: 0 | 1): string => { const c = numbers(), v = ends()?.[end]; return c ? (v ? figure(v) : axisText(c, end ? c.high : c.low)) : v || (end ? k()?.high : k()?.low)?.slice(0, 10) || ""; };
    const says = (end: 0 | 1): string => { const c = k(), v = ends()?.[end] || (end ? c?.high : c?.low) || ""; return number ? shownAt(end) : days([v, v], year()); };
    const year = (): string => times()?.high.slice(0, 4) ?? "";
    let bars: HTMLDivElement | undefined;
    const take = (e: PointerEvent & { currentTarget: HTMLElement }, end: 0 | 1): void => {
      if (e.button || !untrack(k)) return;
      e.preventDefault(); e.currentTarget.focus(); e.currentTarget.setPointerCapture(e.pointerId);
      const ends = stands();
      start = untrack(o.where); setHeld({ name, end, ends, before: ends }); flush();
    };
    const move = (e: PointerEvent): void => {
      const h = untrack(held), c = untrack(k), r = bars?.getBoundingClientRect();
      if (!h || h.name !== name || !c || !r) return;
      const v = valueAt(c, Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), h.end), now: Ends = h.end ? [h.ends[0], v] : [v, h.ends[1]];
      if (v === h.ends[h.end] || !inOrder(now, number)) return;
      setHeld({ ...h, ends: now }); flush(); look(put(untrack(o.where), name, ofEnds(name, now, number)));
    };
    const key = (e: KeyboardEvent, end: 0 | 1): void => {
      const by = e.key === "ArrowRight" || e.key === "ArrowUp" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowDown" ? -1 : 0, c = untrack(k), was = stands();
      if (c && (e.key === "Home" || e.key === "End")) { e.preventDefault(); if ((e.key === "End") === Boolean(end)) { set(name, ofEnds(name, end ? [was[0], ""] : ["", was[1]], number), `knob:${name}:${end}`); flush(); } return; }
      if (!by || !c) return;
      e.preventDefault(); e.stopPropagation();
      const v = nudged(c, was, end, by), now: Ends = end ? [was[0], v] : [v, was[1]];
      if (inOrder(now, number)) { set(name, ofEnds(name, now, number), `knob:${name}:${end}`); flush(); }
    };
    const enter = (e: HTMLInputElement, end: 0 | 1): void => {
      const c = untrack(k), was = stands(), v = c && e.value !== untrack(() => shownAt(end)) ? typed(c, e.value, end) : was[end];
      if (v !== undefined && v !== was[end]) { const now: Ends = end ? [was[0], v] : [v, was[1]]; set(name, ofEnds(name, inOrder(now, number) ? now : [v, v], number)); flush(); }
      e.value = untrack(() => shownAt(end));
    };
    const only = (i: number, add: boolean): void => {
      const c = untrack(times), from = c?.starts[i], to = c?.ends[i], had = stretches(untrack(o.where), name, c?.high), [was] = had;
      if (!c || !from || !to) return;
      set(name, add && !clocked(c) ? toggled(name, had, [from, to], c.low, c.high) : had.length === 1 && was?.[0] === from && was[1] === to ? [] : ofEnds(name, [from, to], false)); flush();
    };
    const back = (e: HTMLInputElement): void => {
      const n = Number(e.value.trim() || 0), was = untrack(last);
      if (Number.isInteger(n) && n >= 0 && n <= 36525 && n !== was) { set(name, n ? [[name, "last", n]] : []); flush(); }
      e.value = String(untrack(last) || "");
    };
    return <><div class={["cb-range", { dated: !number, bare: k()?.counts.length === 0 }]} onPointerMove={move} onPointerUp={() => release(true)} onPointerCancel={() => release(false)}>
        <div class="cb-bars" ref={(el) => { bars = el; }}><For each={k()?.counts ?? []} keyed={false}>{(n, i) => { const out = (): boolean => { const d = times(); if (d) return parts().length > 0 && !parts().some((one) => touches(d, i, one)); const all = k()?.counts.length ?? 1; return (i + 1) / all <= at()[0] + 1e-6 || i / all >= at()[1] - 1e-6; }, day = (): string => { const c = times(); return c ? days([c.starts[i] ?? "", c.ends[i] ?? ""], year()) : ""; };
          return <button type="button" tabindex="-1" class={{ out: out() }} data-tip={day() ? `Only ${day()}` : undefined} aria-label={day() || undefined} aria-hidden={number ? "true" : undefined} onClick={(e) => only(i, e.ctrlKey || e.metaKey)}><i style={{ height: (n() / most()) * 100 + "%" }} /></button>; }}</For></div>
        <For each={k()?.counts.length === 0 ? [] : [0, 1] as const}>{(end) => <button type="button" class="cb-knob" role="slider" data-end={end} style={{ left: at()[end] * 100 + "%" }} aria-label={`${name} ${end ? "to" : "from"}`} aria-valuetext={says(end)} aria-valuemin="0" aria-valuemax="100" aria-valuenow={Math.round(at()[end] * 100)} onPointerDown={(e) => take(e, end)} onKeyDown={(e) => key(e, end)} />}</For></div>
      <div class="cb-foot"><Show when={number || times()?.units.length === 0} fallback={<><span>{!k() ? "" : parts().length > 1 ? `${parts().length} date ranges` : `${says(0)} to ${says(1)}`}</span>
          <Show when={!clocked(times())}><label>last <input type="text" inputmode="numeric" autocomplete="off" aria-label={`${name}, last days`} value={last() || ""} onKeyDown={(e) => { if (e.key === "Enter") back(e.currentTarget); }} onBlur={(e) => back(e.currentTarget)} /> days</label></Show></>}>
        <input type="text" inputmode={number ? "decimal" : "text"} autocomplete="off" aria-label={`${name} at least`} value={shownAt(0)} onKeyDown={(e) => { if (e.key === "Enter") enter(e.currentTarget, 0); }} onBlur={(e) => enter(e.currentTarget, 0)} /><span>to</span>
        <input type="text" inputmode={number ? "decimal" : "text"} autocomplete="off" aria-label={`${name} at most`} value={shownAt(1)} onKeyDown={(e) => { if (e.key === "Enter") enter(e.currentTarget, 1); }} onBlur={(e) => enter(e.currentTarget, 1)} /></Show></div></>;
  };

  const Card = (p: { name: string }): JSX.Element => {
    const name = untrack(() => p.name), kind = untrack(() => col(name)?.kind ?? "words"), times = (): Times | undefined => { const c = counts().cards?.[name]; return c && "starts" in c ? c : undefined; };
    return <div class={["cb-card", { on: on(name), shut: shut(name) }]} data-card={name}><header>
        <button type="button" class="cb-name" aria-expanded={shut(name) ? "false" : "true"} onClick={() => { if (untrack(() => shut(name))) { setFolded((x) => x.filter((n) => n !== name)); setNewest(name); } else setFolded((x) => [...x, name]); flush(); }}><FileIcon name={kind} /><b>{name}</b><em>{shut(name) ? (on(name) ? told(o.where(), col(name), name).slice(name.length).replace(/^[: ]+/, "") : "all") : ""}</em></button>
        <Show when={!shut(name)}>
          <Show when={kind === "words" && !many(name)}><button type="button" class="cb-mini" data-tip={seeking().includes(name) ? "Pick instead" : "Search instead"} aria-label={seeking().includes(name) ? "Pick instead" : "Search instead"}
            onClick={() => { const was = untrack(seeking).includes(name); forget(name); setSeeking((x) => (was ? x.filter((n) => n !== name) : [...x, name])); flush(); if (!was) card(name)?.querySelector("input")?.focus(); }}><FileIcon name={seeking().includes(name) ? "list" : "find"} /></button></Show>
          <Show when={(times()?.units.length ?? 0) > 1}><span class="cb-units" role="group" aria-label="Bars by"><For each={times()?.units ?? []}>{(u) => <button type="button" aria-pressed={times()?.unit === u ? "true" : "false"} data-tip={`By ${u}`} aria-label={`By ${u}`} onClick={() => { setUnits((x) => ({ ...x, [name]: u })); flush(); }}>{UNIT[u]}</button>}</For></span></Show>
          <Show when={kind !== "number" && !many(name)}><button type="button" class="cb-mini" data-tip="One back" aria-label="One back" onClick={() => stepped(name, -1)}><FileIcon name="prev" /></button><button type="button" class="cb-mini" data-tip="One further" aria-label="One further" onClick={() => stepped(name, 1)}><FileIcon name="next" /></button></Show></Show>
        <button type="button" class="cb-mini" data-tip="Remove filter" aria-label={`Remove the filter on ${name}`} onClick={() => drop(name)}><FileIcon name="close" /></button></header>
      <div class="cb-body">{kind === "words" ? <Choice name={name} /> : <Range name={name} />}</div></div>;
  };

  const Side = (): JSX.Element => {
    onSettled(() => { const watch = new ResizeObserver(() => fit()); if (box) watch.observe(box); return () => { gone = true; for (const t of waits.values()) clearTimeout(t); watch.disconnect(); }; });
    return <section class="cb-filters" aria-label="Filters"><header><FileIcon name="funnel" /><b>Filters</b><span role="status">{filtered(o.where()).length && counts().of !== undefined ? `${(counts().rows ?? 0).toLocaleString("en")} of ${(counts().of ?? 0).toLocaleString("en")} rows` : ""}</span>
        <button type="button" class={["cb-mini", { gone: !known().length }]} data-tip="Clear all filters" aria-label="Clear all filters" onClick={clear}><FileIcon name="close" /></button></header>
      <button type="button" class={["cb-fplace", { aim: o.aimed(), hot: Boolean(o.hot()) }]} ref={(el) => { spot = el; }} onClick={o.aim}><b>filter</b><span>{o.hot() ? `by ${o.hot()}` : "any column"}</span></button>
      <div class="cb-cards" ref={(el) => { box = el; }}><For each={known()}>{(name) => <Card name={name} />}</For></div></section>;
  };
  /** On the chart: each filter in words, or how many where they don't fit. */
  const Chips = (): JSX.Element => {
    const [few, setFew] = createSignal(false), all = createMemo(() => filtered(o.where()));
    const measure = (): void => { if (!row || gone) return; setFew(false); flush(); if (row.scrollWidth > row.clientWidth + 1) { setFew(true); flush(); } };
    createEffect(() => all().map((n) => told(o.where(), col(n), n)).join("\n"), () => queueMicrotask(measure));
    onSettled(() => { const watch = new ResizeObserver(measure); if (row) watch.observe(row); return () => watch.disconnect(); });
    const Chip = (c: { says: string; open: () => void; off: () => void }): JSX.Element => <span class="cb-chip cb-fchip"><button type="button" class="cb-open" data-tip="Show filter" aria-label={`Show filter ${c.says}`} onClick={c.open}><FileIcon name="funnel" /><span>{c.says}</span></button>
      <button type="button" class="cb-off" data-tip="Remove filter" aria-label={`Remove filter ${c.says}`} onClick={c.off}><FileIcon name="close" /></button></span>;
    return <div class="cb-fchips" ref={(el) => { row = el; }}><Show when={!few()} fallback={<Chip says={`${all().length} ${all().length === 1 ? "filter" : "filters"}`} open={() => open(all().at(-1) ?? "")} off={clear} />}>
      <For each={all()}>{(n) => <Chip says={told(o.where(), col(n), n)} open={() => open(n)} off={() => drop(n)} />}</For></Show></div>;
  };
  return { open, on, letGo, Side, Chips, place: () => spot };
}
