// The notices: small lines at the bottom right, or on top where they would cover the message box. An info goes by itself
// after 4 seconds of being seen, a warning, an error and what still works stay.
import { createSignal, flush, For, Show } from "solid-js";
import type { Notice } from "./Dialogs";
import { Icon } from "./dialogIcons";
import { post } from "./host";
import { Strip } from "../shared/gilb";
import { SPARKLES } from "../settings/icons";

type Line = Notice & { notice: string };
const STAY = 4000, MOST = 4;
const [lines, setLines] = createSignal<Line[]>([]), [high, setHigh] = createSignal(false);
const timers = new Map<string, number>();
let root: HTMLElement | undefined, held = false, ids = 0;

const goes = (n: Notice): boolean => (n.level ?? "info") === "info" && n.percent === undefined && !n.act && !n.link && !n.news;
function drop(id: string): void {
  clearTimeout(timers.get(id));
  timers.delete(id);
  setLines((all) => all.filter((n) => n.notice !== id));
  flush();
}
/** What's new was used from its line: the line is only a small sign from then on, which covers next to nothing. false: there is no such line. */
export function tried(): boolean {
  if (!lines().some((n) => n.news)) return false;
  setLines((all) => all.map((n) => (n.news ? { ...n, news: { ...n.news, tried: true } } : n)));
  flush();
  place();
  return true;
}
const close = (n: Line): void => { n.closed?.(); drop(n.notice); };
/** Not while the page is hidden or the mouse is on it: then the 4 seconds start again. */
function wait(id: string): void {
  clearTimeout(timers.get(id));
  timers.set(id, window.setTimeout(() => {
    if (document.hidden) document.addEventListener("visibilitychange", () => { if (timers.has(id)) wait(id); }, { once: true });
    else if (held) wait(id);
    else drop(id);
  }, STAY));
}
const page = document.body.classList;
/** On top where a message box stands in the corner, unless something lies over that. */
function place(): void {
  if (!root) return;
  if (page.contains("set-open") || (innerWidth < 600 && page.contains("side-open"))) { setHigh(false); flush(); return; }
  const wide = Math.min(340, innerWidth - 24), left = innerWidth - 12 - wide, up = innerHeight - 20 - Math.max(root.offsetHeight, 44);
  setHigh([...document.querySelectorAll(".composer-card, .mode-strip, .model-line")].some((el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.right > left && r.bottom > up; }));
  flush();
}
export function notice(n: Notice): void {
  const id = n.notice || "n" + ++ids;
  if (n.gone) { drop(id); return; }
  const line: Line = { ...n, notice: id };
  setLines((all) => (all.some((x) => x.notice === id) ? all.map((x) => (x.notice === id ? line : x)) : [...all, line]));
  flush();
  place();
  clearTimeout(timers.get(id));
  if (goes(n)) wait(id);
}

const Bar = (p: { at: number | null }) => <span class={["dn-bar", { unknown: p.at === null }]} role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow={p.at ?? undefined}><i style={{ width: (p.at ?? 30) + "%" }} /></span>;
/** What's new, as one button. A light runs round its sparkles, one after the other, three times or until it is used or the mouse or the keyboard is on it. */
const News = (p: { text: string; its: NonNullable<Notice["news"]> }) => {
  const [calm, setCalm] = createSignal(document.hidden);
  if (document.hidden) document.addEventListener("visibilitychange", () => { setCalm(false); flush(); }, { once: true });
  const stop = (): void => { setCalm(true); flush(); };
  const tip = (): string => (p.its.tried ? "Back to What's new" : "What's new");
  return <button class="dn-news" data-tip={tip()} aria-label={p.its.tried ? tip() : tip() + ": " + p.text} onPointerEnter={stop} onFocus={stop} onClick={() => p.its.press()}>
    <span class="dn-sign"><Icon name="news" /><Show when={!calm() && !p.its.tried}><svg class="dn-shine" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" onAnimationEnd={(e) => { if (e.animationName === "dn-swell" && e.target === e.currentTarget.lastElementChild) stop(); }}>
      <For each={SPARKLES}>{(d) => <><path class="dn-lit" d={d} pathLength="100" /><path class="dn-full" d={d} /></>}</For></svg></Show></span>
    <Show when={!p.its.tried}><span class="dn-text">{p.text}</span></Show></button>;
};
/** Gilb looks over the notice's edge, comes up a bit more and stays. A click is one on the notice. */
const Peek = (p: { press: () => void }) => <div class="gilb fits" data-mood="peek" aria-hidden="true"><i data-tip="Gilb has news" onClick={() => p.press()}><b><Strip mood="peek" /></b></i></div>;
/** The newest, and always What's new. */
const shown = (): Line[] => lines().filter((n, i, all) => n.news || i >= all.length - MOST);
export const Notices = () =>
  <div class={["dn", { high: high() }]} ref={(el) => { root = el; }} aria-live="polite" onPointerEnter={() => { held = true; }} onPointerLeave={() => { held = false; }}>
    <For each={shown()} keyed={(n) => n.notice}>{(n, i) => <><Show when={i() === 0 && n().news?.tried === false && n().news}>{(its) => <Peek press={() => its().press()} />}</Show><div class={["dn-line", n().level ?? "info", { tried: n().news?.tried }]} role={n().level === "error" ? "alert" : undefined}>
      <Show when={n().news} fallback={<><Icon name={n().level ?? "info"} /><span class="dn-text">{n().text}</span></>}>{(its) => <News text={n().text} its={its()} />}</Show>
      <Show when={typeof n().percent === "number"}><span class="dn-pct">{Math.round(n().percent ?? 0)}%</span></Show>
      <Show when={n().link}>{(l) => <button class="dl-ib" data-tip={l().tip} aria-label={l().tip} onClick={() => l().press()}><Icon name="news" /></button>}</Show>
      <Show when={n().act}>{(a) => <button class={["dl-btn main", { only: Boolean(a().icon) }]} data-tip={a().icon && a().label} aria-label={a().icon && a().label} onClick={() => { a().press(); if (!a().stays) drop(n().notice); }}>
        <Show when={a().icon} fallback={a().label}>{(i) => <Icon name={i()} />}</Show></button>}</Show>
      <Show when={n().stop}><button class="dl-ib" data-tip="Stop" aria-label="Stop" onClick={() => post({ type: "notice_stop", notice: n().notice })}><Icon name="stop" /></button></Show>
      <button class="dl-ib" data-tip="Close" aria-label="Close" onClick={() => close(n())}><Icon name="close" /></button>
      <Show when={n().percent !== undefined}><Bar at={n().percent ?? null} /></Show>
    </div></>}</For>
  </div>;
// The message box moves with the first message, the column beside the chat and Settings, not only with the window.
let asked = 0;
const again = (): void => { if (lines().length) asked ||= requestAnimationFrame(() => { asked = 0; place(); }); };
window.addEventListener("resize", again);
new MutationObserver(again).observe(document.body, { attributes: true, attributeFilter: ["class"] });
export function watchChat(): void { const log = document.getElementById("log"); if (log) new ResizeObserver(again).observe(log); }
