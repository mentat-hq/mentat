// One chart for each value of a column: which page of them is on the screen, and which one is large. Looking around changes no chart and is no step for undo.
import { createMemo, createSignal, flush, Show } from "solid-js";
import type { JSX } from "@solidjs/web";
import type { Page, Painted } from "../chart/paint";
import { large } from "../chart/view";
import type { Its } from "../chart/view";
import { FileIcon } from "./fileicons";

export interface Many { its: () => Its; drawn(p: Painted): void; pick(name: string): void; go(by: number): boolean; all(): boolean; first(): void; Bar: (p: { children?: JSX.Element }) => JSX.Element }
/** `of`: the numbers of all of them. */
export function many(of: () => Its): Many {
  const [look, setLook] = createSignal<{ of: string; page: number; big: string | null }>({ of: "", page: 0, big: null }), [page, setPage] = createSignal<Page | null>(null);
  const split = createMemo(() => of().split), key = (): string => JSON.stringify([split()?.of, split()?.by]), at = createMemo(() => (look().of === key() ? look() : { page: 0, big: null }));
  const its = createMemo<Its>(() => (split() ? { ...of(), at: at() } : of())), big = createMemo(() => large(its())), tiles = createMemo(() => split()?.tiles ?? []), place = createMemo(() => tiles().findIndex((t) => t === big()));
  const show = (to: { page?: number; big?: string | null }): void => { setLook({ ...at(), ...to, of: key() }); flush(); };
  const now = (): number => Math.min(at().page, Math.max(0, (page()?.of ?? 1) - 1));
  const can = (by: number): boolean => (big() ? Boolean(tiles()[place() + by]) : now() + by >= 0 && now() + by < (page()?.of ?? 1));
  const go = (by: number): boolean => { if (!split()) return false; if (can(by)) show(big() ? { big: tiles()[place() + by]?.name ?? null } : { page: now() + by }); return true; };
  const all = (): boolean => { if (!big()) return false; show({ big: null, page: Math.floor(place() / Math.max(1, page()?.room ?? 1)) }); return true; };
  const says = (): string => { const n = tiles().length, room = page()?.room ?? n, from = now() * room; return big()?.name ?? (n > room ? `${from + 1} to ${Math.min(n, from + room)} of ${n}` : `${n} ${n === 1 ? "chart" : "charts"}`); };
  const Turn = (p: { by: number; name: string; icon: "prev" | "next" }): JSX.Element => <button type="button" class="ch-nav" aria-label={`${p.name} ${big() ? "chart" : "page"}`} aria-disabled={can(p.by) ? "false" : "true"} onClick={() => go(p.by)}><FileIcon name={p.icon} /></button>;
  return { its, go, all, first: () => show({ page: 0 }),
    drawn: (p) => { const q = p.page, old = page(); if (q && (q.room !== old?.room || q.of !== old.of)) { setPage(q); flush(); } },
    pick: (name) => show({ big: name }),
    Bar: (p) => <Show when={split()}><Turn by={-1} name="Previous" icon="prev" /><output>{says()}</output><Turn by={1} name="Next" icon="next" />{p.children}
      <button type="button" class="ch-nav ch-big" data-tip={big() ? "All charts" : "Make one large"} aria-label={big() ? "All charts" : "Make one large"} onClick={() => { if (!all()) show({ big: tiles()[now() * (page()?.room ?? 0)]?.name ?? null }); }}><FileIcon name={big() ? "grid" : "grow"} /></button></Show> };
}
