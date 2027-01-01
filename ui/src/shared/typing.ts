// Questions come while somebody types. These say whom the keyboard is with, and whether a button can be seen.
let typed = 0, words = false;  // the last key of a text, and whether an Enter or a click came after it
let ended = -Infinity, enter = { words: false, rest: Infinity };
const types = (e: KeyboardEvent): boolean => (e.key.length === 1 ? (!e.ctrlKey && !e.metaKey) || e.getModifierState("AltGraph") : ["Backspace", "Delete", "Process", "Dead", "Unidentified"].includes(e.key))
  && !(e.key === " " && e.target instanceof Element && e.target.closest("button, [role=button]"));
window.addEventListener("keydown", (e) => {
  if (types(e)) { typed = e.timeStamp; words = true; }
  else if (e.key === "Enter" && !e.repeat && !e.shiftKey && !e.isComposing) {
    enter = { words, rest: e.timeStamp - ended };
    if (words) ended = e.timeStamp;
    words = false;
  }
}, true);
window.addEventListener("pointerdown", () => { words = false; }, true);
export const typedAt = (): number => typed;
/** The key being pressed. words: a text isn't ended yet, or this Enter ends it. rest: ms since the last Enter that ended one. */
export const thisKey = (e: KeyboardEvent): { words: boolean; rest: number } => (e.key === "Enter" ? enter : { words, rest: e.timeStamp - ended });

/** The whole button is in the window, with nothing over it: no key presses one that can't be seen. */
export function inSight(b: HTMLElement): boolean {
  const r = b.getBoundingClientRect();
  return r.width > 0 && r.top >= 0 && r.left >= 0 && r.bottom <= window.innerHeight && r.right <= window.innerWidth
    && b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2));
}
