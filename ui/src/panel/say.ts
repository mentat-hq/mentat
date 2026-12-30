import { byId } from "../shared/dom";

const line = byId("say");
/** Tells a screen reader what a person who sees the page can't miss: a card that waits, an error, a stalled run. */
export function say(text: string): void {
  line.textContent = "";  // the same words twice are news too
  setTimeout(() => { line.textContent = text; }, 50);
}
