// What's new in this version, inside mentat: the new features on the left, the chosen one's words on the right with a button
// that opens it (places.ts). The words are the release's own notes (notes/), which come with mentat, so it works offline.
import type { JSX } from "@solidjs/web";
import { createMemo, createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import { capOf } from "../shared/keys";
import { Keycap, MAC } from "../shared/Keycap";
import { notice, show } from "./Dialogs";
import { Icon } from "./dialogIcons";
import { ask, local, post } from "./host";
import { EXACT, NOWHERE, type Place, PLACES, visit } from "./places";

interface Note { topic: string; kind: string; top: boolean; title: string; text: string; points: string[]; where: string }
interface News { version: string; date: string; security: boolean; notes: Note[]; page: string; opened: string[] }
interface Line { words: string; of?: Note; lead?: boolean }  // of: a note that may have a place. lead: a feature's first sentence
const FIXES = "/fixes", KNOW = "/know";  // rows of the list that aren't one note: no topic has a slash
const GROUPS: Record<string, { name: string; icon: string; kinds: string[] }> = {
  [FIXES]: { name: "Better and fixed", icon: "tick", kinds: ["better", "fixed"] },
  [KNOW]: { name: "Good to know", icon: "info", kinds: ["know"] },
};
const [chosen, choose] = createSignal(""), [opened, setOpened] = createSignal<string[]>([]);  // kept: it opens again where you were

let byKey: ((what: string) => void) | null = null;
/** A shortcut while the box is open (keys.ts): the one that its button shows presses it. false: the box isn't open. */
export const newsKey = (what: string): boolean => { const press = byKey; press?.(what); return press !== null; };

const placeOf = (n: Note | undefined): Place | undefined => (n && Object.hasOwn(PLACES, n.where) ? PLACES[n.where] : undefined);
/** `mentat chart FILE ...`, where the note names one and the feature has no place. */
const commandOf = (n: Note): string => (placeOf(n) ? "" : /(?<![^\s(])`(mentat [^`]+)`/.exec([n.text, ...n.points].join(" "))?.[1] ?? "");
const CODE = /(?<![^\s(])`([^`]+)`/;  // not the key in Ctrl+`
const plain = (text: string): string => text.split(CODE).join("");
const Words = (p: { of: string }): JSX.Element => <For each={p.of.split(CODE)} keyed={false}>{(part, i) => <>{i % 2 ? <code>{part()}</code> : part()}</>}</For>;
const day = (date: string): string => new Date(date + "T12:00").toLocaleDateString("en-US", { month: "long", day: "numeric" });

const freshOf = (news: News): Note[] => news.notes.filter((n) => n.kind === "new").sort((a, b) => Number(b.top) - Number(a.top));
const groupOf = (news: News, id: string): Note[] => news.notes.filter((n) => GROUPS[id]?.kinds.includes(n.kind));
const rowsOf = (news: News): string[] => [...freshOf(news).map((n) => n.topic), ...Object.keys(GROUPS).filter((id) => groupOf(news, id).length || (id === FIXES && news.security))];

const Box = (p: { its: News; done: (go: (() => void) | null) => void }): JSX.Element => {
  let box: HTMLDivElement | undefined, list: HTMLDivElement | undefined, main: HTMLDivElement | undefined;
  const news = untrack(() => p.its), fresh = freshOf(news), rows = rowsOf(news), group = (id: string): Note[] => groupOf(news, id);
  const note = (): Note | undefined => fresh.find((n) => n.topic === chosen());
  const [listed, setListed] = createSignal(false), [copied, setCopied] = createSignal("");  // listed: the list, in a narrow window
  // Nothing scrolls. What is too much for the height comes page by page: the features, and the words or lines of the chosen one.
  const [room, setRoom] = createSignal(fresh.length), [first, setFirst] = createSignal(0), [fits, setFits] = createSignal(1);
  const from = (): number => Math.floor(Math.max(0, fresh.findIndex((n) => n.topic === chosen())) / room()) * room();
  const lines = createMemo((): Line[] => {
    const n = note();
    if (n) return [...(n.text ? [{ words: n.text, lead: true }] : []), ...n.points.map((words) => ({ words }))];
    return [...group(chosen()).map((of) => ({ words: of.title, of })), ...(chosen() === FIXES && news.security ? [{ words: "Includes security fixes" }] : [])];
  });
  const shown = (): Line[] => lines().slice(first(), first() + fits());
  const over = (el: HTMLElement): boolean => el.scrollHeight > el.clientHeight;
  function fit(): void {
    if (!list || !main) return;
    const had = document.activeElement?.matches(".nw-more") ? document.activeElement.parentElement : null;
    setRoom(Math.max(1, fresh.length)); setFits(Math.max(1, lines().length)); flush();
    while (over(list) && room() > 1) { setRoom(room() - 1); flush(); }
    while (over(main) && fits() > 1) { setFits(fits() - 1); flush(); }
    if (had && document.activeElement === document.body) (had.querySelector<HTMLElement>(".nw-more") ?? box)?.focus();
  }
  const land = (): void => {
    const row = box?.querySelector<HTMLElement>('.nw-row[aria-current="true"]'), go = box?.querySelector<HTMLElement>(".nw-go");
    (row?.checkVisibility() ? row : go ?? box)?.focus();
  };
  const to = (id: string): void => { choose(id); setFirst(0); setCopied(""); flush(); fit(); land(); };
  const open = (n: Note, place: Place): void => {
    if (!opened().includes(n.topic)) { setOpened((all) => [...all, n.topic]); post({ type: "news", used: n.topic }); }
    p.done(() => visit(place, EXACT[n.topic]));
  };
  const copy = (text: string): void => { void navigator.clipboard?.writeText(text).then(() => { setCopied(text); flush(); }, () => {}); };
  function press(): void {
    const n = note(), place = placeOf(n);
    if (n && place) open(n, place); else if (n && commandOf(n)) copy(commandOf(n));
  }
  function key(e: KeyboardEvent): void {
    const by = e.key === "ArrowDown" ? 1 : e.key === "ArrowUp" ? -1 : 0;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.repeat && !by) { if (e.key !== "Tab") e.preventDefault(); return; }  // Enter is still down from the notice
    if (by) { const next = rows[rows.indexOf(chosen()) + by]; if (next !== undefined) to(next); }
    else if (e.key === "Enter" && e.target instanceof Element && e.target.matches('.nw-row[aria-current="true"], .nw-box')) { if (listed()) { setListed(false); flush(); fit(); land(); } else press(); }
    else return;
    e.preventDefault(); e.stopPropagation();
  }
  byKey = (what) => { if (placeOf(note())?.act === what) press(); };
  onSettled(() => {
    queueMicrotask(() => { fit(); land(); });  // after the box layer took the keyboard
    const size = new ResizeObserver(() => fit());
    if (box) size.observe(box);
    return () => { size.disconnect(); byKey = null; };
  });
  const Row = (r: { id: string; icon: string; name: string; end?: JSX.Element }): JSX.Element =>
    <button class={["nw-row", { on: chosen() === r.id }]} data-topic={r.id.startsWith("/") ? undefined : r.id} aria-current={chosen() === r.id ? "true" : undefined} tabindex={chosen() === r.id ? "0" : "-1"}
      onClick={() => { setListed(false); to(r.id); }}><Icon name={r.icon} /><span>{r.name}</span>{r.end}</button>;
  const More = (m: { from: number; to: number; of: number; go: (next: number) => void }): JSX.Element =>
    <button class="nw-more" aria-label={`${m.from + 1} to ${m.to} of ${m.of}: show the next ones`} onClick={() => m.go(m.to < m.of ? m.to : 0)}>{m.from + 1}–{m.to} of {m.of}<Icon name="back" /></button>;
  return <div class={["nw-box", { listed: listed() }]} role="dialog" aria-modal="true" aria-label="What's new" tabindex="-1" ref={(el) => { box = el; }} onKeyDown={key}>
    <div class={["nw-list", { tight: room() < fresh.length }]} ref={(el) => { list = el; }}>
      <For each={fresh.slice(from(), from() + room())}>{(n) => <Row id={n.topic} icon={placeOf(n)?.icon ?? NOWHERE[n.where] ?? "spark"} name={plain(n.title)}
        end={<i class="nw-was"><Show when={opened().includes(n.topic)}><span role="img" aria-label="Opened"><Icon name="tick" /></span></Show></i>} />}</For>
      <Show when={room() < fresh.length}><More from={from()} to={Math.min(from() + room(), fresh.length)} of={fresh.length} go={(next) => { const n = fresh[next]; if (n) to(n.topic); }} /></Show>
      <Show when={fresh.length && rows.length > fresh.length}><div class="nw-sep" /></Show>
      <For each={rows.filter((id) => GROUPS[id])}>{(id) => <Row id={id} icon={GROUPS[id]!.icon} name={GROUPS[id]!.name} end={<em>{group(id).length || ""}</em>} />}</For>
    </div>
    <div class="nw-head"><button class="dl-ib nw-ib nw-ph" data-tip="All of it" aria-label="All of it" aria-expanded={listed() ? "true" : "false"} onClick={() => { setListed(!listed()); flush(); fit(); land(); }}><Icon name="list" /></button>
      <b>What's new</b><span class="nw-soft">{news.version} · {day(news.date)}</span>
      <Show when={news.page}><button class="dl-ib nw-ib" data-tip="Web page, for sharing" aria-label="Web page, for sharing" onClick={() => window.mentatLink?.(news.page)}><Icon name="out" /></button></Show>
      <button class="dl-ib nw-ib" data-tip="Close" aria-label="Close" onClick={() => p.done(null)}><Icon name="close" /></button></div>
    <div class="nw-main" ref={(el) => { main = el; }}>
      <Show when={note()} fallback={<For each={shown()}>{(line) => <div class="nw-line"><span><Words of={line.words} /></span>
        <Show when={placeOf(line.of)}>{(at) => <button class="dl-ib nw-ib" data-tip={"Open " + at().name} aria-label={"Open " + at().name} onClick={() => { if (line.of) open(line.of, at()); }}><Icon name={at().icon} /></button>}</Show></div>}</For>}>
        {(n) => <div class="nw-text"><h3><Words of={n().title} /></h3>
          <Show when={placeOf(n())}>{(at) => <button class="nw-go" aria-describedby="nwWords" aria-keyshortcuts={at().act ? capOf(at().act ?? "", MAC).replaceAll(" ", "+") : undefined} onClick={press}><Icon name={at().icon} />Open {at().name}
            <Show when={at().act}>{(act) => <Keycap keys={capOf(act(), MAC)} />}</Show></button>}</Show>
          <Show when={commandOf(n())}>{(line) => <button class="nw-go plain" aria-describedby="nwWords" data-tip={copied() ? "Copied" : "Copy"} aria-label={"Copy " + line()} onClick={press}><code>{line()}</code><Icon name={copied() ? "tick" : "copy"} /></button>}</Show>
          <div id="nwWords"><For each={shown()}>{(line) => <p class={{ point: !line.lead }}><Words of={line.words} /></p>}</For></div></div>}
      </Show>
      <Show when={fits() < lines().length}><More from={first()} to={first() + shown().length} of={lines().length} go={(next) => { setFirst(next); flush(); fit(); }} /></Show>
      <span class="nw-said" role="status">{copied() ? "Copied" : ""}</span>
    </div>
  </div>;
};

export async function openNews(): Promise<void> {
  const got = await ask<News>({ type: "news" });
  if (!got.notes?.length) { notice({ notice: "news", level: "warn", text: "Only a released mentat says what's new in it." }); return; }
  setOpened(got.opened);
  if (!rowsOf(got).includes(chosen())) choose(rowsOf(got)[0] ?? "");
  flush();
  (await show<() => void>((done) => <Box its={got} done={done} />))?.();
}
export function mountNews(): void {
  local("settings", ({ msg }) => {  // its row in Settings
    if (typeof msg !== "object" || msg === null || !("action" in msg) || msg.action !== "news") return false;
    void openNews();
    return true;
  });
}
