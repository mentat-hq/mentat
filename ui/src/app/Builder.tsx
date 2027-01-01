// The Chart Builder: the file's columns on the left, and y, x and group as places on the chart itself. It lies over the chat and never moves it.
// Every change is one commit() of one state (building.ts). The old picture stays until mentat's numbers for the new one are here, then it glides.
import { createEffect, createMemo, createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import { calm } from "../chart/glide";
import { legend } from "../chart/view";
import type { Its } from "../chart/view";
import type { Chart } from "../shared/charts";
import { empty, first, found, held, ideas, inside, KINDS, off, ORDER, PLACES, put, same, stateOf, TAKES } from "./building";
import type { Built, Column, Columns, Kind, Place, State } from "./building";
import { FileIcon } from "./fileicons";
import { ask, hear } from "./host";
import { Plot } from "./Plot";
import { inTerminal } from "./Terminal";

/** of: the state that `now` answers. */
interface Draft { s: State; past: readonly State[]; start: State; now: Built; of: string; file?: Columns; seen: Map<string, Built> }
let drafts = new Map<string, Draft>();  // of the open tabs, so that a look at another one loses nothing
export const forgetDrafts = (): void => { drafts = new Map(); };
/** With its tab only one in which nothing was changed goes, unless it is for good. */
export const forgetDraft = (key: string, good: boolean): void => { const d = drafts.get(key); if (d && (good || same(d.s, d.start))) drafts.delete(key); };
export const hasDraft = (key: string): boolean => drafts.has(key);

let aside = (): void => undefined;  // the chat is another one now: what is open lets it be seen
for (const type of ["restored", "cleared"]) hear(type, () => aside());

const ROWS = 200, SLOW = 300, FLY = 220, EASE = "cubic-bezier(.2,.7,.2,1)";
const middle = (r: DOMRect): [number, number] => [r.left + r.width / 2, r.top + r.height / 2];
/** What its numbers depend on. Single readings come with them. */
const asked = (s: State): string => JSON.stringify([s.at, s.kind, s.per, s.where, s.course]);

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
  const [aimed, setAimed] = createSignal<Place | null>(null), [sought, setSought] = createSignal(""), [line, setLine] = createSignal(""), [slow, setSlow] = createSignal(false), [menu, setMenu] = createSignal(false);
  const [over, setOver] = createSignal<Kind | null>(null), [row, setRow] = createSignal(""), [flying, setFlying] = createSignal<readonly string[]>([]), [spot, setSpot] = createSignal({ x: 0, y: 0 }), [size, setSize] = createSignal({ w: 0, h: 0, up: 0 });
  let root: HTMLDivElement | undefined, stage: HTMLDivElement | undefined, turn = 0, lineTimer = 0, slowTimer = 0, leaving = false;
  const flights = new Map<string, () => void>();

  const all = createMemo(() => file()?.columns ?? []), bare = createMemo(() => empty(s()));
  const kinds = createMemo(() => (bare() ? file()?.kinds : now().kinds)), kind = createMemo(() => (bare() ? null : now().kind ?? (now().kinds ? null : s().kind)));
  const nameOf = (k: Kind): string => (k === "trend" && all().find((c) => c.name === s().at.x)?.kind !== "time" ? "Boxes" : KINDS[k]);
  const says = (k: Kind): string => { const no = kinds()?.[k]; return no ? `${k === "trend" ? "Trend" : KINDS[k]}: ${no}` : nameOf(k); };
  const called = createMemo(() => { const o = over(), k = kind(); const mine = ORDER.find((one) => one === k); return o ? says(o) : mine ? nameOf(mine) : "Chart type"; });
  const shown = createMemo<Its>(() => (bare() || now().why ? {} : { ...now(), dots: s().dots }));
  const key = createMemo(() => legend(shown()));
  const steps = createMemo(() => now().steps ?? []);
  const hits = createMemo(() => all().flatMap((c) => { const on = found(c.name, sought()); return on ? [{ c, on }] : []; }));
  const tab = createMemo(() => { const some = hits().slice(0, ROWS); return (some.find((h) => h.c.name === row()) ?? some[0])?.c.name; });  // the one row that Tab stops at
  const dots = createMemo(() => now().kind === "trend" && Boolean(now().line?.dots));
  const title = createMemo(() => (bare() ? "New chart" : now().why ?? now().title ?? (now().kind === null ? "No chart fits these columns" : `Reading ${name}`)));
  const about = createMemo(() => (bare() || now().why || !now().title ? (file() ? `${name}, ${(file()?.rows ?? 0).toLocaleString("en")} rows and ${all().length.toLocaleString("en")} columns` : "") : now().about ?? ""));

  /** A short word on what was refused, or what comes next. Its room is always there. */
  const tell = (text: string): void => { clearTimeout(lineTimer); setLine(text); if (text) lineTimer = window.setTimeout(() => { setLine(""); flush(); }, 5000); };
  const store = (): void => { Object.assign(kept, { s: untrack(s), past: untrack(past), now: untrack(now), file: untrack(file) }); };

  // ---- Its numbers
  const wait = (on: boolean): void => { clearTimeout(slowTimer); if (on) slowTimer = window.setTimeout(() => { setSlow(true); flush(); }, SLOW); else setSlow(false); };
  async function numbers(begin = false): Promise<void> {
    const mine = ++turn, want = untrack(s), had = kept.seen.get(asked(want));
    if (empty(want) || had) { wait(false); if (had) { setNow(had); kept.of = asked(want); } store(); flush(); return; }
    wait(true);
    const got = await ask<Built>({ type: "chart_build", path: chart.path, at: want.at, ...(want.kind && { kind: want.kind }), ...(want.per && { per: want.per }), where: want.where, course: want.course });
    if (mine !== turn || got.dropped) return;
    wait(false);
    // At first the chart that is on the screen stays as it is: only what else would fit is new.
    const next: Built = begin && same(want, start) && !got.why && untrack(now).title ? { ...got, ...untrack(now) } : got;
    if (!next.why) { kept.seen.set(asked(want), next); for (const old of [...kept.seen.keys()].slice(0, -20)) kept.seen.delete(old); }
    setNow(next.why ? { ...next, kinds: next.kinds ?? untrack(now).kinds } : next);
    kept.of = asked(want); store(); flush();
    if (leaving) back();
  }

  // ---- One step, and a chip that is seen on its way
  function fly(c: string, from: [number, number], to: [number, number], turnFrom: number, turnTo: number, fade = false): void {
    flights.get(c)?.();
    const e = document.createElement("div"), at = ([x, y]: [number, number], deg: number): string => `translate(${x}px, ${y}px) translate(-50%, -50%) rotate(${deg}deg)`;
    e.className = "cb-ghost"; e.textContent = c; document.body.append(e);
    const a = e.animate([{ transform: at(from, turnFrom), opacity: 1 }, { transform: at(to, turnTo), opacity: fade ? 0 : 1 }], { duration: FLY, easing: EASE, fill: "both" });
    const end = (): void => { if (flights.get(c) !== end) return; flights.delete(c); a.cancel(); e.remove(); setFlying((x) => x.filter((n) => n !== c)); flush(); };
    flights.set(c, end); a.onfinish = end;
    if (!fade) setFlying((x) => [...x, c]);
  }
  /** Chips whose place has moved, such as x under a chart without boxes, glide there as the marks do. */
  const rest = new Map<Place, [number, number]>();
  function slide(smooth: boolean): void {
    for (const q of PLACES) {
      const e = root?.querySelector<HTMLElement>(`.cb-slot.${q}`);
      if (!e) continue;
      const old = rest.get(q), from = middle(e.getBoundingClientRect());
      for (const a of e.getAnimations()) a.cancel();
      const to = middle(e.getBoundingClientRect()), edge = q === "group" ? e.offsetWidth / 2 : 0;  // that one begins at its left end
      rest.set(q, [to[0] - edge, to[1]]);
      const x = (e.dataset.runs ? from[0] - edge : old?.[0] ?? to[0]) - to[0] + edge, y = (old?.[1] ?? to[1]) - to[1];
      if (!smooth || !old || calm() || Math.abs(x) + Math.abs(y) < 1) continue;
      e.dataset.runs = "1";
      e.animate([{ translate: `${x}px ${y}px` }, { translate: "0 0" }], { duration: FLY, easing: EASE }).onfinish = () => { delete e.dataset.runs; };
    }
  }
  const chip = (q: Place): HTMLElement | null => root?.querySelector<HTMLElement>(`.cb-slot.${q} .held`) ?? null;
  const rowOf = (c: string): HTMLElement | null => [...root?.querySelectorAll<HTMLElement>(".cb-col") ?? []].find((e) => e.dataset.col === c)?.querySelector("span") ?? null;
  /** From what stands there to `next`. Undo is the same step without being one. */
  function commit(next: State, back = false): void {
    const was = untrack(s);
    if (same(next, was)) return;
    for (const end of [...flights.values()]) end();
    const spots = new Map(PLACES.flatMap((q) => { const c = was.at[q], e = chip(q); return c && e ? [[c, { q, r: e.getBoundingClientRect() }] as const] : []; }));
    if (!back) setPast((x) => [...x, was]);
    setS(next); setAimed(null); setMenu(false); tell(""); flush();
    if (!calm()) {
      const turned = (q?: Place): number => (q === "y" ? -90 : 0);
      for (const q of PLACES) {
        const c = next.at[q], old = c === undefined ? undefined : spots.get(c), to = chip(q)?.getBoundingClientRect(), from = old?.r ?? (c === undefined ? undefined : rowOf(c)?.getBoundingClientRect());
        if (c !== undefined && old?.q !== q && to && from) fly(c, middle(from), middle(to), turned(old?.q), turned(q));
      }
      for (const [c, { q, r }] of spots) { const to = held(next, c) ? undefined : rowOf(c)?.getBoundingClientRect(); if (to) fly(c, middle(r), middle(to), turned(q), 0, true); }
      flush();
    }
    store();
    if (asked(next) !== asked(was)) void numbers();
  }
  const undo = (): void => { const last = untrack(past).at(-1); if (!last) return; setPast((x) => x.slice(0, -1)); commit(last, true); };
  const takeOff = (q: Place): void => { const c = untrack(s).at[q]; commit(off(untrack(s), q)); setRow(c ?? ""); flush(); (rowOf(c ?? "")?.closest("button") ?? root)?.focus(); };
  function place(c: Column, to?: Place): void {
    const st = untrack(s), at = held(st, c.name), q = to ?? untrack(aimed) ?? (at ? undefined : first(st, c));
    if (!q && at) { if (!calm()) chip(at)?.animate([{ scale: 1 }, { scale: 1.07 }, { scale: 1 }], { duration: 240 }); return; }  // only points at it
    const no = q ? c.no[q] : c.no.x ?? c.no.group ?? c.no.y ?? "fits no place";
    if (!q || no) tell(`${c.name}: ${no}`); else if (at === q) { setAimed(null); tell(""); } else commit(put(st, untrack(all), c.name, q));
    flush();
  }
  const aim = (q: Place): void => { const on = untrack(aimed) !== q; setAimed(on ? q : null); tell(on ? `Now choose a column for ${q}` : ""); flush(); if (on) root?.querySelector("input")?.focus(); };
  function pickKind(k: Kind): void {
    const no = untrack(kinds)?.[k];
    if (no) tell(says(k)); else if (k !== untrack(kind) && !untrack(bare)) commit({ ...untrack(s), kind: k });
    flush();
  }
  const closeMenu = (): void => { setMenu(false); flush(); root?.querySelector<HTMLElement>(".cb-per")?.focus(); };
  function openMenu(): void { setMenu(!untrack(menu)); flush(); root?.querySelector<HTMLElement>('.cb-pop [aria-checked="true"]')?.focus(); }

  /** Back to the chat. What was changed stays as a chart of its own beside the first one. */
  function back(): void {
    const made = untrack(now), st = untrack(s);
    if (!leaving && !same(st, kept.start) && !empty(st) && kept.of !== asked(st)) { leaving = true; return; }  // its numbers are on their way; asked twice it goes without them
    drafts.delete(id);
    if (same(st, kept.start) || empty(st) || kept.of !== asked(st) || !made.what || !made.title) { leave(); return; }
    leave({ chart: { path: chart.path, what: made.what, head: made.title, ...(made.what.chart === "compare" ? { step: made.per ?? "" } : {}) }, its: { ...made, dots: st.dots } });
  }

  // ---- Keys
  function keys(e: KeyboardEvent): void {
    const at = e.target instanceof HTMLElement ? e.target : document.body, mine = root?.contains(at) ?? false;
    if (!root || e.isComposing || inTerminal() || document.body.classList.contains("set-open") || !(mine || at === document.body || at.closest("#fileView") && e.key === "Escape")) return;
    const typed = at instanceof HTMLInputElement ? at.value : "";
    if (e.key === "Escape") { if (untrack(menu)) closeMenu(); else if (untrack(aimed)) { setAimed(null); tell(""); } else if (typed) setSought(""); else back(); }
    else if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "z" && !typed) undo();
    else return;
    flush(); e.preventDefault(); e.stopImmediatePropagation();
  }
  /** Along the rows of `of`, from the one that has the keyboard. */
  const step = (e: KeyboardEvent, of: string, by: number): void => { const rows = [...root?.querySelectorAll<HTMLElement>(of) ?? []]; e.preventDefault(); rows[rows.findIndex((x) => x === document.activeElement) + by]?.focus(); };
  function rowKey(e: KeyboardEvent, c: Column): void {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const to = ({ y: "y", x: "x", g: "group" } as const)[e.key.toLowerCase()], at = held(untrack(s), c.name);
    if (e.key === "ArrowDown" || e.key === "ArrowUp") step(e, ".cb-col", e.key === "ArrowDown" ? 1 : -1);
    else if (to) { e.preventDefault(); place(c, to); }
    else if ((e.key === "Delete" || e.key === "Backspace") && at) { e.preventDefault(); takeOff(at); }
  }
  function findKey(e: KeyboardEvent): void {
    const only = untrack(hits);
    if (e.key === "ArrowDown") step(e, ".cb-col", 1); else if (e.key === "Enter" && only.length === 1 && only[0]) place(only[0].c);
  }

  onSettled(() => {
    document.body.classList.add("cb-on");
    window.addEventListener("keydown", keys, true);
    const fit = new ResizeObserver(() => { if (stage) { setSize({ w: stage.clientWidth, h: stage.clientHeight, up: stage.offsetTop - (root?.querySelector<HTMLElement>(".ch-legend")?.offsetTop ?? 0) }); flush(); slide(false); } });
    if (stage) fit.observe(stage);
    root?.focus({ preventScroll: true });
    if (!untrack(file)) void ask<Columns>({ type: "chart_file", path: chart.path }).then((got) => { if (got.why) tell(got.why); else setFile(got); store(); flush(); });
    if (!untrack(now).kinds || kept.of !== asked(untrack(s))) void numbers(true);
    aside = () => { store(); leave(); };
    return () => {
      aside = () => undefined;
      turn++; clearTimeout(lineTimer); clearTimeout(slowTimer); fit.disconnect();
      for (const end of [...flights.values()]) end();
      window.removeEventListener("keydown", keys, true); document.body.classList.remove("cb-on");
    };
  });

  // ---- The empty screen's places: large, where the chart's own are. The plot and the row above it are group's.
  const areas = createMemo(() => {
    const { w, h, up } = size(), yw = Math.min(240, w * 0.2), xh = Math.min(120, h * 0.2), gap = 8, R = 12, right = w, foot = h - xh - gap + up, a = up - 4, b = yw + gap;
    return { yw, xh, gap, up, high: foot, d: `M${R} 1H${right - R - 1}a${R} ${R} 0 0 1 ${R} ${R}V${foot - R - 1}a${R} ${R} 0 0 1 -${R} ${R}H${b + R}a${R} ${R} 0 0 1 -${R} -${R}V${a + R}a${R} ${R} 0 0 0 -${R} -${R}H${R}a${R} ${R} 0 0 1 -${R - 1} -${R}V${R + 1}a${R} ${R} 0 0 1 ${R - 1} -${R}z` };
  });
  const box = (q: Place): JSX.CSSProperties => { const a = areas(); return q === "y" ? { left: 0, top: 0, width: a.yw + "px", height: a.high - a.up + "px" } : q === "x" ? { left: 0, bottom: 0, width: "100%", height: a.xh + "px" } : { left: 0, top: -a.up + "px", width: "100%", height: a.high + "px" }; };
  const Slot = (q: { of: Place }): JSX.Element => {
    const at = untrack(() => q.of), last = createMemo<string>((was) => s().at[at] ?? was ?? ""), col = createMemo(() => all().find((c) => c.name === last()));
    return <span class={["cb-slot", at]} style={at === "x" ? { left: spot().x + "px" } : at === "y" ? { top: spot().y + "px" } : {}}>
      <button type="button" class={["cb-chip", "free", { gone: Boolean(s().at[at]) || bare(), aim: aimed() === at }]} aria-label={`Choose a column for ${at}`} onClick={() => aim(at)}><b>{at}</b><span>{TAKES[at]}</span></button>
      <span class={["cb-chip", "held", { gone: !s().at[at], coming: flying().includes(last()) }]}><FileIcon name={col()?.kind ?? "words"} /><span>{last()}</span>
        <Show when={at === "x" && steps().length > 1}><button type="button" class="cb-per" aria-haspopup="menu" aria-expanded={menu() ? "true" : "false"} aria-label={`One point per ${now().per ?? ""}`} onClick={openMenu}>{now().per}</button></Show>
        <button type="button" class="cb-off" data-tip="Take off" aria-label={`Take ${last()} off ${at}`} onClick={() => takeOff(at)}><FileIcon name="close" /></button></span>
      <Show when={at === "x" && menu()}><span class="cb-pop" role="menu" aria-label="One point per"><For each={steps()}>{(one) =>
        <button type="button" role="menuitemradio" aria-checked={one === now().per ? "true" : "false"} onClick={() => { closeMenu(); commit({ ...untrack(s), per: one }); }}
          onKeyDown={(e) => { if (e.key === "ArrowRight" || e.key === "ArrowDown") step(e, ".cb-pop button", 1); else if (e.key === "ArrowLeft" || e.key === "ArrowUp") step(e, ".cb-pop button", -1); }}>{one}</button>}</For></span></Show></span>;
  };

  return <div class={["cb", { empty: bare() }]} tabindex="-1" role="region" aria-label="Chart Builder" ref={(el) => { root = el; }} onPointerDown={(e) => { if (menu() && e.target instanceof Element && !e.target.closest(".cb-pop, .cb-per")) { setMenu(false); flush(); } }}>
    <aside class="cb-side">
      <p class={["cb-kname", { other: over() !== null && over() !== kind() }]} role="status">{called()}</p>
      <span class="fv-turn cb-kinds" role="group" aria-label="Chart type" onPointerLeave={() => { setOver(null); flush(); }} onFocusOut={() => { setOver(null); flush(); }}><For each={ORDER}>{(k) =>
        <button type="button" class="fv-btn" data-kind={k} aria-pressed={kind() === k ? "true" : "false"} aria-disabled={kinds()?.[k] ? "true" : "false"} aria-label={says(k)} onPointerEnter={() => { setOver(k); flush(); }} onFocus={() => { setOver(k); flush(); }} onClick={() => pickKind(k)}><FileIcon name={k} /></button>}</For></span>
      <label class="cb-find"><FileIcon name="find" /><input type="text" spellcheck="false" autocomplete="off" aria-label="Find a column" placeholder={file() ? `Find in ${all().length.toLocaleString("en")} columns` : ""} value={sought()} onInput={(e) => { setSought(e.currentTarget.value); flush(); }} onKeyDown={findKey} /></label>
      <div class="cb-list" role="group" aria-label="Columns"><For each={hits().slice(0, ROWS)} keyed={(h) => h.c.name}>{(h) => {
        const c = untrack(() => h().c), at = createMemo(() => held(s(), c.name));
        return <button type="button" class={["cb-col", { used: Boolean(at()), cant: Boolean(aimed() && c.no[aimed()!]) }]} data-col={c.name} tabindex={tab() === c.name ? 0 : -1} aria-label={`${c.name}, ${at() ? `on ${at()}` : inside(c)}`} onFocus={() => { setRow(c.name); flush(); }} onKeyDown={(e) => rowKey(e, c)}
          onClick={(e) => { const q = e.target instanceof Element ? e.target.closest<HTMLElement>("kbd")?.dataset.place : undefined, to = PLACES.find((x) => x === q); if (to && at() === to) takeOff(to); else place(c, to); }}>
          <FileIcon name={c.kind} /><span><For each={[...c.name]}>{(letter, i) => <Show when={h().on.has(i())} fallback={letter}><b>{letter}</b></Show>}</For></span><em>{at() ? (at() === "group" ? "group" : `${at()} axis`) : inside(c)}</em>
          <i class="cb-keys" aria-hidden="true"><For each={PLACES.filter((q) => !c.no[q])}>{(q) => <kbd data-place={q} class={{ at: at() === q }}>{q}</kbd>}</For></i></button>;
      }}</For>
        <Show when={file() && hits().length === 0}><p class="cb-none">No column has that in its name</p></Show>
        <Show when={hits().length > ROWS}><p class="cb-none">{(hits().length - ROWS).toLocaleString("en")} more, type to find them</p></Show></div>
    </aside>
    <section class="ch" aria-label="Chart">
      <div class="ch-top"><div><h2 aria-live="polite"><Say text={title()} /></h2><p><Say text={about()} /></p></div>
        <span class={["cb-wait", { on: slow() }]} role="status" aria-label={slow() ? "Counting" : ""} />
        <button type="button" class="fv-btn cb-undo" data-tip="Undo (Ctrl+Z)" aria-label="Undo" aria-disabled={past().length ? "false" : "true"} onClick={undo}><FileIcon name="undo" /></button>
        <button type="button" class="fv-btn ch-dots" data-tip={dots() ? "Single readings" : "Single readings: needs a trend"} aria-label="Single readings" aria-disabled={dots() ? "false" : "true"} aria-pressed={dots() && s().dots ? "true" : "false"} onClick={() => { if (dots()) commit({ ...s(), dots: !s().dots }); }}><FileIcon name="dots" /></button>
        <button type="button" class="fv-btn ch-pen" data-tip="Back to the chat (Esc)" aria-label="Back to the chat" aria-pressed="true" onClick={back}><FileIcon name="pen" /></button></div>
      <div class="ch-legend"><For each={key().names}>{([n, tone]) => <span><i class={tone} />{n}</span>}</For><Slot of="group" /><em>{key().more.join(", ")}</em></div>
      <div class="cb-stage" ref={(el) => { stage = el; }}>
        <Plot its={shown()} label={chart.head} drawn={(q) => { const mid = q.mid ?? q.rects.plot.x + q.rects.plot.w / 2, y = q.rects.plot.y + q.rects.plot.h / 2, old = untrack(spot); if (mid !== old.x || y !== old.y) { setSpot({ x: mid, y }); flush(); } slide(true); }} />
        <div class="cb-zones"><For each={["group", "y", "x"] as const}>{(q) => <button type="button" class={["cb-zone", q, { aim: aimed() === q }]} style={box(q)} aria-label={`Choose a column for ${q}`} onClick={() => aim(q)}>
          <Show when={q === "group"}><svg aria-hidden="true"><path d={areas().d} /></svg></Show><span><b>{q}</b> {TAKES[q]}</span></button>}</For>
          <div class="cb-start" style={{ left: areas().yw + areas().gap + "px", height: areas().high - areas().up + "px" }}><p>Click a column, or start with one of these</p><div><For each={ideas(all())}>{(one) =>
            <button type="button" class="cb-idea" onClick={() => { commit({ ...s(), at: one.at, kind: one.kind, per: "", course: false }); root?.focus(); }}><FileIcon name={one.kind} /><span>{one.says}</span></button>}</For></div></div></div>
        <Slot of="y" /><Slot of="x" />
      </div>
      <p class="cb-line" role="status">{line()}</p>
    </section>
  </div>;
}
