// The lines of a change. Only those in view are drawn, so 1 MB opens as fast as a page; for the same reason the
// browser's own find can't see the rest, and Ctrl+F opens a small find line here.
import { createMemo, createSignal, flush, For, onCleanup, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import { LONG, over, part } from "./filecode";
import type { Piece, Span } from "./filecode";
import { moved } from "./filesheet";
import type { Hit, Part, Sheet } from "./filesheet";

const ROW = 19, MORE = 25, STEP = 500;  // px of a line (files.css), lines drawn beyond the view, letters by which a very long line moves on
const HITS = 5000, KEEP = 3000;  // found places at most, lines kept drawn while text is selected over them
const GAP = 26;  // px between the numbers and the text (files.css)

interface Props { sheet: Sheet; name: string }

const [top, setTop] = createSignal(0), [left, setLeft] = createSignal(0), [box, setBox] = createSignal({ w: 0, h: 0, ch: 8 });
const [query, setQuery] = createSignal<string | null>(null), [picked, setPicked] = createSignal(0);  // null: the find line is away
let area: HTMLDivElement | undefined, all = false;  // all: Ctrl+A, also what isn't drawn

export const focusText = (): void => area?.focus({ preventScroll: true });
/** The line of the file at the top of the view. */
export const topLine = (sheet: Sheet): number => sheet.line(Math.ceil((area?.scrollTop ?? 0) / ROW)).now;
const inView = (row: number): boolean => { const y = row * ROW - (area?.scrollTop ?? 0); return y >= 0 && y + ROW <= (area?.clientHeight ?? 0); };
const scrollTo = (y: number, x?: number): void => {
  if (!area) return;
  area.scrollTop = Math.max(0, y);
  if (x !== undefined) area.scrollLeft = x;
  setTop(area.scrollTop); setLeft(area.scrollLeft);
};
/** Another file: from its start, or with this row a third down the view. */
export function startAt(row: number): void { setQuery(null); flush(); scrollTo(row ? row * ROW - Math.round((area?.clientHeight ?? 0) / 3) : 0, 0); flush(); }
/** The same file with new text: what was at the top stays there. */
export function stayAt(was: Sheet, is: Sheet): void { const y = area?.scrollTop ?? 0, i = Math.floor(y / ROW); scrollTo(y + (moved(was, is, i) - i) * ROW); flush(); }

export function openFind(): void {
  const chosen = String(getSelection() ?? "");
  setQuery((q) => (chosen && !chosen.includes("\n") ? chosen : q ?? ""));
  flush();
  const input = area?.parentElement?.querySelector<HTMLInputElement>(".fv-find input");
  input?.focus(); input?.select();
}
/** Esc: true when there was a find line to close. */
export function closeFind(): boolean { if (query() === null) return false; setQuery(null); flush(); focusText(); return true; }

const Pieces = (p: { of: Piece[] }): JSX.Element => <For each={p.of}>{([text, look]) => (look ? <span class={look}>{text}</span> : text)}</For>;

/** An old piece: struck by a line behind its letters. One of signs only gets room around it, or the line would hide it. */
const Old = (p: { of: Piece[] }): JSX.Element => {
  const text = () => p.of.map(([t]) => t).join(""), minus = () => (/^-[\p{L}\p{N}]/u.test(text()) ? 1 : 0);
  return <><Show when={minus()}><del class="sign">-</del></Show><del class={{ sign: !/[\p{L}\p{N}]/u.test(text()) }}><Pieces of={part(p.of, minus(), Infinity)} /></del></>;
};
/** Those of a very long line that are in its drawn stretch. */
const here = (all: readonly Part[], from: number, to: number): Part[] => all.filter((b) => (b.as === "cut" ? b.from >= from && b.to <= to : b.to > from && b.from < to));
const Bits = (p: { of: Piece[]; parts: readonly Part[]; from: number }): JSX.Element => <For each={here(p.parts, p.from, p.of.reduce((n, [t]) => n + t.length, p.from))}>{(b) => {
  const its = () => part(p.of, b.from - p.from, b.to - p.from);
  return b.as === "cut" ? <del class="cut" role="img" aria-label="spaces removed" /> : b.as === "old" ? <Old of={its()} /> : b.as === "now" ? <ins><Pieces of={its()} /></ins> : <Pieces of={its()} />;
}}</For>;
const SIGN: Record<string, string> = { add: "added", del: "removed", edit: "changed" };

const Row = (p: { i: number; hits: readonly Span[]; now: Span | undefined } & Props): JSX.Element => {
  const line = createMemo(() => p.sheet.line(p.i));
  const from = createMemo(() => (line().text.length > LONG ? Math.max(0, Math.floor(left() / box().ch / STEP) - 1) * STEP : 0));
  const pieces = createMemo(() => {
    const l = line(), a = from(), b = a + Math.ceil(box().w / box().ch / STEP + 3) * STEP;
    const cut = (s: readonly Span[]): Span[] => (a ? s.map(([x, y]): Span => [Math.max(0, x - a), y - a]).filter(([, y]) => y > 0) : [...s]);
    const base: Piece[] = l.text.length > LONG ? [[l.text.slice(a, b), ""]] : l.pieces;
    return over(over(over(base, cut(l.words), "w"), cut(p.hits), "f"), p.now ? cut([p.now]) : [], "f-now");
  });
  return <div class={["fv-l", line().kind]}>
    <span class="fv-g">
      <b>{line().kind === "add" || line().kind === "gap" ? "" : line().old}</b>
      <b>{line().kind === "del" || line().kind === "gap" ? "" : line().now}</b>
      <i class="fv-s" role={SIGN[line().kind] ? "img" : undefined} aria-label={SIGN[line().kind]} />
    </span><span class="fv-t" style={{ "margin-left": from() + "ch" }}><Show when={line().parts.length} fallback={<Pieces of={pieces()} />}><Bits of={pieces()} parts={line().parts} from={from()} /></Show>{"\n"}</span></div>;
};

export const FileText = (p: Props): JSX.Element => {
  let zeros: HTMLSpanElement | undefined;
  const rows = createMemo((last?: number[]): number[] => {
    const count = p.sheet.texts.length;
    let from = Math.max(0, Math.floor(top() / ROW) - MORE), to = Math.min(count, Math.ceil((top() + box().h) / ROW) + MORE);
    const chosen = getSelection();
    const held = last?.length && chosen && !chosen.isCollapsed && area?.contains(chosen.anchorNode) ? last : null;  // a line that goes would take the selection along
    if (held && Math.max(to, (held.at(-1) ?? 0) + 1) - Math.min(from, held[0] ?? 0) < KEEP) { from = Math.min(from, held[0] ?? 0); to = Math.min(count, Math.max(to, (held.at(-1) ?? 0) + 1)); }
    return Array.from({ length: Math.max(0, to - from) }, (_, k) => from + k);
  });
  const hits = createMemo((): Hit[] => { const q = query(); return q ? p.sheet.find(new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "giu"), HITS) : []; });
  const byRow = createMemo(() => {
    const out = new Map<number, Span[]>();
    for (const h of hits()) { const its = out.get(h.row); if (its) its.push(h.span); else out.set(h.row, [h.span]); }
    return out;
  });
  const now = () => hits()[picked()];
  function go(to: number): void {
    const n = hits().length;
    if (!n) return;
    setPicked((to + n) % n); flush();
    const h = now();
    if (!h) return;
    const x = h.span[0] * box().ch, seen = x >= left() && x < left() + box().w - 160;
    scrollTo(inView(h.row) ? area?.scrollTop ?? 0 : h.row * ROW - Math.round(box().h / 3), seen ? undefined : Math.max(0, x - box().w / 3));
  }
  function typed(q: string): void {
    setQuery(q); flush();
    const from = Math.floor(top() / ROW), i = hits().findIndex((h) => h.row >= from);
    go(Math.max(0, i));
  }
  function key(e: KeyboardEvent): void {
    all = (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a" || (all && (e.ctrlKey || e.metaKey));
    if (!all || e.key.toLowerCase() !== "a" || !area) return;
    e.preventDefault();
    getSelection()?.selectAllChildren(area);
  }
  function copy(e: ClipboardEvent): void {
    if (!all) return;
    e.preventDefault();
    e.clipboardData?.setData("text/plain", untrack(() => p.sheet).copy());
  }
  onSettled(() => {
    const el = area;
    if (!el) return;
    const size = new ResizeObserver(() => { setBox({ w: el.clientWidth, h: el.clientHeight, ch: (zeros?.offsetWidth ?? 800) / 100 || 8 }); });
    size.observe(el);
    return () => size.disconnect();
  });
  onCleanup(() => { area = undefined; });
  return <>
    <div class="fv-text" tabindex="0" role="region" aria-label={p.name} ref={(el) => { area = el; }} onScroll={() => { if (area) { setTop(area.scrollTop); setLeft(area.scrollLeft); } }}
      onKeyDown={key} onCopy={copy} onPointerDown={() => { all = false; }} style={{ "--digits": p.sheet.digits + "ch" }}>
      <span class="fv-zeros" aria-hidden="true" ref={(el) => { zeros = el; }}>{"0".repeat(100)}</span>
      <div class="fv-all" style={{ height: p.sheet.texts.length * ROW + "px", width: `calc(${2 * p.sheet.digits + p.sheet.wide}ch + ${GAP * 2 + 20}px)` }}>
        <div class="fv-in" style={{ top: (rows()[0] ?? 0) * ROW + "px" }}>
          <For each={rows()}>{(i) => <Row i={i} hits={byRow().get(i) ?? []} now={now()?.row === i ? now()?.span : undefined} sheet={p.sheet} name={p.name} />}</For></div></div>
    </div>
    <Show when={query() !== null}><div class="fv-find">
      <input type="text" spellcheck="false" autocomplete="off" placeholder="Find" aria-label="Find in this file" value={query() ?? ""} onInput={(e) => typed(e.currentTarget.value)}
        onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); go(picked() + (e.shiftKey ? -1 : 1)); } }} />
      <span data-tip="Enter: next, Shift+Enter: back" aria-live="polite">{query() ? (hits().length ? `${picked() + 1} of ${hits().length}${hits().length >= HITS ? "+" : ""}` : "none") : ""}</span>
    </div></Show>
  </>;
};
