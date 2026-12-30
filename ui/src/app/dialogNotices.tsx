// The notices: small lines at the bottom right, or on top where they would cover the message box. An info goes by itself
// after 4 seconds of being seen, a warning, an error and what still works stay.
import { createSignal, flush, For, Show } from "solid-js";
import type { Notice } from "./Dialogs";
import { Icon } from "./dialogIcons";
import { post } from "./host";

type Line = Notice & { notice: string };
const STAY = 4000, MOST = 4;
const [lines, setLines] = createSignal<Line[]>([]), [high, setHigh] = createSignal(false);
const timers = new Map<string, number>();
let root: HTMLElement | undefined, held = false, ids = 0;

const goes = (n: Notice): boolean => (n.level ?? "info") === "info" && n.percent === undefined && !n.act && !n.link;
function drop(id: string): void {
  clearTimeout(timers.get(id));
  timers.delete(id);
  setLines((all) => all.filter((n) => n.notice !== id));
  flush();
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
/** On top where a message box stands in the corner. */
function place(): void {
  if (!root) return;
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
export const Notices = () =>
  <div class={["dn", { high: high() }]} ref={(el) => { root = el; }} aria-live="polite" onPointerEnter={() => { held = true; }} onPointerLeave={() => { held = false; }}>
    <For each={lines().slice(-MOST)} keyed={(n) => n.notice}>{(n) => <div class={["dn-line", n().level ?? "info"]} role={n().level === "error" ? "alert" : undefined}>
      <Icon name={n().sign ?? n().level ?? "info"} /><span class="dn-text">{n().text}</span>
      <Show when={typeof n().percent === "number"}><span class="dn-pct">{Math.round(n().percent ?? 0)}%</span></Show>
      <Show when={n().link}>{(l) => <button class="dl-ib" data-tip={l().tip} aria-label={l().tip} onClick={() => { const { to, press } = l(); if (to) window.mentatLink?.(to); press?.(); }}><Icon name={l().to ? "out" : "gift"} /></button>}</Show>
      <Show when={n().act}>{(a) => <button class={["dl-btn main", { only: Boolean(a().icon) }]} data-tip={a().icon && a().label} aria-label={a().icon && a().label} onClick={() => { a().press(); if (!a().stays) drop(n().notice); }}>
        <Show when={a().icon} fallback={a().label}>{(i) => <Icon name={i()} />}</Show></button>}</Show>
      <Show when={n().stop}><button class="dl-ib" data-tip="Stop" aria-label="Stop" onClick={() => post({ type: "notice_stop", notice: n().notice })}><Icon name="stop" /></button></Show>
      <button class="dl-ib" data-tip="Close" aria-label="Close" onClick={() => close(n())}><Icon name="close" /></button>
      <Show when={n().percent !== undefined}><Bar at={n().percent ?? null} /></Show>
    </div>}</For>
  </div>;
window.addEventListener("resize", () => { if (lines().length) place(); });
