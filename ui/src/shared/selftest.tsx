import { createSignal, flush } from "solid-js";
import { render } from "@solidjs/web";

// Draws a value, changes it, clicks it, and returns what the page showed each time. The recipe solid-loads runs it on
// every page: a script that the page's policy blocks fails without a word.
export function draws(): string {
  const [n, setN] = createSignal(1);
  const box = document.createElement("div"), shown: string[] = [];
  const stop = render(() => <button type="button" data-n={n()} onClick={() => setN((x) => x + 1)}>{n()}</button>, box);
  const button = box.querySelector("button");
  const look = () => { flush(); shown.push(`${button?.dataset.n}${box.textContent}`); };
  look();
  setN(5);
  look();
  button?.click();
  look();
  stop();
  return shown.join(); // "11,55,66"
}
