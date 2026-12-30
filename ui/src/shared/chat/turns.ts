import { lessMotion } from "../dom";

// While mentat works, the live line's logo trims to </> and turns back about every 3 seconds, steps or not. Each turn is a
// short play of its own: an endless one could not start from where the pulse is, nor end at once for a question or Stop.
const FIRST_TURN = 1000, NEXT_TURN = 2500;  // ms; under 3 s, so that the clock's third tick is never a moment too early
export const WORK_TURN = 1450;  // ms; the play (1.4 s) has ended

export interface Turns { last: number }

/** Is it time for a turn? Called with every change and every second; `free`: the logo plays nothing and nobody is waited for. */
export function turnDue(t: Turns, start: number, free: boolean): boolean {
  const now = Date.now();
  if (!free || document.hidden || lessMotion()) return false;
  if (now - (t.last || start) < (t.last ? NEXT_TURN : FIRST_TURN)) return false;
  t.last = now;
  return true;
}

/** A play starts from how the running animation looks right now (panel.css). */
export function playFrom(icon: SVGElement | null): void {
  if (!icon) return;
  const now = getComputedStyle(icon);
  icon.style.setProperty("--from-o", now.opacity);
  icon.style.setProperty("--from-t", now.transform);
}
