// All versions, in What's new (News.tsx): every release with what it brought, and a search in all of their words. Those from
// before the notes have their day and number only. The words come with mentat, so nothing that you type is sent anywhere.
import type { JSX } from "@solidjs/web";
import { createSignal, flush, For, Show } from "solid-js";
import { Filter, type Rows, useRows } from "./dialogList";

export interface Note { topic: string; kind: string; top: boolean; title: string; text: string; points: string[]; where: string; spot?: string; film?: number }  // spot: of SPOTS (places.ts). film: its seconds
export interface Release { version: string; date: string; security: boolean; notes: Note[]; about?: string; later?: boolean }  // about: all of it in one line. later: not installed yet

const CODE = /(?<![^\s(])`([^`]+)`/;  // not the key in Ctrl+`
/** Every second part is code. */
export const split = (text: string): string[] => text.split(CODE);
export const plain = (text: string): string => split(text).join("");
/** With its year where the day alone could mean another one. */
export const day = (date: string, month: "long" | "short"): string => {
  const at = new Date(date + "T12:00");
  return at.toLocaleDateString("en-US", { month, day: "numeric", ...(Date.now() - at.getTime() > 300 * 864e5 ? { year: "numeric" } : {}) });
};

const ROW = 30;  // --m-row
const wordsOf = (find: string): string[] => find.toLowerCase().split(/\s+/).filter(Boolean);
const told = (r: Release): boolean => r.notes.length > 0 || r.security;

export type Past = ReturnType<typeof useVersions>;
export function useVersions(all: Release[]) {
  // Titles go before the rest: the first line that fits is the one that shows
  const said = new Map(all.map((r) => [r.version, [...r.notes.map((n) => n.title), ...r.notes.flatMap((n) => [n.text, ...n.points]).filter(Boolean)].map(plain)]));
  const [high, setHigh] = createSignal(ROW);
  let own: Rows | undefined;  // useRows asks for `slots` before it returns
  /** Whole rows, and a line that leads to the others where they don't all fit. */
  const slots = (): number => Math.max(1, Math.floor(high() / ROW) - ((own?.found().length ?? 0) * ROW > high() ? 1 : 0));
  const rows = own = useRows(() => all.map((r) => ({ value: r.version, label: [day(r.date, "long"), day(r.date, "short"), ...said.get(r.version) ?? []].join("\n") })), slots);
  const of = (version: string): Release | undefined => all.find((r) => r.version === version);
  /** What a version's row says: its highlights, or the line that has what was typed. exact: only a line of a note. */
  const line = (r: Release, exact = false): string => {
    const words = wordsOf(rows.find()), lines = [exact && words.length ? "" : r.about ?? "", ...said.get(r.version) ?? []].map((text) => ({ text, has: words.filter((w) => text.toLowerCase().includes(w)).length }));
    return lines.reduce((best, l) => (l.has > best.has ? l : best)).text;
  };
  return {
    rows, of, line,
    /** The list gets the height that `main` has below the search. */
    fit: (main: HTMLElement): void => {
      const list = main.querySelector<HTMLElement>(".nw-vers");
      if (!list) return;
      setHigh(main.getBoundingClientRect().bottom - parseFloat(getComputedStyle(main).paddingBottom) - list.getBoundingClientRect().top);
      flush();
      rows.go(rows.at());
    },
    take: (open: (r: Release, line: string) => void): void => { const r = of(rows.now()?.value ?? ""); if (r && told(r)) open(r, line(r, true)); },
  };
}

const Marked = (p: { text: string; find: string }): JSX.Element => {
  const parts = (): string[] => {
    const words = wordsOf(p.find).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    if (!words.length) return [p.text];
    const any = new RegExp(`(${words.join("|")})`, "i"), at = p.text.search(any);
    // A row is one line: what was found far to the right would be cut off
    const start = at > (innerWidth > 700 ? 60 : 16) ? p.text.lastIndexOf(" ", at - 12) + 1 : 0;
    return ((start ? "… " : "") + p.text.slice(start)).split(any);
  };
  return <For each={parts()} keyed={false}>{(part, i) => <>{i % 2 ? <mark>{part()}</mark> : part()}</>}</For>;
};
export const Versions = (p: { its: Past; take: (r: Release, line: string) => void; more: (p: { from: number; to: number; of: number; go: (next: number) => void }) => JSX.Element }): JSX.Element => {
  const rows = p.its.rows, to = (): number => rows.first() + rows.shown().length;
  return <><Filter rows={rows} hint="Search" name="Search all versions" />
    <div class="nw-vers" id="dlRows" role="listbox" aria-label="All versions">
      <For each={rows.shown()} keyed={(i) => i.value} fallback={<div class="dl-none">Nothing found</div>}>{(i, n) => {
        const at = (): number => rows.first() + n(), on = (): boolean => at() === rows.at(), r = (): Release => p.its.of(i().value)!;
        return <div class={["nw-ver", { on: on() }]} id={"dl" + at()} role="option" aria-selected={on() ? "true" : "false"} aria-disabled={told(r()) ? undefined : "true"}
          onPointerMove={() => { if (!on()) rows.go(at()); }} onClick={() => { rows.go(at()); p.its.take(p.take); }}>
          <em>{day(r().date, "short")}</em><em>{r().version}</em><span><Marked text={p.its.line(r())} find={rows.find()} /></span></div>;
      }}</For>
    </div>
    <Show when={rows.more()}><p.more from={rows.first()} to={to()} of={rows.found().length} go={(next) => rows.go(next ? Math.min(next + rows.shown().length, rows.found().length) - 1 : 0)} /></Show></>;
};
