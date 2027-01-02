// Before a query of a saved analysis goes to a database: which server, the whole query, and which of its rows are wanted, by any of its columns
// (asking.ts). Everything has its fixed place: the SQL above, what it can be asked below on the left, and the chosen one on the right. mentat's own
// lines around the query are lit. Names and SQL come from the file, which may be a stranger's: they are only ever text here. Only a real click on
// Sign in, or on Run while the query stands here, says yes to it (src/mentat/analysispage.py, _form).
import { createEffect, createMemo, createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import { brief, formAt, formsOf, isList, MOST, run } from "./analyses";
import type { Analysis, Input, Yes } from "./analyses";
import { added, changed, filters, keyOf, noFilter, pieces, words } from "./asking";
import type { Col, Filter, Piece, Query } from "./asking";
import { pick } from "./Dialogs";
import { FileIcon } from "./fileicons";
import type { FileIconName } from "./fileicons";
import { pasted, valuesOf } from "./listed";
import { Fact, meant } from "./RunScript";

const ROW = 28, LINE = 19, EDGE = 10;  // px, as in analysis.css
const KIND = { category: "words", number: "number", time: "time" } as const;
const n = (x: number): string => x.toLocaleString("en");
const ICONS: Readonly<Record<string, FileIconName>> = { date: "time", number: "number" }, iconOf = (i: Input): FileIconName => ICONS[i.type] ?? "words";

/** Read anew it is another object, and a box that somebody types in stays. */
const alike = (x: unknown, y: unknown): boolean => JSON.stringify(x) === JSON.stringify(y);
/** How many rows fit below `from` in its column. */
function fitting(): { at: (el: HTMLElement) => void; rows: () => number } {
  const [rows, setRows] = createSignal(4);
  let box: HTMLElement | undefined;
  const fit = (): void => { const list = box?.querySelector<HTMLElement>(".qp-rows"); if (box?.clientHeight && list) { setRows(Math.max(1, Math.floor((box.getBoundingClientRect().bottom - list.getBoundingClientRect().top - 32) / ROW))); flush(); } };
  onSettled(() => { const size = new ResizeObserver(fit); if (box) { size.observe(box); for (const e of box.children) size.observe(e); } return () => size.disconnect(); });
  return { at: (el) => { box = el; }, rows };
}
const Find = (p: { name: string; hint: string; value: string; put: (v: string) => void; enter?: () => void; paste?: (list: readonly string[]) => void; first?: boolean }): JSX.Element =>
  <label class="qp-in"><FileIcon name="find" /><input type="text" spellcheck="false" autocomplete="off" data-first={p.first ? "" : undefined} aria-label={p.name} placeholder={p.hint} value={p.value} onInput={(e) => { p.put(e.currentTarget.value); flush(); }}
    onKeyDown={(e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); p.enter?.(); } }} onPaste={(e) => { const list = p.paste ? pasted(e) : []; if (list.length) p.paste?.(list); }} /></label>;

