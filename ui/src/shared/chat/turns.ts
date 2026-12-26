import { lessMotion } from "../dom";

// While mentat works, the live line's logo now and then trims to </> and turns back: on a new phase or tool, or after a
// long quiet stretch. One short play each time: an endless one would keep the page drawing, rests included, beside the model.
const FIRST_TURN = 3000, STEP_TURN = 8000, QUIET_TURN = 20000;  // ms
export const WORK_TURN = 1450;  // ms; the play (1.4 s) has ended

export interface Turns { last: number; act: string }

/** Is it time for a turn? Called with every change and every second; `free`: the logo plays nothing and nobody is waited for. */
export function turnDue(t: Turns, act: string, start: number, free: boolean): boolean {
  const now = Date.now(), changed = act !== t.act;
  t.act = act;
  if (!free || document.hidden || lessMotion()) return false;
  if (t.last ? now - t.last < (changed ? STEP_TURN : QUIET_TURN) : now - start < FIRST_TURN) return false;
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
