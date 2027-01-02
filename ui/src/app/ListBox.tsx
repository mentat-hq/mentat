// The box for several values, such as lots, above the charts of a saved analysis (Analysis.tsx). Closed it says what is in it. Open, its values lie over
// the charts, as many as fit: typing finds one, Enter adds it, and a column pasted from a sheet comes in as one value a row.
import { createMemo, createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import { brief, MOST } from "./analyses";
import type { Filter } from "./asking";
import type { Analysis, Input } from "./analyses";
import { FileIcon } from "./fileicons";
import { pasted, valuesOf } from "./listed";

const ROW = 26, AROUND = 72;  // px: of a row, and of all else in the open list with some room below it

/** look: shows what is there already for these values. run: Enter in the empty box. filter: it holds this one's values, not an input's. */
export function ListBox(p: { input: Input; of: Analysis; look: () => void; run: () => void; filter?: { its: () => Filter | undefined; put: (values: readonly string[]) => void } }): JSX.Element {
  const { input, of } = untrack(() => ({ input: p.input, of: p.of })), { name } = input;
  const text = (): string => (p.filter ? p.filter.its()?.values.join(", ") : of.now().typed[name]) ?? "", all = createMemo(() => valuesOf(text()));
  const [open, setOpen] = createSignal(false), [find, setFind] = createSignal(""), [room, setRoom] = createSignal(8);
  let root: HTMLSpanElement | undefined, field: HTMLInputElement | undefined, back: string | null = null, was = "";
  const none = createMemo(() => { const no = new Set(of.now().ran?.empty?.[name]); return all().filter((v) => no.has(v)); }), ran = (): boolean => Boolean(of.now().ran?.empty?.[name]) && of.now().ran?.values[name] === text();
  const found = createMemo(() => { const q = find().trim().toLowerCase(), no = new Set(none()), some = q ? all().filter((v) => v.toLowerCase().includes(q)) : all(); return [...some.filter((v) => no.has(v)), ...some.filter((v) => !no.has(v))]; });
  const fresh = createMemo(() => { const had = new Set(all()); return valuesOf(find()).filter((v) => !had.has(v)); });
  const over = (): boolean => all().length > MOST, n = (x: number): string => x.toLocaleString("en"), values = (x: number): string => `${n(x)} ${x === 1 ? "value" : "values"}`;
  const tooMany = (): string => `${n(all().length)} given, ${n(MOST)} fit`;
  const head = (): string => (over() ? tooMany() : find().trim() ? `${n(found().length)} of ${values(all().length)}` : ran() && none().length ? `${n(all().length - none().length)} of ${n(all().length)} found` : values(all().length));
  const shown = createMemo(() => { const most = Math.max(1, room() - (fresh().length ? 1 : 0)); return found().slice(0, most); });
  const put = (next: readonly string[]): void => { back = untrack(text); if (p.filter) p.filter.put(next); else of.set({ typed: { ...untrack(of.now).typed, [name]: next.join(", ") } }); };
  const add = (more: readonly string[]): void => { setFind(""); put([...new Set([...untrack(all), ...more])]); flush(); };
  const fit = (): void => { const end = root?.closest(".an")?.getBoundingClientRect().bottom, from = field?.getBoundingClientRect().bottom; if (end && from) setRoom(Math.max(1, Math.floor((end - from - AROUND) / ROW))); flush(); };
  const show = (): void => { if (untrack(open)) return; was = untrack(text); setOpen(true); fit(); window.addEventListener("resize", fit); window.addEventListener("keydown", leave, true); };
  const off = (): void => { window.removeEventListener("resize", fit); window.removeEventListener("keydown", leave, true); };
  /** What was typed stays in sight if it isn't added. In an empty list there was nothing to find, so it is. */
  const shut = (left: boolean): void => {
    if (!untrack(open)) return;
    off();
    if (left && !untrack(all).length && untrack(fresh).length) add(untrack(fresh));
    setOpen(false); if (!left) setFind(""); flush();
    if (untrack(text) !== was) p.look();
  };
  /** Before the file view takes Escape (Files.tsx). */
  const leave = (e: KeyboardEvent): void => { if (e.key !== "Escape" || e.isComposing || !(e.target instanceof Node && root?.contains(e.target))) return; e.preventDefault(); e.stopImmediatePropagation(); field?.focus({ preventScroll: true }); shut(false); };
  const key = (e: KeyboardEvent): void => {
    if (e.isComposing) return;
    const inField = e.target === field;
    if (e.key === "Enter" && inField) { const more = untrack(fresh); if (more.length) { show(); add(more); } else if (untrack(find).trim()) { setFind(""); flush(); } else { was = untrack(text); shut(false); p.run(); } }
    else if (inField && !untrack(open) && !e.ctrlKey && !e.metaKey && !e.altKey && (e.key.length === 1 || ["Backspace", "Delete", "Process", "Unidentified"].includes(e.key))) { show(); return; }  // before the sign lands in "L0102 and 36 more"
    else if (e.key === "ArrowDown" && inField && !untrack(open)) show();
    else if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "z" && !untrack(find) && back !== null) { const old = back; put(valuesOf(old)); back = null; flush(); }
    else return;
    e.preventDefault(); e.stopPropagation();
  };
  /** The button that was pressed may go: a focus that is lost would close the list. */
  const keep = (next: readonly string[]): void => { field?.focus({ preventScroll: true }); put(next); flush(); };
  onSettled(() => off);
  return <span class="an-ask an-list-ask"><span>{input.ask}</span><span class={["lb", { open: open() }]} ref={(el) => { root = el; }} onKeyDown={key} onPointerDown={(e) => { if (!untrack(open) && e.target !== field) { e.preventDefault(); field?.focus({ preventScroll: true }); show(); } }} onFocusOut={(e) => { if (document.hasFocus() && !(e.relatedTarget instanceof Node && root?.contains(e.relatedTarget))) shut(true); }}>
    <Show when={open() || find()}><FileIcon name="find" /></Show>
    <input ref={(el) => { field = el; }} type="text" spellcheck="false" autocomplete="off" role="combobox" aria-haspopup="dialog" aria-expanded={open() ? "true" : "false"} aria-label={input.ask} placeholder={open() && all().length ? "Find, or paste a list" : "Type or paste a list"} value={open() || find() ? find() : brief(text())}
      onFocus={show} onPointerDown={show} onInput={(e) => { const typed = e.currentTarget.value; show(); setFind(typed); flush(); }}
      onPaste={(e) => { show(); const list = pasted(e); if (list.length) add(list); }} />
    <Show when={!open() && (over() || none().length)}><i class="lb-warn" data-tip={over() ? tooMany() : `${n(none().length)} gave no rows`}><FileIcon name="warn" /></i></Show>
    <Show when={!open() && all().length}><FileIcon name="fold" /></Show>
    <Show when={open() && (all().length || fresh().length)}><div class="lb-pop" role="group" aria-label={`${input.ask}: ${head()}`} onMouseDown={(e) => e.preventDefault()}>
      <Show when={all().length}><header><Show when={over()}><FileIcon name="warn" /></Show><span role="status">{head()}</span><button type="button" aria-label="Remove all" data-tip="Remove all" onClick={() => keep([])}><FileIcon name="trash" /></button></header></Show>
      <For each={shown()} keyed>{(v) => <div class="lb-row"><Show when={none().includes(v)}><FileIcon name="warn" /></Show><span>{v}</span><Show when={none().includes(v)}><em>no rows</em></Show><button type="button" aria-label={`Remove ${v}`} onClick={() => keep(untrack(all).filter((x) => x !== v))}><FileIcon name="close" /></button></div>}</For>
      <Show when={found().length > shown().length}><p>and {n(found().length - shown().length)} more</p></Show>
      <Show when={fresh().length}><button type="button" class="lb-add" onClick={() => add(untrack(fresh))}><span>Add {fresh().length > 1 ? values(fresh().length) : fresh()[0]}</span><FileIcon name="typed" /></button></Show></div></Show></span></span>;
}