/** Values to tick, or a list to type. known: all that there are, as far as a run saw them. */
function Values(p: { name: string; values: readonly string[]; known: readonly string[] | null; foot: string; put: (values: readonly string[]) => void }): JSX.Element {
  const [find, setFind] = createSignal(""), { at, rows } = fitting();
  const all = createMemo(() => [...p.values.filter((v) => !p.known?.includes(v)), ...(p.known ?? [])]), found = createMemo(() => { const q = find().trim().toLowerCase(); return q ? all().filter((v) => v.toLowerCase().includes(q)) : all(); });
  const fresh = createMemo(() => { const had = new Set(p.values); return valuesOf(find()).filter((v) => !had.has(v)); });
  const add = (more: readonly string[]): void => { p.put([...new Set([...untrack(() => p.values), ...more])]); setFind(""); flush(); };
  const shown = createMemo(() => { const most = Math.max(1, rows() - (fresh().length ? 1 : 0)); return found().slice(0, most); }), more = (): number => found().length - shown().length;
  return <div class="qp-body" ref={at}>
    <Find name={`Values of ${p.name}`} first hint={all().length ? "Find, or paste a list" : "Type or paste a list"} value={find()} put={setFind} enter={() => { if (untrack(fresh).length) add(untrack(fresh)); }} paste={add} />
    <div class="qp-rows" role="group" aria-label={p.name}><For each={shown()} keyed>{(v) => <button type="button" class={["qp-row", { on: p.values.includes(v) }]} role="checkbox" aria-checked={p.values.includes(v) ? "true" : "false"} onClick={() => { const had = untrack(() => p.values); p.put(had.includes(v) ? had.filter((x) => x !== v) : [...had, v]); flush(); }}><i><FileIcon name="tick" /></i><span>{v || "(empty)"}</span></button>}</For>
      <Show when={fresh().length}><button type="button" class="qp-row qp-add" onClick={() => add(untrack(fresh))}><span>Add {fresh().length > 1 ? `${n(fresh().length)} values` : fresh()[0]}</span><FileIcon name="typed" /></button></Show></div>
    <Show when={p.values.length > MOST} fallback={<p>{more() ? `and ${n(more())} more` : p.foot}</p>}><p class="an-bad"><FileIcon name="warn" /><span>{n(p.values.length)} given, {n(MOST)} fit</span></p></Show>
  </div>;
}
const Field = (p: { word: string; name: string; value: string; first?: boolean; small?: boolean; after?: string; hint?: string; put: (v: string) => void }): JSX.Element =>
  <label class="qp-end"><span>{p.word}</span><input type="text" class={{ small: p.small }} spellcheck="false" autocomplete="off" data-first={p.first ? "" : undefined} aria-label={`${p.name} ${p.word}`} placeholder={p.hint ?? ""} value={p.value} onInput={(e) => { if (p.small) e.currentTarget.value = e.currentTarget.value.replace(/\D/g, "").replace(/^0+/, "").slice(0, 4); p.put(e.currentTarget.value); flush(); }} /><Show when={p.after}><span>{p.after}</span></Show></label>;

