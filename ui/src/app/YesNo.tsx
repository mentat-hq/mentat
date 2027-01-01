// The two buttons of a question: icons with their key beside them, the words in the tip and for a screen reader.
import { Show } from "solid-js";
import { Icon } from "./dialogIcons";
import { CHORD, CHORD_NAME, isChord, Keycap } from "../shared/Keycap";
import { inSight, thisKey, typedAt } from "../shared/typing";

const WAIT = 600, SLIP = 300;  // ms with the question on screen and nothing typed; ms after which a click is meant

/** Is this key a yes to the question in `box`, which came at `since` (performance.now())? Enter is; where something is lost
    (a red yes) it takes Ctrl+Enter. A key that was meant for what stood there before (held down, or too early) is none:
    an early Enter, or the first one after words that were typed for something else, only marks a yes that isn't red. Nor does a
    key press a yes that can't be seen. On the no button, Enter is a no. Nothing behind the question gets it. */
export function keySays(e: KeyboardEvent, box: HTMLElement | undefined, since: number): boolean {
  const yes = box?.querySelector<HTMLElement>(".yn.yes"), on = document.activeElement;
  if (!yes || yes.matches(":disabled") || e.isComposing || (e.key !== "Enter" && !(e.key === " " && on === yes))) return false;
  if (on instanceof HTMLElement && on.matches(".yn:not(.yes)") && !e.repeat) return false;
  e.preventDefault();
  const red = yes.matches(".danger"), chord = isChord(e);
  if (e.repeat || e.shiftKey || e.altKey || ((e.ctrlKey || e.metaKey) && !(red && chord))) return false;
  if (!inSight(yes)) return false;
  // Words that no Enter ended yet were for the message box behind the question, or went on into it: this one ends them.
  const typed = typedAt(), { words, rest } = thisKey(e);
  if (!words && rest > WAIT && e.timeStamp - since > WAIT && e.timeStamp - typed > WAIT && (!red || chord || on === yes)) return true;
  if (!red) yes.focus();
  return false;
}

interface Answer { tip: string; icon: string; press: (e: MouseEvent) => void; word?: string; danger?: boolean; chord?: boolean; disabled?: boolean }
/** The yes: its icon, a word only where it names a thing (a folder, a count), and the key that counts. */
export const Yes = (p: Answer) => {
  const keys = () => (p.chord ? CHORD : "Enter");
  return <button class={["yn yes", { danger: p.danger === true }]} disabled={p.disabled} data-tip={`${p.tip} (${keys().replace(" ", "+")})`} aria-label={p.tip} aria-keyshortcuts={p.chord ? CHORD_NAME : "Enter"}
    onClick={(e) => p.press(e)}><Icon name={p.icon} /><Show when={p.word}><span class="yn-word">{p.word}</span></Show><Keycap keys={keys()} /></button>;
};
export const No = (p: { tip?: string; press: () => void }) => <button class="yn" data-tip={`${p.tip ?? "Cancel"} (Esc)`} aria-label={p.tip ?? "Cancel"} aria-keyshortcuts="Escape" onClick={() => p.press()}><Icon name="close" /><Keycap keys="Esc" /></button>;

export const YesNo = (p: { yes: string; no?: string; icon?: string; danger?: boolean; disabled?: boolean; answer: (yes: boolean) => void }) => {
  const since = performance.now();
  // Not the second half of a double-click on what stood there before. The keyboard answers through keySays.
  const yes = (e: MouseEvent) => { if (!e.detail || (e.detail === 1 && performance.now() - since > SLIP)) p.answer(true); };
  return <span class="yns" onKeyUp={(e) => { if (e.key === " " && e.target instanceof Element && e.target.matches(".yes")) e.preventDefault(); }}><No tip={p.no} press={() => p.answer(false)} /><Yes tip={p.yes} icon={p.icon ?? "tick"} danger={p.danger} chord={p.danger} disabled={p.disabled} press={yes} /></span>;
};
