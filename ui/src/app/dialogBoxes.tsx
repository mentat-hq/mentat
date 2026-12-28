// What stands inside the box: a list to pick from, a yes or no, a line of text, the folder browser.
import { createMemo, createSignal, flush, For, Show, untrack } from "solid-js";
import type { Ask, Confirm, Item, Pick, PickFolder } from "./Dialogs";
import { isChord } from "../shared/Keycap";
import { Icon } from "./dialogIcons";
import { Filter, inside, List, More, room, useRows } from "./dialogList";
import { ask } from "./host";
import { keySays, No, Yes, YesNo } from "./YesNo";

type Done<T> = (v: T | null) => void;
const inButton = (e: Event): boolean => e.target instanceof HTMLButtonElement;

export function PickBox(p: { o: Pick; done: Done<string[]> }) {
  const o = p.o, [turn, setTurn] = createSignal(0), given = o.items;
  const all = createMemo(() => { turn(); return typeof given === "function" ? given() : given; });
  const most = createMemo((last?: number) => Math.max(last ?? 1, all().length));  // a row that goes leaves its place empty
  const slots = () => Math.min(room(), most()), rows = useRows(all, slots);
  const [ticks, setTicks] = createSignal<ReadonlySet<string>>(new Set(untrack(all).filter((i) => i.on).map((i) => i.value)));
  const ticked = () => all().filter((i) => ticks().has(i.value)).map((i) => i.value);
  let box: HTMLElement | undefined;
  const take = (i: Item | undefined) => {
    if (!i || o.stay) return;
    if (!o.many) { p.done([i.value]); return; }
    setTicks((was) => { const now = new Set(was); if (!now.delete(i.value)) now.add(i.value); return now; });
    flush();
  };
  const takeAll = () => { if (ticked().length) p.done(ticked()); };
  const key = (e: KeyboardEvent) => {
    if (rows.key(e) || e.key !== "Enter" || inButton(e)) return;
    e.preventDefault();
    if (o.many && isChord(e)) takeAll(); else take(rows.now());
  };
  return <div class="dl-box dl-pick" role="dialog" aria-modal="true" aria-label={o.title} ref={(el) => { box = el; }} onKeyDown={key}>
    <div class="dl-head"><span class="dl-title">{o.title}</span>
      <For each={o.tools ?? []}>{(b) => <button class={["dl-ib", { danger: b.danger === true }]} data-tip={b.tip} aria-label={b.tip} onClick={() => { void b.press(); }}><Icon name={b.icon} /></button>}</For></div>
    <Filter rows={rows} name={`Find in ${o.title}`} hint={o.hint || "Type to find"} />
    <List rows={rows} slots={slots()} name={o.title} none={all().length ? "Nothing found" : o.empty || "Nothing here yet"} take={take} ticked={o.many ? (i) => ticks().has(i.value) : undefined}
      pressed={() => { setTurn((n) => n + 1); flush(); box?.querySelector("input")?.focus(); }} />
    <Show when={o.many || o.tools?.length || most() > slots()} fallback={<div class="dl-end" />}>
      <div class="dl-foot"><More rows={rows} />
        <Show when={o.many}>{(verb) => <Yes tip={`${verb()} ${ticked().length || "nothing"}`} icon={o.danger ? "trash" : "tick"} word={String(ticked().length)} danger={o.danger} chord disabled={!ticked().length} press={takeAll} />}</Show></div>
    </Show>
  </div>;
}

/** Something is lost after the yes. */
export const ConfirmBox = (p: { o: Confirm; done: Done<true> }) => {
  const since = performance.now();
  return <div class="dl-box dl-ask" role="alertdialog" aria-modal="true" aria-label={p.o.yes} aria-describedby="dlText" tabindex="-1" autofocus
    onKeyDown={(e) => { if (keySays(e, e.currentTarget, since)) p.done(true); }}>
    <p id="dlText">{p.o.text}</p>
    <div class="dl-foot"><span class="dl-more" /><YesNo yes={p.o.yes} icon={p.o.icon} danger={!p.o.calm} answer={(yes) => p.done(yes || null)} /></div>
  </div>;
};