export function QueryPage(p: { of: Analysis }): JSX.Element {
  const of = untrack(() => p.of), now = of.now, form = createMemo(() => formAt(now())), inputs = (): readonly Input[] => now().holds?.inputs ?? [];
  const tables = createMemo(() => formsOf(now()).flatMap((f) => f.sql)), table = createMemo((): Query | undefined => form()?.sql.find((q) => now().at.startsWith(`${q.table}/`)) ?? form()?.sql[0]);
  const columns = createMemo(() => { const all = table()?.columns ?? []; return [...all.filter((c) => c.needed), ...all.filter((c) => !c.needed)]; });
  const input = createMemo(() => inputs().find((i) => i.name === now().at), { equals: alike }), col = createMemo((): Col | undefined => columns().find((c) => keyOf(table()?.table ?? "", c.as) === now().at), { equals: alike });
  const filterOf = (t: string, c: Col): Filter => now().filters.find((f) => f.table === t && f.as === c.as) ?? noFilter(t, c);
  const [find, setFind] = createSignal(""), [key, setKey] = createSignal(untrack(() => Boolean(form()?.key_file))), [user, setUser] = createSignal(untrack(() => form()?.user ?? "")), [file, setFile] = createSignal(untrack(() => form()?.key_file ?? "")), [below, setBelow] = createSignal(0);
  const left = fitting();
  let root: HTMLElement | undefined, sql: HTMLDivElement | undefined, since = performance.now(), touched = false;

  const choose = (at: string): void => { touched = true; of.set({ at }); queueMicrotask(() => root?.querySelector<HTMLElement>(".qp-side [data-first]")?.focus({ preventScroll: true })); };
  const put = (next: Filter): void => { touched = true; of.set({ filters: changed(untrack(now).filters, next).filter((f) => filters(f) || f === next) }); };
  const type = (name: string, v: string): void => of.set({ typed: { ...untrack(now).typed, [name]: v } });
  const says = (i: Input): string => { const v = now().typed[i.name] ?? ""; return isList(i) ? brief(v) : v; };
  const chip = (x: Piece): JSX.Element => <button type="button" class={["qp-chip", { at: now().at === x.key }]} onClick={() => choose(x.key ?? "")}>{x.text}</button>;
  const Line = (l: { of: readonly Piece[]; lit?: boolean }): JSX.Element => <pre class={{ lit: l.lit }}><For each={l.of} keyed={false}>{(x) => <Show when={x().key} fallback={x().text}>{chip(x())}</Show>}</For></pre>;
  const mine = (q: Query): readonly Filter[] => now().filters.filter((f) => f.table === q.table && filters(f));
  const ask = (name: string): string | undefined => { const i = inputs().find((x) => x.name === name); return i && `${i.ask}: ${says(i) || "?"}`; };

  // another query stands here, or another question: a click that was meant for the one before is no yes
  const begin = (): void => {
    const t = untrack(table), first = untrack(inputs)[0]?.name ?? untrack(() => { const c = columns()[0]; return t && c ? keyOf(t.table, c.as) : ""; }), has = document.activeElement;
    if (!untrack(now).at && first) of.set({ at: first });
    if (of.looked && (!has || has === document.body || root?.contains(has))) root?.querySelector<HTMLElement>(".qp-list input")?.focus({ preventScroll: true });  // the button that was pressed is gone
    of.looked = false;
  };
  const mark = createMemo(() => form()?.mark);
  createEffect(mark, () => { since = performance.now(); of.seen = since; queueMicrotask(begin); });
  const under = (): void => { setBelow(sql?.clientHeight ? Math.max(0, Math.ceil((sql.scrollHeight - sql.clientHeight - EDGE) / LINE)) : 0); flush(); };
  const moved = createMemo(() => JSON.stringify([now().filters, now().at, mark()]));
  createEffect(moved, () => queueMicrotask(() => {  // mentat's own lines stay in sight, and before anybody chose something the query stands there from its first line on
    if (!touched && !untrack(now).ran) { under(); return; }
    const to = sql?.querySelector<HTMLElement>(".qp-chip.at")?.closest("pre") ?? (untrack(now).at ? sql?.querySelector<HTMLElement>("pre.lit:last-of-type") : undefined);
    to?.scrollIntoView({ block: "nearest" }); under();
  }));
  onSettled(() => { const size = new ResizeObserver(under); if (sql) size.observe(sql); return () => { size.disconnect(); of.seen = 0; }; });

  const can = (): boolean => !key() || Boolean(user().trim() && file().trim()), stranger = (): boolean => Boolean(form()?.signs && !form()?.database.startsWith("snowflake/"));
  const yes = (e: MouseEvent): void => {
    const f = untrack(form);
    if (!f || !meant(e, since)) return;
    const way: Partial<Yes> = !f.signs ? {} : untrack(key) ? { way: "key", user: untrack(user).trim(), key_file: untrack(file).trim() } : { way: "person" };
    void run(of, [], true, { database: f.database, mark: f.mark, ...way }, true);
  };
  const done = (): boolean => Boolean(form() && !form()?.signs && form()?.sql.every((q) => q.columns.length));
  const Way = (w: { on: boolean; name: string; icon: FileIconName }): JSX.Element => <button type="button" class="fv-btn" aria-pressed={key() === w.on ? "true" : "false"} aria-label={w.name} data-tip={w.name} onClick={() => { setKey(w.on); flush(); }}><FileIcon name={w.icon} /></button>;
  const Typed = (t: { name: string; value: string; put: (v: string) => void }): JSX.Element => <input type="text" spellcheck="false" autocomplete="off" aria-label={t.name} placeholder={t.name} value={t.value} onInput={(e) => { t.put(e.currentTarget.value); flush(); }} />;
  const found = createMemo(() => { const q = find().trim().toLowerCase(); return q ? columns().filter((c) => c.name.toLowerCase().includes(q)) : columns(); });
  const shown = createMemo(() => { const some = found().slice(0, left.rows()), c = col(); return c && found().includes(c) && !some.includes(c) ? [...some.slice(0, -1), c] : some; });  // a chip can choose one further down
  const another = async (): Promise<void> => {
    const [v] = await pick({ title: "Which query", items: untrack(tables).map((q) => ({ value: q.table, label: q.table, on: q === untrack(table) })) }) ?? [], first = untrack(tables).find((q) => q.table === v)?.columns[0];
    if (v !== undefined) { setFind(""); of.set({ sign: undefined, at: keyOf(v, first?.as ?? "") }); }
  };
  const when = (c: Col): string => (c.values ? `From the run of ${new Date(c.values[0] * 1000).toLocaleDateString("en-US", { month: "short", day: "numeric" })}` : "");

  return <section class="an-sign qp" aria-label={`The query for ${form()?.server ?? ""}`} ref={(el) => { root = el; }}>
    <div class="an-to"><h2><bdi>{form()?.server}</bdi></h2>
      <span class="qp-slot"><span class={{ off: done() || stranger() }}><Show when={form()?.signs || done()}><span class="fv-turn" role="group" aria-label="How to sign in"><Way on={false} name="In the browser" icon="person" /><Way on={true} name="With a key file" icon="key" /></span></Show>
        <button type="button" class="yn yes" disabled={done() || (Boolean(form()?.signs) && !can())} onClick={yes}><FileIcon name={form()?.signs || done() ? "enter" : "table"} /><span class="yn-word">{form()?.signs || done() ? "Sign in" : "Read columns"}</span></button></span>
        <span role="status" class={["qp-ok", { off: !done() }]} data-tip={form()?.user ? `as ${form()?.user}` : undefined}><FileIcon name="tick" />signed in, columns read</span></span>
      <Show when={now().ran}><button type="button" class="yn" aria-label="Back to the charts" data-tip="Back to the charts" onClick={() => of.set({ sign: undefined, yes: [], asks: false })}><FileIcon name="close" /></button></Show></div>
    <p class="an-facts"><Fact icon="table" says={form()?.holds ?? ""} /><Fact icon="whole" says={form()?.file ?? ""} /><Fact icon="eye" says="read only" /><Show when={form()?.commands}><Fact icon="terminal" says="commands too" /></Show></p>
    <Show when={form()?.signs && key() && !stranger()}><div class="an-way"><Typed name="User" value={user()} put={setUser} /><Typed name="Key file" value={file()} put={setFile} /></div></Show>
    <Show when={form()?.why || now().why}>{(why) => <p class="an-bad" role="alert"><FileIcon name="warn" /><span>{why()}</span></p>}</Show>
    <div class="an-query" ref={(el) => { sql = el; }} tabindex="0" role="group" aria-label="The query"><For each={form()?.sql ?? []} keyed={(q) => q.table}>{(q) => <><Show when={q().name}><b>{q().name}</b></Show>
      <Show when={!q().whole}><Show when={mine(q()).length} fallback={<pre class="gap" />}><Line lit of={[{ text: "SELECT * FROM (" }]} /></Show></Show>
      <For each={q().lines} keyed={false}>{(line) => <Line of={pieces(line(), ask)} />}</For>
      <For each={added(mine(q()), q().whole)} keyed={false}>{(line) => <Line lit of={line()} />}</For></>}</For></div>
    <p class="qp-more">{below() ? `${below()} more ${below() === 1 ? "line" : "lines"}` : ""}</p>
    <div class="qp-panel"><div class="qp-list" ref={left.at}>
      <Show when={inputs().length}><h3>In the query</h3><For each={inputs()} keyed={(i) => i.name}>{(i) => <button type="button" class="qp-row" aria-pressed={now().at === i().name ? "true" : "false"} onClick={() => choose(i().name)}><FileIcon name={iconOf(i())} /><span>{i().ask}</span><em>{says(i())}</em></button>}</For></Show>
      <Show when={columns().length} fallback={<h3 class={{ line: inputs().length > 0 }}>{stranger() ? "" : form()?.signs ? "All columns show after you sign in" : "All columns show once they are read"}</h3>}>
        <h3 class={{ line: inputs().length > 0 }}><Show when={tables().length > 1}><button type="button" aria-label="Another query" onClick={() => void another()}>{table()?.table}<FileIcon name="fold" /></button></Show>{n(columns().length)} columns</h3>
        <Find name="Find a column" hint="Find a column" value={find()} put={setFind} /></Show>
      <div class="qp-rows"><For each={shown()} keyed={(c) => c.name}>{(c) => <button type="button" class="qp-row" aria-pressed={c() === col() ? "true" : "false"} onClick={() => choose(keyOf(table()?.table ?? "", c().as))}><FileIcon name={KIND[c().kind]} /><span>{c().name}</span><em>{words(filterOf(table()?.table ?? "", c()))}</em></button>}</For></div>
      <Show when={found().length > shown().length}><p>and {n(found().length - shown().length)} more</p></Show></div>
      <div class="qp-side"><Show when={input()} keyed>{(i) => <><header><b>{i.ask}</b></header><p class="qp-about">Asked for by this file</p>
          <Show when={isList(i)} fallback={<Show when={i.choices.length} fallback={<Field first word="is" name={i.ask} value={now().typed[i.name] ?? ""} put={(v) => type(i.name, v)} />}>
            <div class="qp-body"><div class="qp-rows" role="radiogroup" aria-label={i.ask}><For each={i.choices} keyed>{(v) => <button type="button" class={["qp-row", { on: v === now().typed[i.name] }]} role="radio" aria-checked={v === now().typed[i.name] ? "true" : "false"} onClick={() => type(i.name, v)}><i><FileIcon name="tick" /></i><span>{v}</span></button>}</For></div></div></Show>}>
            <Values name={i.ask} values={valuesOf(now().typed[i.name] ?? "")} known={null} foot="" put={(v) => type(i.name, v.join(", "))} /></Show></>}</Show>
        <Show when={!input() && col()} keyed>{(c) => { const t = untrack(() => table()?.table ?? ""), f = createMemo(() => filterOf(t, c)); return <><header><b>{c.name}</b>
            <Show when={c.kind === "category"}><span class="qp-not" role="group" aria-label={`${c.name} is or is not`}><For each={[false, true]}>{(not) => <button type="button" aria-pressed={f().not === not ? "true" : "false"} onClick={() => put({ ...untrack(f), not })}>{not ? "is not" : "is"}</button>}</For></span></Show></header>
          <p class="qp-about">{c.needed ? "The charts use it" : ""}</p>
          <Show when={c.kind === "category"} fallback={<><Field first word="from" name={c.name} hint={c.kind === "time" ? "2026-12-31" : ""} value={f().from} put={(from) => put({ ...untrack(f), from, last: "" })} /><Field word="to" name={c.name} value={f().to} put={(to) => put({ ...untrack(f), to, last: "" })} />
            <Show when={c.kind === "time"}><Field small word="or last" name={c.name} after="days" value={f().last} put={(last) => put({ ...untrack(f), last, from: "", to: "" })} /></Show></>}>
            <Values name={c.name} values={f().values} known={c.values?.[1] ?? null} foot={when(c)} put={(values) => put({ ...untrack(f), values })} /></Show></>; }}</Show></div></div>
  </section>;
}
