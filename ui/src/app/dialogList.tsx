// The filter line and the rows below it, for every list and for the folder browser. The rows keep their height while the
// person types, and nothing scrolls: only whole rows show, the arrow keys move past the last one and typing finds the rest.
import { createMemo, createSignal, flush, For, Show } from "solid-js";
import type { Item } from "./Dialogs";
import { Icon } from "./dialogIcons";
import { FolderIcon, TypeIcon } from "./filetypes";

const ROW = 30, MOST = 12;       // dialogs.css
const REST = 172;                // the title, the filter line, the foot and the room below the box
const [high, setHigh] = createSignal(innerHeight), [wide, setWide] = createSignal(innerWidth);
window.addEventListener("resize", () => { setHigh(innerHeight); setWide(innerWidth); });
/** How wide a list's box is inside. */
export const inside = (): number => Math.min(560, wide() - 16) - 24;
const top = () => Math.min(140, Math.max(8, high() * 0.14));
/** How many whole rows the window has room for. */
export const room = (): number => Math.max(2, Math.min(MOST, Math.floor((high() - top() - REST) / ROW)));

export type Rows = ReturnType<typeof useRows>;
export function useRows(items: () => Item[], slots: () => number) {
  const [find, setFind] = createSignal(""), [want, setAt] = createSignal(0), [from, setFrom] = createSignal(0);
  const found = createMemo(() => {
    const words = find().toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return items();
    const has = (text: string) => words.every((w) => text.toLowerCase().includes(w));
    const hits = items().filter((i) => has(`${i.label} ${i.about ?? ""} ${i.value}`));
    return [...hits.filter((i) => has(i.label)), ...hits.filter((i) => !has(i.label))];  // a name counts more than its folder
  });
  const at = () => Math.max(0, Math.min(want(), found().length - 1));
  const first = () => Math.max(0, Math.min(from(), found().length - slots()));
  const shown = createMemo(() => found().slice(first(), first() + slots()));
  const go = (to: number) => {
    const n = found().length, on = n ? (to + n) % n : 0;
    setFrom(on < first() ? on : on >= first() + slots() ? on - slots() + 1 : first());
    setAt(on);
    flush();
  };
  return {
    find, found, shown, first, at, go,
    now: (): Item | undefined => found()[at()],
    more: () => found().length - shown().length,
    type: (text: string) => { setFind(text); setAt(0); setFrom(0); flush(); },
    /** True: the key was for the list. */
    key: (e: KeyboardEvent): boolean => {
      const step = { ArrowDown: 1, ArrowUp: -1, PageDown: slots(), PageUp: -slots() }[e.key];
      if (!step) return false;
      e.preventDefault();
      go(Math.abs(step) === 1 ? at() + step : Math.max(0, Math.min(at() + step, found().length - 1)));
      return true;
    },
  };
}

export const Filter = (p: { rows: Rows; hint: string; name: string }) =>
  <div class="dl-find"><Icon name="search" />
    <input type="text" role="combobox" aria-expanded="true" aria-controls="dlRows" aria-activedescendant={p.rows.now() ? "dl" + p.rows.at() : undefined} aria-autocomplete="list"
      aria-label={p.name} placeholder={p.hint} spellcheck="false" autocomplete="off" value={p.rows.find()} onInput={(e) => p.rows.type(e.currentTarget.value)} /></div>;

/** A file by its type, folders as in the file tree. */
const RowIcon = (p: { item: Item }) => <Show when={p.item.icon === "file"} fallback={<Show when={p.item.icon === "folder" || p.item.icon === "project"} fallback={<Icon name={p.item.icon ?? ""} />}><FolderIcon add={p.item.icon === "folder"} /></Show>}>
  <TypeIcon path={p.item.value} /></Show>;

/** take: a click on a row. ticked: with a box before each row. pressed: after one of its small buttons. */
export function List(p: { rows: Rows; slots: number; name: string; none: string; take: (i: Item) => void; ticked?: (i: Item) => boolean; pressed?: () => void }) {
  const icons = () => p.rows.found().some((i) => i.icon);
  return <div class="dl-rows" id="dlRows" role="listbox" aria-label={p.name} aria-multiselectable={p.ticked ? "true" : undefined} style={{ height: p.slots * ROW + "px" }}>
    <For each={p.rows.shown()} keyed={(i) => i.value} fallback={<div class="dl-none">{p.none}</div>}>{(i, n) => {
      const at = () => p.rows.first() + n(), on = () => at() === p.rows.at(), ticked = () => p.ticked?.(i()) ?? false;
      return <div class={["dl-row", { on: on() }]} id={"dl" + at()} role="option" aria-selected={(p.ticked ? ticked() : on()) ? "true" : "false"} style={{ "--btns": i().buttons?.length ?? 0 }}
        onPointerMove={() => { if (!on()) p.rows.go(at()); }} onClick={() => p.take(i())}>
        <Show when={p.ticked}><span class={["dl-tick", { on: ticked() }]}><Icon name="tick" /></span></Show>
        <Show when={icons()}><span class="dl-ico"><RowIcon item={i()} /></span></Show>
        <span class="dl-label">{i().label}</span><span class={["dl-about", { whole: i().whole === true }]}>{i().about}</span>
        <Show when={i().buttons?.length}><span class="dl-btns"><For each={i().buttons}>{(b) =>
          <button class={["dl-ib", { danger: b.danger === true }]} data-tip={b.tip} aria-label={`${b.tip}: ${i().label}`} tabindex={on() ? "0" : "-1"}
            onClick={async (e) => { e.stopPropagation(); await b.press(); p.pressed?.(); }}><Icon name={b.icon} /></button>}</For></span></Show>
      </div>;
    }}</For>
  </div>;
}
/** What doesn't fit: the slot is there from the start. */
export const More = (p: { rows: Rows; why?: string }) =>
  <span class={["dl-more", { why: Boolean(p.why) }]} role="status">{p.why || (p.rows.more() ? `${p.rows.more()} more: type to find` : "")}</span>;
