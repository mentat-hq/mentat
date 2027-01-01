// A column under the pointer, from the press on it until it is let go: the chip that hangs at the pointer, and when a press becomes a drag.
// What the places do meanwhile is Builder.tsx's.
import { calm } from "../chart/glide";

export type Spot = [x: number, y: number];
export const middle = (r: DOMRect): Spot => [r.left + r.width / 2, r.top + r.height / 2];
export const moved = ([x, y]: Spot, turn: number): string => `translate(${x}px, ${y}px) translate(-50%, -50%) rotate(${turn}deg)`;

/** Where a drag may begin. `chip`: it stands on the chart, else in the list. `turn`: how it stands there. */
export interface Source { name: string; from: HTMLElement; chip: boolean; turn: number }
/** at, tilt: where the chip is and how it stands right now. home: where it came from. */
export interface Carried { name: string; chip: boolean; e: HTMLElement; at: Spot; tilt: number; home: Spot; turn: number }

const FAR = 4, LEAVE = 120;  // pixels that make a press a drag, and the time in which the chip comes to the pointer
export function carrier(o: { root: HTMLElement; source: (on: Element) => Source | undefined; ghost: (name: string) => HTMLElement; begin: (name: string) => void; over: (x: number, y: number) => void; end: (c: Carried, drop: boolean) => void }): { on: () => boolean; cancel: () => void; stop: () => void } {
  let pressed: { s: Source; x: number; y: number; id: number } | null = null, c: Carried | null = null, to: Spot = [0, 0], wide = 0, began = 0, was = false;
  const follow = (): void => {
    if (!c) return;
    const k = calm() ? 0 : (1 - Math.min(1, Math.max(0, performance.now() - began) / LEAVE)) ** 3, [x, y] = to, [hx, hy] = c.home;
    c.at = [x + (hx - x) * k, y + (hy - y) * k]; c.tilt = c.turn * k;
    c.e.style.transform = moved(c.at, c.tilt);
  };
  const step = (): void => { follow(); if (c && performance.now() - began < LEAVE) requestAnimationFrame(step); };
  const end = (drop: boolean): void => {
    const all = c;
    if (all && pressed && o.root.hasPointerCapture(pressed.id)) o.root.releasePointerCapture(pressed.id);
    pressed = null; c = null;
    if (!all) return;
    document.body.classList.remove("cb-carry");
    setTimeout(() => { was = false; });  // the click that follows at once belongs to the drag
    o.end(all, drop);
  };
  const down = (e: PointerEvent): void => {
    const s = e.button || !e.isPrimary || c || !(e.target instanceof Element) ? undefined : o.source(e.target);
    if (s) pressed = { s, x: e.clientX, y: e.clientY, id: e.pointerId };
  };
  const move = (e: PointerEvent): void => {
    if (!pressed || e.pointerId !== pressed.id) return;
    if (!e.buttons) { end(false); return; }  // let go where nobody heard it
    if (!c) {
      if (Math.hypot(e.clientX - pressed.x, e.clientY - pressed.y) <= FAR) return;
      const { name, from, chip, turn } = pressed.s, home = middle(from.getBoundingClientRect());
      o.begin(name);
      c = { name, chip, e: o.ghost(name), at: home, tilt: turn, home, turn };
      wide = c.e.offsetWidth; began = performance.now(); was = true;
      document.body.classList.add("cb-carry");
      try { o.root.setPointerCapture(pressed.id); } catch { /* it is gone already */ }
      requestAnimationFrame(step);
    }
    to = [e.clientX + 14 + wide / 2, e.clientY - 22];  // over the pointer, so that it hides no words
    follow();
    o.over(e.clientX, e.clientY);
  };
  const up = (e: PointerEvent): void => { if (e.pointerId !== pressed?.id) return; if (c) o.over(e.clientX, e.clientY); end(true); };
  const lost = (e: PointerEvent): void => { if (e.pointerId === pressed?.id) end(false); };
  const cancel = (): void => end(false);
  const click = (e: MouseEvent): void => { if (!was) return; was = false; e.preventDefault(); e.stopImmediatePropagation(); };
  o.root.addEventListener("pointerdown", down);
  window.addEventListener("pointermove", move); window.addEventListener("pointerup", up); window.addEventListener("pointercancel", lost);
  window.addEventListener("blur", cancel); window.addEventListener("click", click, true);
  return { on: () => c !== null, cancel, stop: () => {
    c?.e.remove(); c = null; pressed = null; document.body.classList.remove("cb-carry");
    o.root.removeEventListener("pointerdown", down);
    window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); window.removeEventListener("pointercancel", lost);
    window.removeEventListener("blur", cancel); window.removeEventListener("click", click, true);
  } };
}
