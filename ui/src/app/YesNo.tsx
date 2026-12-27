// The two buttons of a question: icons with their key beside them, the words for a pointer and a screen reader.
import { Icon } from "./dialogIcons";

const WAIT = 600, SLIP = 300;  // ms with the question on screen and nothing typed; ms after which a click or a second Enter is meant
const MOVES = new Set(["Enter", "Escape", "Tab", "ArrowLeft", "ArrowRight", "Shift", "Control", "Alt", "Meta"]);
let typed = 0;  // the last key of a text that is being typed
window.addEventListener("keydown", (e) => { if (!MOVES.has(e.key)) typed = e.timeStamp; }, true);

/** What an Enter means for the question in `box`, which came at `since` (performance.now()). True: yes.
    An Enter that was meant for what stood there before (held down, or too early) only marks the yes button.
    A red yes takes two: the first marks it. On the no button, Enter is a no. Nothing behind the question gets the key. */
export function enterSays(e: KeyboardEvent, box: HTMLElement | undefined, since: number): boolean {
  const yes = box?.querySelector<HTMLElement>(".yn.yes"), on = document.activeElement;
  if (e.key !== "Enter" || !yes || e.isComposing) return false;
  if (on instanceof HTMLElement && on.matches(".yn:not(.yes)") && !e.repeat) return false;
  e.preventDefault();
  if (e.repeat || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return false;
  const ready = e.timeStamp - since > WAIT && e.timeStamp - typed > WAIT;
  const marked = Number(yes.dataset.marked ?? NaN), again = on === yes && e.timeStamp - (marked || 0) > SLIP;
  if (ready && (yes.matches(".danger") ? again : true)) return true;
  if (on !== yes) { yes.dataset.marked = String(e.timeStamp); yes.focus({ focusVisible: true } as FocusOptions); }
  return false;
}

export const YesNo = (p: { yes: string; no?: string; icon?: string; danger?: boolean; answer: (yes: boolean) => void }) => {
  const since = performance.now();
  // Not the second half of a double-click on what stood there before.
  const click = (yes: boolean, e: MouseEvent) => { if (!yes || !e.detail || (e.detail === 1 && performance.now() - since > SLIP)) p.answer(yes); };
  return <>
    <button class="yn" data-tip={p.no ?? "Cancel"} aria-label={p.no ?? "Cancel"} aria-keyshortcuts="Escape" onClick={(e) => click(false, e)}><Icon name="close" /><kbd>Esc</kbd></button>
    <button class={["yn yes", { danger: p.danger === true }]} data-tip={p.yes} aria-label={p.yes} aria-keyshortcuts="Enter" onClick={(e) => click(true, e)}><Icon name={p.icon ?? "tick"} /><kbd>Enter</kbd></button>
  </>;
};
