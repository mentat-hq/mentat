// What's new in this version, inside mentat: the new features on the left, the chosen one's words on the right with a button
// that opens it (places.ts). After skipped versions that is all since the one before. The words are the releases' own notes
// (notes/), which come with mentat, so it works offline, and so do the older versions (Versions.tsx), which open in the same box.
// Those of a version that isn't installed yet come from GitHub when the person asks for them: Update then stands in place of Open.
import type { JSX } from "@solidjs/web";
import { createMemo, createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import { capOf } from "../shared/keys";
import { Keycap, MAC } from "../shared/Keycap";
import { aside, notice, show } from "./Dialogs";
import { newsRead, newsUsed } from "./dialogNotices";
import { Icon } from "./dialogIcons";
import { Film, fitFilm } from "./Film";
import { ask, local, post } from "./host";
import { EXACT, goHome, home, look, mark, NOWHERE, type Place, PLACES } from "./places";
import { day, type Note, plain, type Release, split, useVersions, Versions } from "./Versions";

/** since: the version before, if releases were skipped: notes then has theirs too. versions: every one, this one first. */
interface News extends Release { page: string; opened: string[]; since?: string; versions?: Release[] }
interface Line { words: string; of?: Note; lead?: boolean }  // of: a note that may have a place. lead: a feature's first sentence
const FIXES = "/fixes", KNOW = "/know", ALL = "/all";  // rows of the list that aren't one note: no topic has a slash
const GROUPS: Record<string, { name: string; icon: string; kinds: string[] }> = {
  [FIXES]: { name: "Better and fixed", icon: "tick", kinds: ["better", "fixed"] },
  [KNOW]: { name: "Good to know", icon: "info", kinds: ["know"] },
};
// Kept when a feature was opened from the box: it opens again where you were. viewed: one of All versions, else ""
const [chosen, choose] = createSignal(""), [viewed, view] = createSignal(""), [opened, setOpened] = createSignal<string[]>([]);
const [lost, setLost] = createSignal<string[]>([]);  // notes whose thing didn't show here: they have no button any more
const said = Object.assign(document.createElement("div"), { id: "nwSaid", role: "status" });  // for a screen reader, while the box is aside

let byKey: ((what: string) => void) | null = null;
/** A shortcut while the box is open (keys.ts): the one that its button shows presses it. false: the box isn't open. */
export const newsKey = (what: string): boolean => { const press = byKey; press?.(what); return press !== null; };

/** With an exact thing to show there, else no button: an area that lights up says nothing. */
const placeOf = (n: Note | undefined): Place | undefined => { const at = n && !lost().includes(n.topic) && Object.hasOwn(PLACES, n.where) ? PLACES[n.where] : undefined; if (at?.hidden?.()) return undefined; return at?.spot || (n && Object.hasOwn(EXACT, n.topic)) ? at : undefined; };
/** `mentat chart FILE ...`, where the note names one and the feature has no place. */
const commandOf = (n: Note): string => (placeOf(n) ? "" : /(?<![^\s(])`(mentat [^`]+)`/.exec([n.text, ...n.points].join(" "))?.[1] ?? "");
const Words = (p: { of: string }): JSX.Element => <For each={split(p.of)} keyed={false}>{(part, i) => <>{i % 2 ? <code>{part()}</code> : part()}</>}</For>;

const freshOf = (news: Release): Note[] => news.notes.filter((n) => n.kind === "new").sort((a, b) => Number(b.top) - Number(a.top));
const groupOf = (news: Release, id: string): Note[] => news.notes.filter((n) => GROUPS[id]?.kinds.includes(n.kind));
const nowOf = (its: News): Release => its.versions?.find((v) => v.version === viewed()) ?? its;
const rowsOf = (its: News, news = nowOf(its)): string[] => [...freshOf(news).map((n) => n.topic), ...Object.keys(GROUPS).filter((id) => groupOf(news, id).length || (id === FIXES && news.security)), ...((its.versions?.length ?? 0) > 1 ? [ALL] : [])];

type Done = (go: (() => void) | null) => void;
const Head = (p: { name: string; small: JSX.Element; page: string; done: Done; lead?: JSX.Element }): JSX.Element =>
  <div class="nw-head">{p.lead}<b>{p.name}</b><span class="nw-soft">{p.small}</span>
    <Show when={p.page}><button class="dl-ib nw-ib" data-tip="Web page, for sharing" aria-label="Web page, for sharing" onClick={() => window.mentatLink?.(p.page)}><Icon name="out" /></button></Show>
    <button class="dl-ib nw-ib" data-tip="Close" aria-label="Close" onClick={() => p.done(null)}><Icon name="close" /></button></div>;
const Update = (p: { done: Done }): JSX.Element => <button class="nw-go wide" onClick={() => p.done(() => post({ type: "update" }))}><Icon name="download" />Update</button>;
const Later = (): JSX.Element => <>not installed<span class="nw-day"> yet</span></>;

const Box = (p: { its: News; done: Done }): JSX.Element => {
  let box: HTMLDivElement | undefined, list: HTMLDivElement | undefined, main: HTMLDivElement | undefined;
  const its = untrack(() => p.its), past = useVersions(its.versions ?? []), all = (): boolean => chosen() === ALL;
  const news = createMemo(() => nowOf(its)), fresh = createMemo(() => freshOf(news())), rows = createMemo(() => rowsOf(its)), group = (id: string): Note[] => groupOf(news(), id);
  const later = (): boolean => news().later === true;
  const note = (): Note | undefined => fresh().find((n) => n.topic === chosen());
  const heading = (): string => (later() && !all() ? GROUPS[chosen()]?.name ?? `mentat ${news().version}` : "");
  /** The web page of what shows, in the same place as this version's. */
  const page = (): string => (all() || viewed() ? its.page.replace(/[^/]+\/$/, all() ? "" : viewed() + "/") : its.page);
  const [listed, setListed] = createSignal(false), [copied, setCopied] = createSignal("");  // listed: the list, in a narrow window
  // Nothing scrolls. What is too much for the height comes page by page: the features, and the words or lines of the chosen one.
  const [room, setRoom] = createSignal(untrack(fresh).length), [first, setFirst] = createSignal(0), [fits, setFits] = createSignal(1);
  const from = (): number => Math.floor(Math.max(0, fresh().findIndex((n) => n.topic === chosen())) / room()) * room();
  const lines = createMemo((): Line[] => {
    const n = note();
    if (n) return [...(n.text ? [{ words: n.text, lead: true }] : []), ...n.points.map((words) => ({ words }))];
    return [...group(chosen()).map((of) => ({ words: of.title, of })), ...(chosen() === FIXES && news().security ? [{ words: "Includes security fixes" }] : [])];
  });
  const shown = (): Line[] => lines().slice(first(), first() + fits());
  const over = (el: HTMLElement): boolean => el.scrollHeight > el.clientHeight;
  function fit(): void {
    if (!list || !main) return;
    const had = document.activeElement?.matches(".nw-more") ? document.activeElement.parentElement : null, film = main.querySelector<HTMLElement>(".nw-film:focus");
    fitFilm(main, false);
    setRoom(Math.max(1, fresh().length)); setFits(Math.max(1, lines().length)); flush();
    while (over(list) && room() > 1) { setRoom(room() - 1); flush(); }
    if (all()) past.fit(main); else while (over(main) && fits() > 1) { setFits(fits() - 1); flush(); }
    fitFilm(main, true);  // it gets what the words leave
    if (film) (film.hidden ? box : film)?.focus();
    if (had && document.activeElement === document.body) (had.querySelector<HTMLElement>(".nw-more") ?? box)?.focus();
  }
  const find = (): void => { box?.querySelector("input")?.focus(); };
  const land = (): void => {
    const row = box?.querySelector<HTMLElement>('.nw-row[aria-current="true"]'), go = box?.querySelector<HTMLElement>(".nw-go");
    if (all() && !row?.checkVisibility()) find(); else (row?.checkVisibility() ? row : later() ? box : go ?? box)?.focus();
  };
  const to = (id: string): void => { choose(id); setFirst(0); setCopied(""); flush(); fit(); land(); };
  /** A version of the list, at the note that has the line which was found. */
  function openAt(r: Release, line: string): void {
    const n = r.notes.find((x) => [x.title, x.text, ...x.points].some((t) => t && plain(t) === line));
    view(r.version); flush();
    to((n?.kind === "new" ? n.topic : Object.keys(GROUPS).find((id) => n && GROUPS[id]?.kinds.includes(n.kind))) ?? rows()[0] ?? ALL);
    const at = n ? lines().findIndex((l) => l.of === n) : 0;
    if (at >= fits()) { setFirst(Math.floor(at / fits()) * fits()); flush(); fit(); }
  }
  let away: (() => void) | null = null;
  /** The box steps aside, shows the thing, and is back. Who goes on there has What's new's sign as the way back. */
  const open = (n: Note, place: Place): void => {
    const had = document.activeElement;
    if (!opened().includes(n.topic)) { setOpened((all) => [...all, n.topic]); post({ type: "news", used: n.topic }); }
    aside(true);
    said.textContent = `Showing ${place.name}. What's new comes back.`;
    away = look(place, EXACT[n.topic], (how) => {
      away = null;
      said.textContent = "";
      if (how === "stays") {
        const at = document.activeElement;
        p.done(() => {
          post({ type: "news", used: n.topic, stays: true });
          newsUsed();
          if (at instanceof HTMLElement && at !== document.body) at.focus();
          mark(home());
        });
        return;
      }
      aside(false);
      if (how === "lost") { setLost((all) => [...all, n.topic]); flush(); fit(); land(); }
      else if (had instanceof HTMLElement) had.focus({ preventScroll: true });
    });
  };
  const copy = (text: string): void => { void navigator.clipboard?.writeText(text).then(() => { setCopied(text); flush(); }, () => {}); };
  function press(): void {
    const n = note(), place = placeOf(n);
    if (all()) find(); else if (later()) box?.querySelector<HTMLElement>(".nw-go")?.focus();  // a second Enter updates
    else if (n && place) open(n, place); else if (n && commandOf(n)) copy(commandOf(n));
  }
  function key(e: KeyboardEvent): void {
    const by = e.key === "ArrowDown" ? 1 : e.key === "ArrowUp" ? -1 : 0;
    if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
    if (e.target instanceof HTMLInputElement) {
      if (!past.rows.key(e) && e.key !== "Enter") return;
      if (e.key === "Enter" && !e.repeat) past.take(openAt);
      e.preventDefault(); e.stopPropagation();
      return;
    }
    if (e.repeat && !by) { if (e.key !== "Tab") e.preventDefault(); return; }  // Enter is still down from the notice
    const film = main?.querySelector<HTMLElement>(".nw-film");
    if (e.key === " ") { if (!(e.target instanceof Element && e.target.matches('.nw-row[aria-current="true"], .nw-box')) || !film?.checkVisibility()) return; film.click(); }
    else if (by) { const next = rows()[rows().indexOf(chosen()) + by]; if (next !== undefined) to(next); }
    else if (e.key === "Enter" && e.target instanceof Element && e.target.matches('.nw-row[aria-current="true"], .nw-box')) { if (listed()) { setListed(false); flush(); fit(); land(); } else press(); }
    else return;
    e.preventDefault(); e.stopPropagation();
  }
  byKey = (what) => { if (!later() && placeOf(note())?.act === what) press(); };
  onSettled(() => {
    queueMicrotask(() => { fit(); land(); });  // after the box layer took the keyboard
    const size = new ResizeObserver(() => fit());
    if (box) size.observe(box);
    return () => { size.disconnect(); byKey = null; away?.(); said.textContent = ""; };
  });
  const Row = (r: { id: string; icon: string; name: string; end?: JSX.Element }): JSX.Element =>
    <button class={["nw-row", { on: chosen() === r.id }]} data-topic={r.id.startsWith("/") ? undefined : r.id} aria-current={chosen() === r.id ? "true" : undefined} tabindex={chosen() === r.id ? "0" : "-1"}
      onClick={() => { setListed(false); to(r.id); if (r.id === ALL) find(); }}><Icon name={r.icon} /><span>{r.name}</span>{r.end}</button>;
  const More = (m: { from: number; to: number; of: number; go: (next: number) => void }): JSX.Element =>
    <button class="nw-more" aria-label={`${m.from + 1} to ${m.to} of ${m.of}: show the next ones`} onClick={() => m.go(m.to < m.of ? m.to : 0)}>{m.from + 1}–{m.to} of {m.of}<Icon name="back" /></button>;
  return <div class={["nw-box", { listed: listed() }]} role="dialog" aria-modal="true" aria-label="What's new" tabindex="-1" ref={(el) => { box = el; }} onKeyDown={key}>
    <div class={["nw-list", { tight: room() < fresh().length }]} ref={(el) => { list = el; }}>
      <For each={fresh().slice(from(), from() + room())}>{(n) => <Row id={n.topic} icon={PLACES[n.where]?.icon ?? NOWHERE[n.where] ?? "tag"} name={plain(n.title)}
        end={<i class="nw-was"><Show when={!later() && opened().includes(n.topic)}><span role="img" aria-label="Opened"><Icon name="tick" /></span></Show></i>} />}</For>
      <Show when={room() < fresh().length}><More from={from()} to={Math.min(from() + room(), fresh().length)} of={fresh().length} go={(next) => { const n = fresh()[next]; if (n) to(n.topic); }} /></Show>
      <Show when={fresh().length && rows().some((id) => GROUPS[id])}><div class="nw-sep" /></Show>
      <For each={rows().filter((id) => GROUPS[id])}>{(id) => <Row id={id} icon={GROUPS[id]!.icon} name={GROUPS[id]!.name} end={<em>{group(id).length || ""}</em>} />}</For>
      <Show when={rows().includes(ALL)}><div class="nw-all"><Row id={ALL} icon="list" name="All versions" /></div></Show>
    </div>
    <Head name={all() ? "All versions" : "What's new"} page={its.page && page()} done={p.done} lead={<button class="dl-ib nw-ib nw-ph" data-tip="All of it" aria-label="All of it" aria-expanded={listed() ? "true" : "false"} onClick={() => { setListed(!listed()); flush(); fit(); land(); }}><Icon name="list" /></button>}
      small={<Show when={!all()}>{!viewed() && its.since ? <span class={{ "nw-day": later() }}>since {its.since}{later() ? " · " : ""}</span> : <>{news().version}<span class={{ "nw-day": later() }}> · {day(news().date, "long")}</span>{later() ? " · " : ""}</>}<Show when={later()}><Later /></Show></Show>} />
    <div class="nw-main" ref={(el) => { main = el; }}>
      <Show when={all()}><Versions its={past} take={openAt} more={More} /></Show>
      <Show when={note()} fallback={<><Show when={heading()}>{(h) => <div class="nw-text"><h3>{h()}</h3><Update done={p.done} /></div>}</Show><For each={shown()}>{(line) => <div class="nw-line"><span><Words of={line.words} /></span>
        <Show when={later() ? undefined : placeOf(line.of)}>{(at) => <button class="dl-ib nw-ib" data-tip={(at().verb ?? "Open") + " " + at().name} aria-label={(at().verb ?? "Open") + " " + at().name} onClick={() => { if (line.of) open(line.of, at()); }}><Icon name={at().icon} /></button>}</Show></div>}</For></>}>
        {(n) => <div class="nw-text"><h3><Words of={n().title} /></h3>
          <Show when={later()}><Update done={p.done} /></Show>
          <Show when={later() ? undefined : placeOf(n())}>{(at) => <button class="nw-go" aria-describedby="nwWords" aria-keyshortcuts={at().act ? capOf(at().act ?? "", MAC).replaceAll(" ", "+") : undefined} onClick={press}><Icon name={at().icon} />{at().verb ?? "Open"} {at().name}
            <Show when={at().act}>{(act) => <Keycap keys={capOf(act(), MAC)} />}</Show></button>}</Show>
          <Show when={later() ? "" : commandOf(n())}>{(line) => <button class="nw-go plain" aria-describedby="nwWords" data-tip={copied() ? "Copied" : "Copy"} aria-label={"Copy " + line()} onClick={press}><code>{line()}</code><Icon name={copied() ? "tick" : "copy"} /></button>}</Show>
          <div id="nwWords"><For each={shown()}>{(line) => <p class={{ point: !line.lead }}><Words of={line.words} /></p>}</For></div></div>}
      </Show>
      <Show when={shown().length < lines().length}><More from={first()} to={first() + shown().length} of={lines().length} go={(next) => { setFirst(next); flush(); fit(); }} /></Show>
      <Show when={note()?.film ? note()?.topic : undefined} keyed>{(topic) => <Film topic={topic} seconds={note()?.film ?? 0} ready={fit} />}</Show>
      <span class="nw-said" role="status">{copied() ? "Copied" : ""}</span>
    </div>
  </div>;
};

