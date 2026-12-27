// A key as it is printed on a keyboard: a drawn Enter and Shift, the word for Ctrl, Esc, Alt and Tab, one capital for a letter.
import { For } from "solid-js";

export const MAC = navigator.platform.startsWith("Mac");
const DRAWN: Record<string, string> = {
  Enter: '<path d="M12.6 4v2.6a2 2 0 0 1-2 2H4"/><path d="M6.4 6C5.8 7.4 5 8.2 3.6 8.6 5 9 5.8 9.8 6.4 11.2"/>',
  Shift: '<path d="M8 3 3.4 8h2.4v4.4h4.4V8h2.4z"/>',
};
/** keys: "Ctrl Enter", each with a cap of its own. A name for a screen reader stands on the button (aria-keyshortcuts). */
export const Keycap = (p: { keys: string }) => <span class="keys" aria-hidden="true"><For each={p.keys.split(" ")} keyed={false}>{(k) => k() in DRAWN
  ? <kbd><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" innerHTML={DRAWN[k()]} /></kbd>
  : <kbd class={{ word: k().length > 1 }}>{k()}</kbd>}</For></span>;
