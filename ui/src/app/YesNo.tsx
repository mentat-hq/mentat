// The two buttons of a question: icons with their key beside them, the words in the tip and for a screen reader.
import { Icon } from "./dialogIcons";
import { Keycap, MAC } from "./Keycap";

const WAIT = 600, SLIP = 300;  // ms with the question on screen and nothing typed; ms after which a click is meant
const MOVES = new Set(["Enter", "Escape", "Tab", "ArrowLeft", "ArrowRight", "Shift", "Control", "Alt", "Meta"]);
let typed = 0;  // the last key of a text that is being typed
window.addEventListener("keydown", (e) => { if (!MOVES.has(e.key)) typed = e.timeStamp; }, true);

/** Is this key a yes to the question in `box`, which came at `since` (performance.now())? Enter is; where something is lost
    (a red yes) it takes Ctrl+Enter. A key that was meant for what stood there before (held down, or too early) is none:
    an early Enter only marks a yes that isn't red. On the no button, Enter is a no. Nothing behind the question gets it. */
export function keySays(e: KeyboardEvent, box: HTMLElement | undefined, since: number): boolean {
  const yes = box?.querySelector<HTMLElement>(".yn.yes"), on = document.activeElement;
  if (!yes || e.isComposing || (e.key !== "Enter" && !(e.key === " " && on === yes))) return false;
  if (on instanceof HTMLElement && on.matches(".yn:not(.yes)") && !e.repeat) return false;
  e.preventDefault();
  const red = yes.matches(".danger"), chord = e.ctrlKey || e.metaKey;
  if (e.repeat || e.shiftKey || e.altKey || (chord && !red)) return false;
  if (e.timeStamp - since > WAIT && e.timeStamp - typed > WAIT && (!red || chord || on === yes)) return true;
  if (!red) yes.focus();
  return false;
}

export const YesNo = (p: { yes: string; no?: string; icon?: string; danger?: boolean; answer: (yes: boolean) => void }) => {
  const since = performance.now();
  // Not the second half of a double-click on what stood there before. The keyboard answers through keySays.
  const click = (yes: boolean, e: MouseEvent) => { if (!yes || !e.detail || (e.detail === 1 && performance.now() - since > SLIP)) p.answer(yes); };
  return <span class="yns">
    <button class="yn" data-tip={`${p.no ?? "Cancel"} (Esc)`} aria-label={p.no ?? "Cancel"} aria-keyshortcuts="Escape" onClick={(e) => click(false, e)}><Icon name="close" /><Keycap keys="Esc" /></button>
    <button class={["yn yes", { danger: p.danger === true }]} data-tip={`${p.yes} (${p.danger ? (MAC ? "Cmd" : "Ctrl") + "+" : ""}Enter)`} aria-label={p.yes} aria-keyshortcuts={p.danger ? (MAC ? "Meta+Enter" : "Control+Enter") : "Enter"} onKeyUp={(e) => { if (e.key === " ") e.preventDefault(); }} onClick={(e) => click(true, e)}>
      <Icon name={p.icon ?? "tick"} /><Keycap keys={p.danger ? (MAC ? "Cmd Enter" : "Ctrl Enter") : "Enter"} /></button>
  </span>;
};
