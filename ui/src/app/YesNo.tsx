// The two buttons of a question: icons with their key beside them, the words for a pointer and a screen reader.
import { Icon } from "./dialogIcons";

const WAIT = 600;  // ms without a key, and with the question on screen, before Enter is an answer to it
let before = 0, last = 0;  // the last two keys
window.addEventListener("keydown", (e) => { before = last; last = e.timeStamp; }, true);

/** Is this Enter an answer to a question that came at `since` (performance.now())? Not one that was meant for what stood
    there before: held down, right after another key, or right after the question came. */
export const saysYes = (e: KeyboardEvent, since: number): boolean =>
  e.key === "Enter" && !e.repeat && !e.isComposing && !(e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) && e.timeStamp - since > WAIT && e.timeStamp - before > WAIT;

export const YesNo = (p: { yes: string; no?: string; icon?: string; danger?: boolean; answer: (yes: boolean, e: MouseEvent) => void }) => <>
  <button class="yn" data-tip={p.no ?? "Cancel"} aria-label={p.no ?? "Cancel"} aria-keyshortcuts="Escape" onClick={(e) => p.answer(false, e)}><Icon name="close" /><kbd>Esc</kbd></button>
  <button class={["yn yes", { danger: p.danger === true }]} data-tip={p.yes} aria-label={p.yes} aria-keyshortcuts="Enter" onClick={(e) => p.answer(true, e)}><Icon name={p.icon ?? "tick"} /><kbd>Enter</kbd></button>
</>;