export function AskBox(p: { o: Ask; done: Done<string> }) {
  const [why, setWhy] = createSignal("");
  let input: HTMLInputElement | undefined;
  const send = () => {
    const text = input?.value.trim() ?? "", wrong = p.o.check?.(text) || (text ? "" : "Type something first");
    if (!wrong) { p.done(text); return; }
    setWhy(wrong); flush(); input?.focus();
  };
  return <div class="dl-box dl-ask" role="dialog" aria-modal="true" aria-label={p.o.title}>
    <div class="dl-head"><span class="dl-title">{p.o.title}</span></div>
    <div class="dl-find"><input type="text" ref={(el) => { input = el; }} aria-label={p.o.title} aria-invalid={why() ? "true" : undefined} aria-describedby="dlWhy" placeholder={p.o.hint} spellcheck="false" autocomplete="off"
      onInput={(e) => { setWhy(e.currentTarget.value.trim() ? p.o.check?.(e.currentTarget.value.trim()) ?? "" : ""); flush(); }}
      onKeyDown={(e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); if (!e.repeat) send(); } }} /></div>
    <div class="dl-foot"><span class="dl-more why" id="dlWhy" role="status">{why()}</span><YesNo yes={p.o.yes || "OK"} answer={(yes) => { if (yes) send(); else p.done(null); }} /></div>
  </div>;
}

interface Folder { path: string; up: string | null; names: string[] }
/** A path as parts to click. From the front, what the line has no room for becomes one "…". */
function crumbs(path: string, chars: number): { name: string; path: string }[] {
  const by = path.includes("\\") ? "\\" : "/", names = path.split(by).filter(Boolean), root = path.startsWith("/") ? "/" : "";
  const all = names.map((name, i) => ({ name, path: root + names.slice(0, i + 1).join(by) + (/:$/.test(name) ? by : "") }));
  if (root) all.unshift({ name: "/", path: "/" });
  let left = chars, from = all.length - 1;
  while (from > 0 && (left -= (all[from]?.name.length ?? 0) + 2) > (all[from - 1]?.name.length ?? 0)) from--;
  const cut = all[from - 1];
  return cut ? [{ name: "…", path: cut.path }, ...all.slice(from)] : all;
}
export function FolderBox(p: { o: PickFolder; done: Done<string> }) {
  const [at, setAt] = createSignal<Folder>({ path: "", up: null, names: [] }), [why, setWhy] = createSignal("");
  const slots = () => Math.min(room(), 10);
  const rows = useRows(() => at().names.map((n) => ({ value: n, label: n, icon: "project" })), slots);
  const parts = createMemo(() => crumbs(at().path, (inside() - 56) / 8));
  const yes = () => (p.o.yes.includes(" ") ? p.o.yes : `${p.o.yes} ${at().path.split(/[\\/]/).pop() ?? ""}`.trim());  // "Open shop": which folder it is
  let box: HTMLElement | undefined, asked = 0;
  const open = async (path?: string) => {
    const mine = ++asked, got = await ask<Partial<Folder>>({ type: "folders", ...(path ? { path } : {}) });
    if (mine !== asked) return;  // the person went on meanwhile
    if (got.why || !got.path) setWhy(got.why || "That folder can't be opened."); else {
      setWhy("");
      setAt({ path: got.path, up: got.up ?? null, names: got.names ?? [] });
      const input = box?.querySelector("input");
      if (input) input.value = "";
      rows.type("");
    }
    flush();
    box?.querySelector("input")?.focus();
  };
  const into = (i: Item | undefined) => { const { path } = at(), by = path.includes("\\") ? "\\" : "/"; if (i) void open(path.endsWith(by) ? path + i.value : path + by + i.value); };
  const up = () => { const to = at().up; if (to) void open(to); };
  const key = (e: KeyboardEvent) => {
    if (rows.key(e) || inButton(e)) return;
    if (e.key === "Backspace" && !rows.find()) { e.preventDefault(); up(); }
    else if (e.key === "Enter") { e.preventDefault(); if (isChord(e)) p.done(at().path || null); else into(rows.now()); }
  };
  void open(p.o.from);
  return <div class="dl-box dl-pick" role="dialog" aria-modal="true" aria-label={p.o.title} ref={(el) => { box = el; }} onKeyDown={key}>
    <div class="dl-head"><span class="dl-title">{p.o.title}</span></div>
    <div class="dl-path"><For each={parts()} keyed={false}>{(c, i) => <><Show when={i > 1 || i === 1 && parts()[0]?.name !== "/"}><span class="dl-by" aria-hidden="true">/</span></Show>
        <button class="dl-crumb" aria-label={c().path} onClick={() => { void open(c().path); }}>{c().name}</button></>}</For></div>
    <Filter rows={rows} name="Find a folder" hint="Type to find a folder" />
    <List rows={rows} slots={slots()} name="Folders" none={!at().path ? "" : at().names.length ? "Nothing found" : "No folders in here"} take={into} />
    <div class="dl-foot"><More rows={rows} why={why()} /><No press={() => p.done(null)} /><Yes tip={yes()} icon="project" word={p.o.yes.includes(" ") ? p.o.yes : at().path.split(/[\\/]/).pop()} chord disabled={!at().path} press={() => p.done(at().path)} /></div>
  </div>;
}
