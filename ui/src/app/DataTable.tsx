// A data file as a table: what is in each column stands over it, and the cells come from mentat some rows at a time (src/mentat/tablepage.py). Only what is
// in view is drawn, so the number of rows and columns costs nothing. Rows that aren't here yet are blank and keep their place.
import { createMemo, createSignal, flush, For, onCleanup, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import { inside } from "./building";
import { FileIcon } from "./fileicons";
import { ask, hear } from "./host";
import { barred, blockOf, COLS, drawnTop, EDGE, edges, fetched, gaps, heightOf, lay, looks, MOST, ROW, ROWS, scrolled, shownAs, thumb, wanted } from "./tabling";
import type { Bar, Bars, Block, Head, Look } from "./tabling";

interface Shown { stamp: unknown; rows: number; notes: readonly string[]; columns: readonly Head[] }
/** Of the open tabs: where each was, and what it had read. */
interface Kept { file: Shown | null; blocks: Map<string, Block>; looks: Map<number, Look>; bars: Map<number, Bars | null>; y: number; x: number }
let kept = new Map<string, Kept>();
export const forgetTable = (path: string): void => { kept.delete(path); };
export const forgetTables = (): void => { kept = new Map(); };
/** The rows and columns of the open one, beside its name. */
const [size, setSize] = createSignal<{ path: string; text: string } | null>(null);
export const sizeOf = (path: string): string => { const s = size(); return s?.path === path ? s.text : ""; };
/** The one on the page. */
let now: { focus: () => void; again: () => void } | undefined;
/** Its file may be another by now. */
export const readAgain = (): void => now?.again();
export const focusTable = (): void => now?.focus();

const KEPT = 40, NEAR = 8, REST = 150, ONCE = 12;  // blocks that stay, rows drawn beyond the view, ms without scrolling before the bars are asked for, and of how many columns

/** fails: it can't be read as a table. */
export function DataTable(p: { path: string; name: string; fails: (why: string) => void }): JSX.Element {
  const { path, fails } = untrack(() => ({ path: p.path, fails: p.fails }));
  const mine: Kept = kept.get(path) ?? { file: null, blocks: new Map<string, Block>(), looks: new Map<number, Look>(), bars: new Map<number, Bars | null>(), y: 0, x: 0 };
  kept.set(path, mine);
  const [file, setFile] = createSignal(mine.file), [y, setY] = createSignal(mine.y), [x, setX] = createSignal(mine.x), [box, setBox] = createSignal({ w: 0, h: 0 });
  const [seat, setSeat] = createSignal(0), [news, setNews] = createSignal(0), [open, setOpen] = createSignal(false), [counted, setCounted] = createSignal(0), [tip, setTip] = createSignal<{ x: number; text: string } | null>(null);  // seat: how far the box has gone, which is y unless the table is longer than a box can be. news: counts what was read
  const rows = (): number => file()?.rows ?? 0, heads = (): readonly Head[] => file()?.columns ?? [];
  const spots = createMemo(() => lay(heads(), rows(), box().w)), high = createMemo(() => heightOf(rows())), room = (): number => Math.max(0, box().h - spots().head - EDGE);
  const first = createMemo(() => Math.max(0, Math.floor(y() / ROW) - NEAR)), last = createMemo(() => Math.min(rows(), Math.ceil((y() + room()) / ROW) + NEAR));
  const seen = createMemo(() => edges(spots(), x(), box().w)), from = (): number => seen()[0], to = (): number => seen()[1];
  const lines = createMemo(() => Array.from({ length: Math.max(0, last() - first()) }, (_, i) => first() + i)), across = createMemo(() => Array.from({ length: Math.max(0, to() - from()) }, (_, i) => from() + i));
  let area: HTMLDivElement | undefined, hint: HTMLDivElement | undefined, gone = false, busy = false, counting = false, top = 0, still = 0, rest = 0, drag: { down: boolean; at: number; was: number } | null = null;

  const end = (): number => Math.max(0, untrack(rows) * ROW - untrack(room));
  /** To this height of the whole table. The box itself can only be as high as a browser allows (tabling.ts). */
  function go(to: number, left = untrack(x)): void {
    if (!area) return;
    const at = Math.min(Math.max(0, to), end());
    area.scrollTop = top = drawnTop(at, end(), untrack(high) - untrack(room));
    area.scrollLeft = left;
    setSeat(top = area.scrollTop); setY(at); setX(area.scrollLeft); flush(); after();
  }
  function moved(): void {
    if (gone || !area?.isConnected) return;  // a last one can come when it is off the page, where all is 0
    const next = scrolled(untrack(y), area.scrollTop - top, end(), untrack(rows) * ROW === untrack(high) ? area.scrollTop : undefined);
    setSeat(top = area.scrollTop); setY(next); setX(area.scrollLeft); flush(); after();
    clearTimeout(still);
    if (untrack(rows) * ROW > MOST) still = window.setTimeout(() => { if (!drag) go(untrack(y)); }, 150);  // leaves room to scroll on, both ways
  }
  function after(): void {
    mine.y = untrack(y); mine.x = untrack(x);
    void read();
    clearTimeout(rest); rest = window.setTimeout(() => void count(), REST);
  }

  async function begin(): Promise<void> {
    const had = untrack(file), got = await ask<Partial<Shown> & { same?: boolean }>({ type: "table_open", path, was: had?.stamp });
    if (gone || got.same) return;
    if (got.why || !got.columns) { mine.file = null; fails(got.why ?? "This table couldn't be read."); return; }
    const now: Shown = { stamp: got.stamp, rows: got.rows ?? 0, notes: got.notes ?? [], columns: got.columns };
    mine.blocks.clear(); mine.looks.clear(); mine.bars.clear(); setCounted((n) => n + 1); setTip(null); mine.file = now;
    setFile(now); says(now);
    flush(); go(mine.y, mine.x);
  }
  const says = (f: Shown): void => { setSize({ path, text: `${f.rows.toLocaleString("en")} ${f.rows === 1 ? "row" : "rows"}, ${f.columns.length.toLocaleString("en")} ${f.columns.length === 1 ? "column" : "columns"}` }); };
  /** One question at a time, always for what is in view now. */
  async function read(): Promise<void> {
    if (busy || gone) return;
    busy = true;
    for (let tries = 0; tries < 50 && !gone; tries++) {
      const now = untrack(file), want = now && wanted(mine.blocks, untrack(first), untrack(last), untrack(from), untrack(to), now);
      if (!now || !want) break;
      const got = await ask<{ rows?: (string | null)[][]; void?: [number, number, string][]; changed?: boolean }>({ type: "table_rows", path, was: now.stamp, from: want.from, to: want.to, columns: want.columns });
      if (gone || now !== untrack(file)) continue;
      if (got.changed) { void begin(); break; }
      if (!got.rows) { fails(got.why ?? "These rows couldn't be read."); break; }
      const block = fetched(want, got.rows, got.void ?? []);
      for (const [i, look] of looks(block, now.columns)) if (!mine.looks.has(i)) mine.looks.set(i, look);  // from the first rows that were seen, so that no number changes its form later
      mine.blocks.delete(want.key); mine.blocks.set(want.key, block);
      for (const old of [...mine.blocks.keys()].slice(0, -KEPT)) mine.blocks.delete(old);
      setNews((n) => n + 1); flush(); tries = 0;
    }
    busy = false;
  }
  /** The bars of the columns in view, after their rows. */
  async function count(): Promise<void> {
    const now = untrack(file);
    if (counting || gone || !now) return;
    if (busy) { rest = window.setTimeout(() => void count(), REST); return; }
    const columns = untrack(() => [0, ...across()]).filter((i) => i < now.columns.length && !mine.bars.has(i)).slice(0, ONCE);
    if (!columns.length) return;
    counting = true;
    const got = await ask<{ bars?: [number, Bars | null][]; changed?: boolean }>({ type: "table_bars", path, was: now.stamp, columns });
    counting = false;
    if (gone) return;
    if (now === untrack(file)) {
      if (got.changed) { void begin(); return; }
      if (!got.bars) return;  // the next scrolling asks again
      for (const [i, b] of got.bars) mine.bars.set(i, b);
      setCounted((n) => n + 1); flush();
    }
    void count();
  }
  const cell = (row: number, col: number): { text: string; void: boolean } => {
    news();
    const block = mine.blocks.get(blockOf(row, col)), head = heads()[col], i = row % ROWS, k = col % COLS, lost = block?.void.get(`${i},${k}`);
    return !block || !head ? { text: "", void: false } : lost !== undefined ? { text: shownAs(lost, head, undefined), void: true } : { text: shownAs(block.rows[i]?.[k] ?? null, head, mine.looks.get(col)), void: false };
  };

  function key(e: KeyboardEvent): void {
    if (e.altKey || e.target !== area) return;
    const page = Math.max(ROW, Math.floor(untrack(room) / ROW - 1) * ROW), far = e.ctrlKey || e.metaKey, at = untrack(y), left = untrack(x), side = untrack(spots);
    const next = { ArrowDown: () => go(at + ROW), ArrowUp: () => go(at - ROW), PageDown: () => go(at + page), PageUp: () => go(at - page), ArrowRight: () => go(at, left + 80), ArrowLeft: () => go(at, left - 80),
      Home: () => (far ? go(0, 0) : go(at, 0)), End: () => (far ? go(end(), left) : go(at, side.wide)) }[e.key];
    if (!next || (far && e.key !== "Home" && e.key !== "End")) return;
    e.preventDefault(); next();
  }
  const bars = createMemo(() => ({ down: thumb(y(), rows() * ROW, room()), side: thumb(x(), spots().wide, box().w) }));
  const Bar_ = (q: { down: boolean }): JSX.Element => <Show when={(q.down ? bars().down : bars().side)}>{(b) =>
    <div class={["dt-bar", q.down ? "down" : "side"]} style={q.down ? { top: spots().head + "px" } : {}} onPointerDown={(e) => {
      if (e.button) return;
      e.preventDefault(); e.currentTarget.setPointerCapture(e.pointerId);
      const r = e.currentTarget.getBoundingClientRect(), at = q.down ? e.clientY - r.top : e.clientX - r.left, t = untrack(b);
      if (at < t.at || at > t.at + t.long) slide(q.down, at - t.long / 2);
      drag = { down: q.down, at: q.down ? e.clientY : e.clientX, was: untrack(b).at }; area?.focus({ preventScroll: true });
    }} onPointerMove={(e) => { if (drag) slide(drag.down, drag.was + (drag.down ? e.clientY : e.clientX) - drag.at); }} onPointerUp={() => { drag = null; after(); }} onPointerCancel={() => { drag = null; }}>
      <i style={q.down ? { top: b().at + "px", height: b().long + "px" } : { left: b().at + "px", width: b().long + "px" }} /></div>}</Show>;
  /** The thumb to this place of its bar. */
  function slide(down: boolean, at: number): void {
    const t = untrack(() => (down ? bars().down : bars().side));
    if (!t) return;
    const part = Math.min(1, Math.max(0, at / t.way));
    if (down) go(part * end()); else go(untrack(y), part * (untrack(spots).wide - untrack(box).w));
  }

  const its = { focus: () => area?.focus({ preventScroll: true }), again: () => void begin() };
  onSettled(() => {
    const el = area;
    if (!el) return undefined;
    const sizes = new ResizeObserver(() => { setBox({ w: el.clientWidth, h: el.clientHeight }); flush(); go(untrack(y)); });
    sizes.observe(el);
    now = its;
    const had = untrack(file);
    if (had) says(had);
    void begin();
    return () => { sizes.disconnect(); };
  });
  onCleanup(() => { gone = true; clearTimeout(still); clearTimeout(rest); if (now === its) now = undefined; });
  const Number_ = (q: { row: number }): JSX.Element => <span class="dt-no" role="rowheader">{(q.row + 1).toLocaleString("en")}</span>;
  const Cell = (q: { row: number; col: number; key?: boolean }): JSX.Element => { const c = createMemo(() => cell(q.row, q.col)); return <span class={["dt-c", { r: heads()[q.col]?.kind === "number", key: q.key, void: c().void }]} role="cell" aria-colindex={q.col + 2} style={{ width: spots().wides[q.col] + "px" }}>{c().text}</span>; };
  /** Under the bar, and inside the table. */
  function show(x: number, text: string): void {
    setTip({ x, text }); flush();
    const half = (hint?.offsetWidth ?? 0) / 2 + 4, wide = untrack(box).w;
    setTip({ x: Math.max(half, Math.min(wide - half, x)), text }); flush();
  }
  const BarsOf = (q: { col: number }): JSX.Element => {
    const all = createMemo((): readonly Bar[] | null | undefined => { counted(); const b = mine.bars.get(q.col); return b ? barred(b, (spots().wides[q.col] ?? 0) - 20) : b; });
    return <span class="dt-bars" aria-hidden="true" onPointerLeave={() => setTip(null)}><Show when={all() !== undefined} fallback={<i class="wait" />}><For each={all() ?? []}>{(b) =>
      <i style={{ left: b.left + "px", width: b.wide + "px" }} onPointerEnter={(e) => { const r = e.currentTarget.getBoundingClientRect(), o = e.currentTarget.closest(".dt-box")?.getBoundingClientRect(); show(r.left + r.width / 2 - (o?.left ?? 0), b.says); }}><s style={{ height: b.high + "px" }} /></i>}</For></Show></span>;
  };
  const Top = (q: { col: number; key?: boolean }): JSX.Element => <Show when={heads()[q.col]}>{(c) => <div class={["dt-h", { key: q.key }]} role="columnheader" aria-colindex={q.col + 2} style={{ width: spots().wides[q.col] + "px" }}>
    <div><FileIcon name={c().kind} /><b>{c().name}</b></div><BarsOf col={q.col} /><small><span>{inside(c())}</span><Show when={gaps(c(), rows())}>{(text) => <span>{text()}</span>}</Show></small></div>}</Show>;
  return <div class="dt">
    <Show when={!file()}><div class="fv-why"><p>Reading {p.name}</p></div></Show>
    <div class="dt-box">
      <div class="dt-in" tabindex="0" role="table" aria-label={p.name} aria-rowcount={rows() + 1} aria-colcount={heads().length + 1} ref={(el) => { area = el; }} onScroll={moved} onKeyDown={key}>
        <Show when={file()}><div class="dt-all" style={{ width: spots().wide + "px", height: high() + spots().head + EDGE + "px" }}>
          <div class="dt-head" role="row" aria-rowindex={1} style={{ height: spots().head + "px" }}><div class="dt-stay" style={{ width: spots().stay + "px" }}><span class="dt-no" /><Top col={0} key /></div><span style={{ width: (spots().at[from()] ?? 0) + "px" }} /><For each={across()}>{(c) => <Top col={c} />}</For></div>
          <div class="dt-rows" style={{ top: spots().head + seat() - y() + first() * ROW + "px" }}><For each={lines()}>{(row) => <div class="dt-l" role="row" aria-rowindex={row + 2}>
            <div class="dt-stay" style={{ width: spots().stay + "px" }}><Number_ row={row} /><Cell row={row} col={0} key /></div><span style={{ width: (spots().at[from()] ?? 0) + "px" }} /><For each={across()}>{(c) => <Cell row={row} col={c} />}</For></div>}</For></div></div></Show>
      </div><Show when={tip()}>{(t) => <div class="dt-tip" role="tooltip" ref={(el) => { hint = el; }} style={{ "--x": t().x + "px", top: spots().head + 4 + "px" }}>{t().text}</div>}</Show><Bar_ down={true} /><Bar_ down={false} /></div>
    <Show when={file()?.notes.length}><button type="button" class={["dt-foot", { open: open() }]} aria-expanded={open() ? "true" : "false"} aria-label="How this file was read" onClick={() => { setOpen((v) => !v); flush(); }}><FileIcon name="warn" /><span><For each={open() ? file()?.notes ?? [] : file()?.notes.slice(0, 1) ?? []}>{(n) => <span>{n}</span>}</For></span>
      <Show when={!open() && (file()?.notes.length ?? 0) > 1}><em>+{(file()?.notes.length ?? 1) - 1}</em></Show></button></Show>
  </div>;
}
hear("project", forgetTables);
