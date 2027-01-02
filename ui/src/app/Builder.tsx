// The Chart Builder: the file's columns on the left, and y, x, group and split as places on the chart itself. It lies over the chat and never moves it.
// Every change is one commit() of one state (building.ts). The old picture stays until mentat's numbers for the new one are here, then it glides.
import { createEffect, createMemo, createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import { calm } from "../chart/glide";
import { large, legend } from "../chart/view";
import type { Its } from "../chart/view";
import type { Chart } from "../shared/charts";
import { empty, first, found, held, ideas, inside, KINDS, off, ORDER, PLACES, put, route, same, says as wouldSay, stateOf, TAKES } from "./building";
import type { Built, Column, Columns, Kind, Place, State } from "./building";
import { carrier, middle, moved } from "./carry";
import type { Carried, Spot } from "./carry";
import { FileIcon } from "./fileicons";
import { filters } from "./Filters";
import { ask, hear } from "./host";
import { notice } from "./Dialogs";
import { many } from "./Many";
import { FitSwitch } from "./FitSwitch";
import type { Key } from "../chart/heat";
import { Plot } from "./Plot";
import { waiting } from "./leftRows";
import { inTerminal } from "./Terminal";

/** What the colors of a heatmap mean, over it. */
export const Ramp = (p: { of: Key | undefined }): JSX.Element => <Show when={p.of}>{(k) => <span class="ch-ramp">{k().low}<i class={k().two ? "two" : ""} />{k().high}</span>}</Show>;

/** of: the state that `now` answers. */
interface Draft { s: State; past: readonly State[]; start: State; now: Built; of: string; file?: Columns; seen: Map<string, Built> }
let drafts = new Map<string, Draft>();  // of the open tabs, so that a look at another one loses nothing
export const forgetDrafts = (): void => { drafts = new Map(); };
/** With its tab only one in which nothing was changed goes, unless it is for good. */
export const forgetDraft = (key: string, good: boolean): void => { const d = drafts.get(key); if (d && (good || same(d.s, d.start))) drafts.delete(key); };
export const hasDraft = (key: string): boolean => drafts.has(key);

let aside = (): void => undefined;  // the chat is another one now: what is open lets it be seen
for (const type of ["restored", "cleared"]) hear(type, () => aside());

const ROWS = 200, SLOW = 300, FLY = 220, LOOK = 150, GONE = 90, EDGE = 10, EASE = "cubic-bezier(.2,.7,.2,1)";
/** What its numbers depend on. Single readings come with them. */
const asked = (s: State): string => JSON.stringify([s.at, s.kind, s.per, s.by, s.sort, s.fit, s.where, s.course]);

/** Words that fade in when they change. */
function Say(p: { text: string }): JSX.Element {
  let e: HTMLSpanElement | undefined, was: string | undefined;
  createEffect(() => p.text, (now) => { if (was !== undefined && was !== now && !calm()) e?.animate([{ opacity: 0.15 }, { opacity: 1 }], { duration: 180, easing: "ease-out" }); was = now; });
  return <span ref={(el) => { e = el; }}>{p.text}</span>;
}

export function Builder(p: { id: string; chart: Chart; its: Its; leave: (made?: { chart: Chart; its: Built }) => void }): JSX.Element {
  const { id, chart, its, leave } = untrack(() => ({ id: p.id, chart: p.chart, its: p.its, leave: p.leave })), name = chart.path.split("/").pop() ?? chart.path;
  const start = stateOf(chart, its), kept: Draft = drafts.get(id) ?? { s: start, past: [], start, now: its, of: asked(start), seen: new Map<string, Built>() };
  drafts.set(id, kept);
  const [s, setS] = createSignal(kept.s), [now, setNow] = createSignal<Built>(kept.now), [file, setFile] = createSignal<Columns | undefined>(kept.file), [past, setPast] = createSignal(kept.past);
  const [aimed, setAimed] = createSignal<Place | "filter" | null>(null), [sought, setSought] = createSignal(""), [line, setLine] = createSignal(""), [lost, setLost] = createSignal(""), [slow, setSlow] = createSignal(false), [menu, setMenu] = createSignal<Place | null>(null);
  const [over, setOver] = createSignal<Kind | null>(null), [row, setRow] = createSignal(""), [flying, setFlying] = createSignal<readonly string[]>([]), [spot, setSpot] = createSignal({ x: 0, y: 0 }), [size, setSize] = createSignal({ w: 0, h: 0, up: 0 });
  // While a column is carried: which, the place it is over, and the chart that it would make there. That one is only looked at, `s` and `now` stay.
  const [carried, setCarried] = createSignal<Column | null>(null), [onto, setOnto] = createSignal<Place | null>(null), [trial, setTrial] = createSignal<{ s: State; its: Built } | null>(null), [sifting, setSifting] = createSignal(false);  // sifting: it is over the place for filters
  let root: HTMLDivElement | undefined, stage: HTMLDivElement | undefined, turn = 0, lineTimer = 0, slowTimer = 0, leaving = false, counting = false, owed = false, trying: State | null = null, tryTimer = 0, asking: { key: string; got: Promise<Built> } | null = null, drag: ReturnType<typeof carrier> | undefined, last = "", sliding = false, slideTo: State | null = null, heldOn = false;
  const flights = new Map<string, () => void>();

  const all = createMemo(() => file()?.columns ?? []), look = createMemo(() => trial()?.s ?? s()), answer = createMemo(() => trial()?.its ?? now()), bare = createMemo(() => empty(look()));
  const kinds = createMemo(() => (bare() ? file()?.kinds : answer().kinds)), kind = createMemo(() => (bare() ? null : answer().kind ?? (answer().kinds ? null : look().kind)));
  const nameOf = (k: Kind): string => (k === "trend" && all().find((c) => c.name === look().at.x)?.kind !== "time" ? "Boxes" : KINDS[k]);
  const says = (k: Kind): string => { const no = kinds()?.[k]; return no ? `${k === "trend" ? "Trend" : KINDS[k]}: ${no}` : nameOf(k); };
  const called = createMemo(() => { const o = over(), k = kind(); const mine = ORDER.find((one) => one === k); return o ? says(o) : mine ? nameOf(mine) : "Chart type"; });
  const shown = createMemo<Its>(() => (bare() || answer().why ? {} : { ...answer(), dots: s().dots }));
  const side = many(shown), face = createMemo<Built>(() => (bare() ? undefined : large(side.its())) ?? answer()), chosen = createMemo(() => now().split);
  // The rows of a heatmap are its groups, so these stand at the left and y, its color, in the line over the chart.
  const turnedOver = createMemo(() => !empty(s()) && (now().kind ?? ((now().split?.tiles[0] ?? now()).heat ? "heatmap" : "")) === "heatmap"), leftOne = (): "y" | "group" => (turnedOver() ? "group" : "y"), wideOne = (): "y" | "group" => (turnedOver() ? "y" : "group");
  const key = createMemo(() => legend(shown()));
  const steps = createMemo(() => now().steps ?? []);
  const hits = createMemo(() => all().flatMap((c) => { const on = found(c.name, sought()); return on ? [{ c, on }] : []; }));
  const tab = createMemo(() => { const some = hits().slice(0, ROWS); return (some.find((h) => h.c.name === row()) ?? some[0])?.c.name; });  // the one row that Tab stops at
  const dots = createMemo(() => answer().kind === "trend" && Boolean((answer().split?.tiles[0] ?? answer()).line?.dots));
  const title = createMemo(() => (bare() ? "New chart" : answer().why ?? face().title ?? (answer().kind === null ? "No chart fits these columns" : `Reading ${name}`)));
  const about = createMemo(() => (bare() || answer().why || !answer().title ? (file() ? `${name}, ${(file()?.rows ?? 0).toLocaleString("en")} rows${file()?.long ? ", one per reading" : ` and ${all().length.toLocaleString("en")} columns`}` : lost()) : face().about ?? ""));
  const cant = (c: Column): boolean => { const a = aimed(); return a === "filter" ? !c.different || Boolean(c.of) : Boolean(a && c.no[a]); };
  const words = (q: Place): { no: boolean; what: string; more: string } => { const c = carried(); return c ? wouldSay(s(), all(), c, q) : { no: false, what: q, more: TAKES[q] }; };

  /** A short word on what was refused, or what comes next. Its room is always there. */
  const tell = (text: string): void => { clearTimeout(lineTimer); setLine(text); if (text) lineTimer = window.setTimeout(() => { setLine(""); flush(); }, 5000); };
  const store = (): void => { Object.assign(kept, { s: untrack(s), past: untrack(past), now: untrack(now), file: untrack(file) }); };

  // ---- Its numbers
  const wait = (on: boolean): void => { clearTimeout(slowTimer); if (on) slowTimer = window.setTimeout(() => { setSlow(true); flush(); }, SLOW); else setSlow(false); };
  /** mentat drops the older of two questions, so one that is on its way is never asked again. */
  function request(want: State): Promise<Built> {
    const key = asked(want);
    if (asking?.key === key) return asking.got;
    const got = ask<Built>({ type: "chart_build", path: chart.path, at: want.at, ...(want.kind && { kind: want.kind }), ...(want.per && { per: want.per }), ...(want.by && { by: want.by }), ...(want.sort && { sort: want.sort }), ...(want.fit && { fit: want.fit }), where: want.where, course: want.course });
    const mine = { key, got };
    asking = mine; void got.finally(() => { if (asking === mine) asking = null; });
    return got;
  }
  function keep(want: State, next: Built): Built {
    if (next.why) return { ...next, kinds: next.kinds ?? untrack(now).kinds };
    kept.seen.set(asked(want), next); for (const old of [...kept.seen.keys()].slice(0, -20)) kept.seen.delete(old);
    return next;
  }
  /** What was let go before its numbers came leaves the look before it standing until now. */
  const seenThrough = (want: State): void => { setTrial((t) => (t?.s === want ? null : t)); };
  /** counting: its question is on its way. owed: the one for a look pushed it aside, so it is asked again after that. */
  async function numbers(): Promise<void> {
    const mine = ++turn, want = untrack(s), had = kept.seen.get(asked(want)), begin = same(want, start) && !untrack(now).kinds;
    counting = owed = false;
    if (empty(want) || had) { wait(false); seenThrough(want); if (had) { setNow(had); kept.of = asked(want); } store(); flush(); return; }
    wait(true); counting = true;
    const got = await request(want);
    if (mine !== turn || got.dropped) return;
    counting = owed = false; if (!trying) wait(false);
    seenThrough(want);
    // At first the chart that is on the screen stays as it is: only what else would fit is new. Of a long table the words change, which name the column of readings.
    setNow(keep(want, begin && !got.why && untrack(now).title && !its.long?.name ? { ...got, ...untrack(now) } : got));
    kept.of = asked(want); store(); flush();
    if (leaving) back();
  }

  // ---- One step, and a chip that is seen on its way
  function ghost(c: string): HTMLElement {
    const e = document.createElement("div"), sign = (rowOf(c)?.parentElement ?? PLACES.map(chip).find((x) => x?.dataset.col === c))?.querySelector("svg")?.cloneNode(true);
    e.className = "cb-ghost"; e.append(...(sign ? [sign] : []), c); document.body.append(e);
    return e;
  }
  function fly(c: string, from: Spot, to: Spot, turnFrom: number, turnTo: number, fade = false, e = ghost(c)): void {
    flights.get(c)?.();
    e.classList.add("flying");
    const a = e.animate([{ transform: moved(from, turnFrom), opacity: 1 }, { transform: moved(to, turnTo), opacity: fade ? 0 : 1 }], { duration: FLY, easing: EASE, fill: "both" });
    const end = (): void => { if (flights.get(c) !== end) return; flights.delete(c); a.cancel(); e.remove(); setFlying((x) => x.filter((n) => n !== c)); flush(); };
    flights.set(c, end); a.onfinish = end;
    if (!fade) setFlying((x) => [...x, c]);
  }
  /** Chips whose place has moved, such as x under a chart without boxes, glide there as the marks do. */
  const rest = new Map<Place, Spot>();
  function slide(smooth: boolean): void {
    for (const q of PLACES) {
      const e = root?.querySelector<HTMLElement>(`.cb-slot.${q}`);
      if (!e) continue;
      const old = rest.get(q), from = middle(e.getBoundingClientRect());
      for (const a of e.getAnimations()) a.cancel();
      const to = middle(e.getBoundingClientRect()), edge = !e.matches(".x, .left") ? e.offsetWidth / 2 : 0;  // these begin at their left end
      rest.set(q, [to[0] - edge, to[1]]);
      const x = (e.dataset.runs ? from[0] - edge : old?.[0] ?? to[0]) - to[0] + edge, y = (old?.[1] ?? to[1]) - to[1];
      if (!smooth || !old || calm() || Math.abs(x) + Math.abs(y) < 1) continue;
      e.dataset.runs = "1";
      e.animate([{ translate: `${x}px ${y}px` }, { translate: "0 0" }], { duration: FLY, easing: EASE }).onfinish = () => { delete e.dataset.runs; };
    }
  }
  /** What stands at the left of the chart reads upwards. */
  const lies = (e: Element | null): number => (e?.closest(".cb-slot.left") ? -90 : 0);
  const chip = (q: Place): HTMLElement | null => root?.querySelector<HTMLElement>(`.cb-slot.${q} .held`) ?? null;
  const rowOf = (c: string): HTMLElement | null => [...root?.querySelectorAll<HTMLElement>(".cb-col") ?? []].find((e) => e.dataset.col === c)?.querySelector("span") ?? null;
  /** After a drag the chips that stayed where they were come back. */
  const appear = (): void => { if (!calm()) for (const q of PLACES) if (!untrack(flying).includes(untrack(s).at[q] ?? "")) chip(q)?.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 160, easing: "ease-out" }); };
  /** From what stands there to `next`. Undo is the same step without being one. `by`: the chip that was let go there. `part`: what goes on with this name is one step for undo. */
  function commit(next: State, back = false, by?: Carried, part = ""): void {
    const was = untrack(s);
    if (same(next, was)) return;
    for (const end of [...flights.values()]) end();
    const spots = new Map(PLACES.flatMap((q) => { const c = was.at[q], e = chip(q); return c && e ? [[c, { q, r: e.getBoundingClientRect(), t: lies(e) }] as const] : []; }));
    const on = untrack(past).at(-1), goes = !back && part && part === last && on;
    if (goes && same(on, next)) { setPast((x) => x.slice(0, -1)); part = ""; } else if (!back && !goes) setPast((x) => [...x, was]);  // typed and wiped out again is no step
    last = part;
    const had = kept.seen.get(asked(next));  // in the same step, so that the picture never turns back on its way
    if (had) { setNow(had); kept.of = asked(next); }
    leaving = false;
    setS(next); setAimed(null); setMenu(null); setTrial((t) => ((by || heldOn) && t && !had ? { s: next, its: t.its } : null)); setCarried(null); tell(""); flush();
    if (calm()) by?.e.remove();
    else {
      const turned = (q: Place): number => lies(chip(q));
      for (const q of PLACES) {
        const c = next.at[q], old = c === undefined ? undefined : spots.get(c), to = chip(q)?.getBoundingClientRect(), from = old?.r ?? (c === undefined ? undefined : rowOf(c)?.getBoundingClientRect());
        if (by && c === by.name) { if (to) fly(c, by.at, middle(to), by.tilt, turned(q), false, by.e); else by.e.remove(); }
        else if (c !== undefined && old?.q !== q && to && from) fly(c, middle(from), middle(to), old?.t ?? 0, turned(q));
      }
      for (const [c, { r, t }] of spots) { const to = held(next, c) ? undefined : rowOf(c)?.getBoundingClientRect(); if (to) fly(c, middle(r), middle(to), t, 0, true); }
      flush();
    }
    store();
    if (asked(next) !== asked(was)) void numbers();
  }

  /** While a knob is held the small charts stay where they are, also when another one is clearer now. */
  function inPlace(next: Built): Built {
    const old = untrack(now).split?.tiles.map((t) => t.name), { split } = next, at = (name: string): number => { const i = old?.indexOf(name) ?? -1; return i < 0 ? Infinity : i; };
    return split && old ? { ...next, split: { ...split, tiles: [...split.tiles].sort((a, b) => (at(a.name) === at(b.name) ? 0 : at(a.name) - at(b.name))) } } : next;
  }
  // ---- Filters. While a knob is held the chart follows it: one question at a time, and after it only the newest one.
  async function follow(): Promise<void> {
    if (sliding) return;
    sliding = true;
    for (let want = slideTo; want; want = slideTo === want ? null : slideTo) {
      const had = kept.seen.get(asked(want)), got = had ?? await request(want);
      if (got.dropped) continue;
      const its = had ?? keep(want, got);
      if (slideTo) { setTrial({ s: want, its: inPlace(its) }); flush(); }
    }
    sliding = false;
  }
  const sift = filters({ path: chart.path, where: () => look().where, columns: all, group: () => look().at.group, take: () => PLACES.map((q) => look().at[q]).find((name) => all().some((c) => c.of === "one" && c.name === name)), aimed: () => aimed() === "filter", hot: () => (sifting() ? carried()?.name ?? null : null), aim: () => aim("filter"),
    change: (where, part) => { heldOn = Boolean(slideTo); slideTo = null; leaving = false; if (same({ ...untrack(s), where }, untrack(s))) setTrial(null); else commit({ ...untrack(s), where }, false, undefined, part); heldOn = false; },
    look: (where) => { slideTo = where && { ...untrack(s), where }; if (slideTo) { owed ||= counting; counting = false; } if (slideTo) void follow(); else { setTrial(null); if (owed) void numbers(); } } });

  // ---- Dragging. The places say at once what would happen; the chart that it makes comes after a moment, as soon as it is counted.
  function source(on: Element): { name: string; from: HTMLElement; chip: boolean; turn: number } | undefined {
    if (on.closest(".cb-off, .cb-per, kbd")) return undefined;
    const e = on.closest<HTMLElement>(".cb-col, .cb-chip.held"), name = e?.dataset.col, isChip = e?.matches(".held") ?? false;
    if (!e || !name || !untrack(all).some((c) => c.name === name)) return undefined;
    return { name, from: isChip ? e : rowOf(name) ?? e, chip: isChip, turn: isChip ? lies(e) : 0 };
  }
  function begin(name: string): void {
    for (const end of [...flights.values()]) end();
    leaving = false;  // who takes up a column wants to stay
    setAimed(null); setMenu(null); setOver(null); tell(""); setCarried(untrack(all).find((c) => c.name === name) ?? null); flush();
  }
  const under = (x: number, y: number): Place | undefined => ([untrack(leftOne), "x", "split", untrack(wideOne)] as const).find((q) => { const r = root?.querySelector(`.cb-zone.${q}`)?.getBoundingClientRect(); return r && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom; });
  function hover(x: number, y: number): void {
    const r = sift.place()?.getBoundingClientRect(), on = Boolean(r && x >= r.left && x <= r.right && y >= r.top - EDGE && y <= r.bottom + EDGE);
    if (on !== untrack(sifting)) { setSifting(on); flush(); }
    const c = untrack(carried), st = untrack(s), at = on ? undefined : under(x, y), q = c && at ? route(st, c, at, untrack(all)) : null;
    if (!c || q === untrack(onto)) return;
    const want = q && !c.no[q] && st.at[q] !== c.name ? put(st, untrack(all), c.name, q) : null;
    clearTimeout(tryTimer); trying = want; if (!counting) wait(false); setOnto(q); flush();
    tryTimer = window.setTimeout(() => void preview(want), want ? LOOK : GONE);
  }
  async function preview(want: State | null): Promise<void> {
    const show = (to: ReturnType<typeof trial>): void => { setTrial(to); flush(); }, had = want && kept.seen.get(asked(want));
    if (!want || had) { show(want && had ? { s: want, its: had } : null); if (owed && !want) void numbers(); return; }
    owed ||= counting; counting = false; wait(true);
    tryTimer = window.setTimeout(() => show(null), SLOW);  // the look at the place before this one is over by then
    const got = await request(want);
    if (got.dropped) return;
    const its = keep(want, got);
    if (trying !== want) return;
    clearTimeout(tryTimer); wait(false); show({ s: want, its });
  }
  function letGo(c: Carried, drop: boolean): void {
    const q = untrack(onto), st = untrack(s), filter = drop && untrack(sifting), at = sift.place()?.getBoundingClientRect(), no = q ? untrack(carried)?.no[q] : undefined;
    clearTimeout(tryTimer); trying = null; if (!counting) wait(false); setOnto(null); setSifting(false);
    if (drop && q && !no && st.at[q] !== c.name) { commit(put(st, untrack(all), c.name, q), false, c); appear(); return; }
    setTrial(null); setCarried(null); flush();
    if (calm()) c.e.remove(); else if (filter && at) fly(c.name, c.at, middle(at), c.tilt, 0, true, c.e); else fly(c.name, c.at, c.home, c.tilt, c.turn, !c.chip, c.e);
    flush(); appear();
    if (filter) place(untrack(all).find((x) => x.name === c.name)!, "filter");
    if (drop && no) { tell(`${c.name}: ${no}`); flush(); }
    if (owed) void numbers();
  }

  const undo = (): void => { const last = untrack(past).at(-1); if (!last) return; setPast((x) => x.slice(0, -1)); commit(last, true); };
  const takeOff = (q: Place): void => { const c = untrack(s).at[q]; commit(off(untrack(s), q, untrack(all))); setRow(c ?? ""); flush(); (rowOf(c ?? "")?.closest("button") ?? root)?.focus(); };
  function place(c: Column, to?: Place | "filter"): void {
    const st = untrack(s), at = held(st, c.name), want = to ?? untrack(aimed);
    if (want === "filter") { setAimed(null); tell(c.of ? `${c.name}: filter by another column` : c.different ? "" : `${c.name}: it is empty`); if (c.different && !c.of) sift.open(c.name); flush(); return; }
    const q = want ?? (at ? undefined : first(st, c, untrack(all)));
    if (!q && at) { if (!calm()) chip(at)?.animate([{ scale: 1 }, { scale: 1.07 }, { scale: 1 }], { duration: 240 }); return; }  // only points at it
    const no = q ? c.no[q] : c.no.x ?? c.no.group ?? c.no.y ?? "fits no place";
    if (!q || no) tell(`${c.name}: ${no}`); else if (at === q) { setAimed(null); tell(""); } else commit(put(st, untrack(all), c.name, q));
    flush();
  }
  const aim = (q: Place | "filter"): void => { const on = untrack(aimed) !== q; setAimed(on ? q : null); tell(on ? (q === "filter" ? "Now choose a column to filter by" : `Now choose a column for ${q}`) : ""); flush(); if (on) root?.querySelector<HTMLInputElement>(".cb-find input")?.focus(); };
  function pickKind(k: Kind): void {
    const no = untrack(kinds)?.[k];
    if (no) tell(says(k)); else if (k !== untrack(kind) && !untrack(bare)) commit({ ...untrack(s), kind: k });
    flush();
  }
  const closeMenu = (): void => { const q = untrack(menu); setMenu(null); flush(); root?.querySelector<HTMLElement>(`.cb-slot.${q} .cb-per`)?.focus(); };
  function openMenu(q: Place): void { setMenu(untrack(menu) === q ? null : q); flush(); root?.querySelector<HTMLElement>('.cb-pop [aria-checked="true"]')?.focus(); }

  /** Back to the chat. What was changed stays as a chart of its own beside the first one. */
  function back(): void {
    const made = untrack(now), st = untrack(s);
    if (!leaving && !same(st, kept.start) && !empty(st) && kept.of !== asked(st)) { leaving = true; return; }  // its numbers are on their way; asked twice it goes without them
    drafts.delete(id);
    if (same(st, kept.start) || empty(st) || kept.of !== asked(st) || !made.what || !made.title) { leave(); return; }
    leave({ chart: { path: chart.path, what: made.what, head: made.title, made: true, ...(made.long && { long: made.long }), ...(made.what.chart === "compare" ? { step: made.per ?? "" } : {}) }, its: { ...made, dots: st.dots } });
  }

  // ---- Keys
  function keys(e: KeyboardEvent): void {
    const at = e.target instanceof HTMLElement ? e.target : document.body, mine = root?.contains(at) ?? false;
    if (!root || e.isComposing || inTerminal() || document.body.classList.contains("set-open") || !(mine || at === document.body || at.closest("#fileView") && e.key === "Escape")) return;
    if (drag?.on()) {  // the keys wait until it is let go
      if (e.key === "Escape" || (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") drag.cancel();
      else if (e.ctrlKey || e.metaKey || e.altKey || /^F\d/.test(e.key)) return;
      e.preventDefault(); e.stopImmediatePropagation(); return;
    }
    if (e.key === "Escape" && sift.letGo()) { e.preventDefault(); e.stopImmediatePropagation(); return; }
    const typed = at instanceof HTMLInputElement ? at.value : "", sifted = at.closest(".cb-filters, .cb-fchips");
    if (e.key === "Escape") { if (untrack(menu)) closeMenu(); else if (untrack(aimed)) { setAimed(null); tell(""); } else if (sifted && at instanceof HTMLInputElement) root.focus({ preventScroll: true }); else if (typed && !sifted) setSought(""); else if (!side.all()) back(); }
    else if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "z" && !typed) undo();
    else if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && !e.ctrlKey && !e.metaKey && !e.altKey && !at.closest("input, .cb-filters, .cb-pop, [role=slider]") && side.go(e.key === "ArrowRight" ? 1 : -1)) { /* the next page, or the next large one */ }
    else return;
    flush(); e.preventDefault(); e.stopImmediatePropagation();
  }
  /** Along the rows of `of`, from the one that has the keyboard. */
  const step = (e: KeyboardEvent, of: string, by: number): void => { const rows = [...root?.querySelectorAll<HTMLElement>(of) ?? []]; e.preventDefault(); rows[rows.findIndex((x) => x === document.activeElement) + by]?.focus(); };
  function rowKey(e: KeyboardEvent, c: Column): void {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const to = ({ y: "y", x: "x", g: "group", s: "split", f: "filter" } as const)[e.key.toLowerCase()], at = held(untrack(s), c.name);
    if (e.key === "ArrowDown" || e.key === "ArrowUp") step(e, ".cb-col", e.key === "ArrowDown" ? 1 : -1);
    else if (to) { e.preventDefault(); place(c, to); }
    else if ((e.key === "Delete" || e.key === "Backspace") && at) { e.preventDefault(); takeOff(at); }
  }
  function findKey(e: KeyboardEvent): void {
    const only = untrack(hits);
    if (e.key === "ArrowDown") step(e, ".cb-col", 1); else if (e.key === "Enter" && only.length === 1 && only[0]) place(only[0].c);
  }

  /** mentat waits for an answer in the chat, which can't be seen from here. Later, since a notice draws at once. */
  const asks = (on: boolean): void => queueMicrotask(() => {
    const sign = { notice: "chart-asks", text: "mentat is waiting for your answer" };
    notice(on && root?.isConnected ? { ...sign, act: { label: "Back to the chat", icon: "back", press: back } } : { ...sign, gone: true });
  });
  createEffect(waiting, asks);
  onSettled(() => {
    document.body.classList.add("cb-on");
    window.addEventListener("keydown", keys, true);
    if (root) drag = carrier({ root, source, ghost, begin, over: hover, end: letGo });
    const fit = new ResizeObserver(() => { if (stage) { setSize({ w: stage.clientWidth, h: stage.clientHeight, up: stage.offsetTop - (root?.querySelector<HTMLElement>(".ch-legend")?.offsetTop ?? 0) }); flush(); slide(false); } });
    if (stage) fit.observe(stage);
    root?.focus({ preventScroll: true });
    if (!untrack(file)) void ask<Columns>({ type: "chart_file", path: chart.path }).then((got) => { if (got.why) setLost(got.why); else setFile(got); store(); flush(); });
    if (!empty(untrack(s)) && !untrack(now).kinds || kept.of !== asked(untrack(s))) void numbers();
    aside = () => { store(); leave(); };
    return () => {
      aside = () => undefined; asks(false);
      drag?.stop(); trying = null; clearTimeout(tryTimer);
      turn++; clearTimeout(lineTimer); clearTimeout(slowTimer); fit.disconnect();
      for (const end of [...flights.values()]) end();
      window.removeEventListener("keydown", keys, true); document.body.classList.remove("cb-on");
    };
  });

  // ---- The empty screen's places: large, where the chart's own are. The plot and the row above it are group's.
  const areas = createMemo(() => {
    const { w: inner, h, up } = size(), w = inner + 2 * EDGE, yw = Math.min(240, w * 0.2), xh = Math.min(120, h * 0.2), gap = 8, sw = Math.min(190, inner * 0.18), R = 12, right = w - sw - gap, foot = h - xh - gap + up, a = up - 4, b = yw + gap;
    return { w, yw, xh, sw, gap, up, high: foot, d: `M${R} 1H${right - R - 1}a${R} ${R} 0 0 1 ${R} ${R}V${foot - R - 1}a${R} ${R} 0 0 1 -${R} ${R}H${b + R}a${R} ${R} 0 0 1 -${R} -${R}V${a + R}a${R} ${R} 0 0 0 -${R} -${R}H${R}a${R} ${R} 0 0 1 -${R - 1} -${R}V${R + 1}a${R} ${R} 0 0 1 ${R - 1} -${R}z` };
  });
  const box = (q: Place): JSX.CSSProperties => { const a = areas(); return q === "split" ? { right: -EDGE + "px", top: -a.up + "px", width: a.sw + "px", height: a.high + "px" } : q === leftOne() ? { left: -EDGE + "px", top: 0, width: a.yw + "px", height: a.high - a.up + "px" } : q === "x" ? { left: -EDGE + "px", bottom: 0, width: a.w + "px", height: a.xh + "px" } : { left: -EDGE + "px", top: -a.up + "px", width: a.w - a.sw - a.gap + "px", height: a.high + "px" }; };
  const Words = (q: { of: Place }): JSX.Element => <><Show when={words(q.of).no}><FileIcon name="no" /></Show><b>{words(q.of).what}</b><Show when={words(q.of).more}><span>{words(q.of).more}</span></Show></>;
  const Slot = (q: { of: Place; left?: boolean }): JSX.Element => {
    const at = untrack(() => q.of), last = createMemo<string>((was) => s().at[at] ?? was ?? ""), col = createMemo(() => all().find((c) => c.name === last()));
    const grains = createMemo<readonly string[]>(() => (at === "x" ? steps() : at === "split" ? chosen()?.units ?? [] : [])), grain = (): string => (at === "x" ? now().per : chosen()?.by) ?? "", each = at === "x" ? "One point" : "One chart";
    return <span class={["cb-slot", at, { left: q.left }]} style={at === "x" ? { left: spot().x + "px" } : q.left ? { top: spot().y + "px" } : {}}>
      <button type="button" class={["cb-chip", "free", { gone: Boolean(s().at[at]) || bare() || at === "y" && answer().split?.own === true, aim: aimed() === at }]} aria-label={`Choose a column for ${at}`} onClick={() => aim(at)}><b>{at === "y" && !q.left ? "color" : at}</b><span>{TAKES[at]}</span></button>
      <span data-col={last()} class={["cb-chip", "held", { gone: !s().at[at], coming: flying().includes(last()) }]}><FileIcon name={col()?.kind ?? "words"} /><Show when={at === "y" && !q.left}><small>color</small></Show><span>{last()}</span><Show when={at === "y" && !q.left}><small>mean</small></Show>
        <Show when={grains().length > 1}><button type="button" class="cb-per" aria-haspopup="menu" aria-expanded={menu() === at ? "true" : "false"} aria-label={`${each} per ${grain()}`} onClick={() => openMenu(at)}>{grain()}</button></Show>
        <Show when={at === "split"}><side.Bar><Show when={chosen() && !chosen()?.sort.own}><button type="button" class="ch-nav cb-sort" data-tip={chosen()?.sort.says} aria-label={chosen()?.sort.says ?? ""} aria-disabled={chosen()?.sort.can ? "false" : "true"} aria-pressed={chosen()?.sort.on ? "true" : "false"}
          onClick={() => { const sort = chosen()?.sort; if (sort?.can) { commit({ ...untrack(s), sort: sort.on ? "own" : "" }); side.first(); } }}><FileIcon name="sort" /></button></Show></side.Bar></Show>
        <button type="button" class="cb-off" data-tip="Take off" aria-label={`Take ${last()} off ${at}`} onClick={() => takeOff(at)}><FileIcon name="close" /></button></span>
      <Show when={menu() === at}><span class="cb-pop" role="menu" aria-label={`${each} per`}><For each={grains()}>{(one) =>
        <button type="button" role="menuitemradio" aria-checked={one === grain() ? "true" : "false"} onClick={() => { closeMenu(); commit({ ...untrack(s), [at === "x" ? "per" : "by"]: one }); }}
          onKeyDown={(e) => { if (e.key === "ArrowRight" || e.key === "ArrowDown") step(e, ".cb-pop button", 1); else if (e.key === "ArrowLeft" || e.key === "ArrowUp") step(e, ".cb-pop button", -1); }}>{one}</button>}</For></span></Show>
      <Show when={at === wideOne()}><span class={["cb-word", { no: words(at).no, hot: onto() === at }]}><Words of={at} /></span></Show></span>;
  };

  return <div class={["cb", { empty: bare() && !carried(), over: turnedOver(), dragging: Boolean(carried()), back: Boolean(carried()) && !trial() }]} tabindex="-1" role="region" aria-label="Chart Builder" ref={(el) => { root = el; }} onPointerDown={(e) => { if (menu() && e.target instanceof Element && !e.target.closest(".cb-pop, .cb-per")) { setMenu(null); flush(); } }}>
    <aside class="cb-side">
      <p class={["cb-kname", { other: over() !== null && over() !== kind() }]} role="status">{called()}</p>
      <span class="fv-turn cb-kinds" role="group" aria-label="Chart type" onPointerLeave={() => { setOver(null); flush(); }} onFocusOut={() => { setOver(null); flush(); }}><For each={ORDER}>{(k) =>
        <button type="button" class="fv-btn" data-kind={k} aria-pressed={kind() === k ? "true" : "false"} aria-disabled={kinds()?.[k] ? "true" : "false"} aria-label={says(k)} onPointerEnter={() => { setOver(k); flush(); }} onFocus={() => { setOver(k); flush(); }} onClick={() => pickKind(k)}><FileIcon name={k} /></button>}</For></span>
      <label class="cb-find"><FileIcon name="find" /><input type="text" spellcheck="false" autocomplete="off" aria-label="Find a column" placeholder={file() ? `Find in ${all().filter((c) => c.of !== "all").length.toLocaleString("en")} columns` : ""} value={sought()} onInput={(e) => { setSought(e.currentTarget.value); flush(); }} onKeyDown={findKey} /></label>
      <div class="cb-list" role="group" aria-label="Columns" style={{ "--cols": String(all().length || 6) }}><For each={hits().slice(0, ROWS)} keyed={(h) => h.c.name}>{(h) => {
        const c = untrack(() => h().c), at = createMemo(() => held(look(), c.name));
        return <button type="button" class={["cb-col", { used: Boolean(at()), on: carried()?.name === c.name, kept: sift.on(c.name), cant: cant(c) }]} data-col={c.name} tabindex={tab() === c.name ? 0 : -1} aria-label={`${c.name}, ${at() ? `on ${at()}` : inside(c)}`} onFocus={() => { setRow(c.name); flush(); }} onKeyDown={(e) => rowKey(e, c)}
          onClick={(e) => { const q = e.target instanceof Element ? e.target.closest<HTMLElement>("kbd")?.dataset.place : undefined, to = q === "filter" ? q : PLACES.find((x) => x === q); if (to && to !== "filter" && at() === to) takeOff(to); else place(c, to); }}>
          <FileIcon name={c.kind} /><span><For each={[...c.name]}>{(letter, i) => <Show when={h().on.has(i())} fallback={letter}><b>{letter}</b></Show>}</For></span><em>{at() ? (at() === "group" || at() === "split" ? at() : turnedOver() && at() === "y" ? "color" : `${at()} axis`) : inside(c)}</em>
          <i class="cb-keys" aria-hidden="true"><For each={PLACES.filter((q) => !c.no[q])}>{(q) => <kbd data-place={q} class={{ at: at() === q }}>{q}</kbd>}</For><Show when={c.different && !c.of}><kbd data-place="filter"><FileIcon name="funnel" /></kbd></Show></i></button>;
      }}</For>
        <Show when={file() && hits().length === 0}><p class="cb-none">{(file()?.long ?? 0) > all().filter((c) => c.of === "one").length ? `Not in the list, which has the ${all().filter((c) => c.of === "one").length.toLocaleString("en")} with the most readings` : "No column has that in its name"}</p></Show>
        <Show when={hits().length > ROWS}><p class="cb-none">{(hits().length - ROWS).toLocaleString("en")} more, type to find them</p></Show></div>
      <sift.Side />
    </aside>
    <section class="ch" aria-label="Chart">
      <div class="ch-top"><div><h2 aria-live="polite"><Say text={title()} /></h2><p><Say text={about()} /></p></div>
        <span class={["cb-wait", { on: slow() }]} role="status" aria-label={slow() ? "Counting" : ""} />
        <button type="button" class="fv-btn cb-undo" data-tip="Undo (Ctrl+Z)" aria-label="Undo" aria-disabled={past().length ? "false" : "true"} onClick={undo}><FileIcon name="undo" /></button>
        <FitSwitch always its={answer()} set={(fit) => commit({ ...s(), fit })} />
        <button type="button" class="fv-btn ch-dots" data-tip={dots() ? "Single readings" : "Single readings: needs a trend"} aria-label="Single readings" aria-disabled={dots() ? "false" : "true"} aria-pressed={dots() && s().dots ? "true" : "false"} onClick={() => { if (dots()) commit({ ...s(), dots: !s().dots }); }}><FileIcon name="dots" /></button>
        <button type="button" class="fv-btn ch-pen" data-tip="Back to the chat (Esc)" aria-label="Back to the chat" aria-pressed="true" onClick={back}><FileIcon name="pen" /></button></div>
      <div class="ch-legend"><div class="cb-lead"><For each={key().names}>{([n, tone]) => <span><i class={tone} />{n}</span>}</For><Show when={turnedOver()} fallback={<Slot of="group" />}><Slot of="y" /><Ramp of={key().key} /></Show></div><Slot of="split" /><em>{key().more.join(", ")}</em><sift.Chips /></div>
      <div class="cb-stage" ref={(el) => { stage = el; }}>
        <Plot its={side.its()} label={chart.head} pick={side.pick} drawn={(q) => { side.drawn(q); const mid = q.mid ?? q.rects.plot.x + q.rects.plot.w / 2, y = q.rects.plot.y + q.rects.plot.h / 2, old = untrack(spot); if (mid !== old.x || y !== old.y) { setSpot({ x: mid, y }); flush(); } slide(true); }} />
        <div class="cb-zones"><For each={["group", "split", "y", "x"] as const}>{(q) => <button type="button" class={["cb-zone", q, { wide: q === wideOne(), aim: aimed() === q, hot: onto() === q, no: words(q).no }]} style={box(q)} aria-label={`Choose a column for ${q}`} onClick={() => aim(q)}>
          <Show when={q === wideOne()} fallback={<span class="cb-say"><Words of={q} /></span>}><svg aria-hidden="true"><path d={areas().d} /></svg></Show></button>}</For>
          <div class="cb-start" style={{ left: areas().yw + areas().gap - EDGE + "px", right: areas().sw + areas().gap - EDGE + "px", height: areas().high - areas().up + "px" }}><p>Click a column, or drag it onto a place</p><div><For each={ideas(all())}>{(one) =>
            <button type="button" class="cb-idea" onClick={() => { commit({ ...s(), at: one.at, kind: one.kind, per: "", course: false }); root?.focus(); }}><FileIcon name={one.kind} /><span>{one.says}</span></button>}</For></div></div></div>
        <Show when={turnedOver()} fallback={<Slot of="y" left />}><Slot of="group" left /></Show><Slot of="x" />
      </div>
      <p class="cb-line" role="status">{line()}</p>
    </section>
  </div>;
}
