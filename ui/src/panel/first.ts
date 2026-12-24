import { input, setInput, syncSendState } from "./views/Composer";

// What `mentat demo` left for this folder (src/mentat/demo.py), typed into the empty box of a new chat until a message is
// sent. It is never sent by itself and never replaces typed words. The page comes with it in the box (panel.html).
let first = "";

export function setFirst(text: string): void { first = text; }
export function offerFirst(): void { if (first && !input.value) setInput(first); }
/** An old chat was opened: the message is for a new one. */
export function dropFirst(): void { if (first && input.value === first) setInput(""); }
/** Enter is all that is left to do. Never takes the focus from something else. */
export function focusFirst(): void {
  if (!first || input.value !== first || document.activeElement !== document.body) return;
  input.setSelectionRange(first.length, first.length);
  input.focus({ preventScroll: true });
}
export function mountFirst(): void {
  first = input.value;
  syncSendState();
  // A hidden box can't take the focus, and VS Code hides the page while it loads: again once it is drawn or focused.
  requestAnimationFrame(focusFirst);
  window.addEventListener("focus", focusFirst);
}
