// A key as it is printed on a keyboard: a drawn Enter and Shift, the word for Ctrl, Esc, Alt and Tab, one capital for a letter.
import { For } from "solid-js";
import { ENTER } from "./chat/icons";

export const MAC = navigator.platform.startsWith("Mac");
/** Ctrl+Enter, Cmd+Enter on a Mac: how the page shows it, how a screen reader is told, and whether this key is it. */
export const CHORD = MAC ? "Cmd Enter" : "Ctrl Enter", CHORD_NAME = MAC ? "Meta+Enter" : "Control+Enter";
export const isChord = (e: KeyboardEvent): boolean => e.key === "Enter" && !e.shiftKey && !e.altKey && !e.isComposing && (MAC ? e.metaKey && !e.ctrlKey : e.ctrlKey && !e.metaKey);
const DRAWN: Record<string, string> = {
  Enter: `<path d="${ENTER}"/>`,
  Shift: '<path d="M8 3 3.4 8h2.4v4.4h4.4V8h2.4z"/>',
};
/** keys: "Ctrl Enter", all in one inset. Their name for a screen reader stands on the button (aria-keyshortcuts). */
export const Keycap = (p: { keys: string }) => <kbd class="keys" aria-hidden="true"><For each={p.keys.split(" ")} keyed={false}>{(k) => <>{k() in DRAWN
  ? <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" innerHTML={DRAWN[k()]} /> : <span>{k()}</span>}</>}</For></kbd>;
