// The changed files. The find line keeps the keyboard: letters narrow the list, arrows pick, Enter opens. Only whole rows show.
import { createMemo, createSignal, flush, For, onSettled, Show } from "solid-js";
import type { JSX } from "@solidjs/web";
import { FileIcon } from "./fileicons";
import type { FileIconName } from "./fileicons";

export interface Change { path: string; state: "new" | "edited" | "deleted" | "renamed"; added: number; removed: number }
const STATE: Record<Change["state"], { icon: FileIconName; tip: string }> = {
  new: { icon: "new", tip: "New" }, edited: { icon: "edited", tip: "Edited" }, deleted: { icon: "deleted", tip: "Deleted" }, renamed: { icon: "renamed", tip: "Renamed" } };
const ROW = 30;

export const nameOf = (path: string): string => path.split(/[\\/]/).pop() || path;
export const folderOf = (path: string): string => path.split(/[\\/]/).slice(0, -1).join("/") || (path.startsWith("/") ? "/" : "");
export const Stats = (p: { added: number; removed: number }): JSX.Element =>
  <span class="fv-stats"><span class="stat-add">{p.added ? "+" + p.added : ""}</span><span class="stat-del">{p.removed ? "−" + p.removed : ""}</span></span>;

const [query, setQuery] = createSignal(""), [picked, setPicked] = createSignal(0), [high, setHigh] = createSignal(0);
let input: HTMLInputElement | undefined;
export const focusList = (): void => input?.focus();
export function startList(at: number): void { setQuery(""); setPicked(Math.max(0, at)); flush(); }
/** Esc: true when there was something typed to take away. */
export function clearList(): boolean { if (!query()) return false; startList(0); return true; }

interface Props { files: readonly Change[]; onOpen: (path: string) => void }
/** Files that have every word typed, in order. */
const shown = (files: readonly Change[]): readonly Change[] => {
  const words = query().toLowerCase().split(/\s+/).filter(Boolean);
  return words.length ? files.filter((f) => words.every((w) => f.path.toLowerCase().includes(w))) : files;
};

/** The list came again: the same file stays picked. */
export function keepPick(was: readonly Change[], is: readonly Change[]): void {
  const path = shown(was)[picked()]?.path, i = shown(is).findIndex((f) => f.path === path);
  if (i >= 0) setPicked(i);
}

export const FileFind = (p: Props): JSX.Element => {
  function key(e: KeyboardEvent): void {
    const all = shown(p.files), last = all.length - 1, page = Math.max(1, Math.floor(high() / ROW) - 1);
    const to: Record<string, number> = { ArrowDown: picked() + 1, ArrowUp: picked() - 1, PageDown: picked() + page, PageUp: picked() - page };
    if (e.key in to && !e.altKey) { e.preventDefault(); setPicked(Math.max(0, Math.min(last, to[e.key] ?? 0))); }
    else if (e.key === "Enter" && !e.isComposing) { const f = all[Math.min(picked(), last)]; if (f) { e.preventDefault(); p.onOpen(f.path); } }
  }
  return <input class="fv-filter" type="text" spellcheck="false" autocomplete="off" role="combobox" aria-expanded="true" aria-controls="fvList" aria-activedescendant={"fv-" + picked()}
    aria-label="Find a changed file" placeholder={`${p.files.length} changed ${p.files.length === 1 ? "file" : "files"}`} value={query()} ref={(el) => { input = el; }}
    onInput={(e) => { setQuery(e.currentTarget.value); setPicked(0); }} onKeyDown={key} />;
};

export const FileList = (p: Props): JSX.Element => {
  let box: HTMLDivElement | undefined;
  const all = createMemo(() => shown(p.files)), at = () => Math.min(picked(), all().length - 1);
  const fit = () => { const n = Math.floor(high() / ROW); return all().length > n ? Math.max(1, n - 1) : n; };  // the last line then says how many more
  const from = createMemo(() => Math.max(0, Math.min(at() - Math.floor(fit() / 2), all().length - fit())));
  const more = () => all().length - fit();
  onSettled(() => {
    if (!box) return;
    const el = box, size = new ResizeObserver(() => { setHigh(el.clientHeight); });
    size.observe(el);
    return () => size.disconnect();
  });
  return <div class="fv-list" ref={(el) => { box = el; }}>
    <div id="fvList" role="listbox" aria-label="Changed files"><For each={all().slice(from(), from() + fit())} keyed={(f) => f.path}>{(f, i) =>
      <div class="fv-row" id={"fv-" + (from() + i())} role="option" aria-selected={from() + i() === at() ? "true" : "false"} onClick={() => p.onOpen(f().path)}>
        <span class={["fv-state", f().state]} role="img" aria-label={STATE[f().state].tip} data-tip={STATE[f().state].tip}><FileIcon name={STATE[f().state].icon} /></span>
        <span class="fv-name">{nameOf(f().path)}</span><span class="fv-dir">{folderOf(f().path)}</span><Stats added={f().added} removed={f().removed} />
      </div>}</For></div>
    <Show when={more() > 0}><div class="fv-more">{more()} more: type to find</div></Show>
    <Show when={!all().length}><p class="fv-none">{p.files.length ? "No file has that name." : "No changes."}</p></Show>
  </div>;
};