/** Of the newer version that a notice offers. Its words may take a moment, or not come: Update is there from the start. */
const Ahead = (p: { version: string; done: Done }): JSX.Element => {
  const [got, setGot] = createSignal<(News & { why?: string }) | null>(null);
  onSettled(() => {
    let here = true;
    void ask<News>({ type: "news", out: p.version }).then((its) => {
      if (!here) return;
      if (!its.why) { setOpened(its.opened); choose(rowsOf(its).find((id) => id !== ALL) ?? ""); }
      setGot(its); flush();
    });
    return () => { here = false; };
  });
  return <Show when={got()?.why ? null : got()} fallback={<div class="nw-box" role="dialog" aria-modal="true" aria-label="What's new" tabindex="-1" autofocus>
    <div class="nw-list" /><Head name="What's new" small={<>{p.version} · <Later /></>} page={got()?.page ?? ""} done={p.done} lead={<i class="nw-ib nw-ph" />} />
    <div class="nw-main"><div class="nw-text"><h3>mentat {p.version}</h3><Update done={p.done} /><div id="nwWords" role="status">{got()?.why ?? <span class="nw-wait">Getting its notes</span>}</div></div></div></div>}>
    {(its) => <Box its={its()} done={p.done} />}</Show>;
};

let boxes = 0;
/** out: the version of a newer mentat, else what is new in this one. */
export async function openNews(out = ""): Promise<void> {
  if (out) {
    const own = [chosen(), viewed()] as const, mine = ++boxes;
    view(""); choose(""); flush();
    const go = await show<() => void>((done) => <Ahead version={out} done={done} />);
    if (mine === boxes) { choose(own[0]); view(own[1]); flush(); }  // else the next box shows already
    go?.();
    return;
  }
  const got = await ask<News>({ type: "news" });
  newsRead();
  boxes++;
  if (!got.notes?.length && !got.versions?.length) { notice({ notice: "news", level: "warn", text: "Only a released mentat says what's new in it." }); return; }
  setOpened(got.opened); setLost([]);  // what was too slow once has its button again
  if (!rowsOf(got).includes(chosen())) choose(rowsOf(got)[0] ?? "");
  flush();
  const go = await show<() => void>((done) => <Box its={got} done={done} />);
  if (!go && document.activeElement === document.body) goHome();  // the sign that had the keyboard was only there while it was lit
  if (go) go(); else if (viewed() || chosen() === ALL) { view(""); choose(""); }  // the next time it says what's new again
}
export function mountNews(): void {
  document.getElementById("notices")?.append(said);
  local("open_news", () => void openNews());  // its button on the left (Left.tsx)
}
