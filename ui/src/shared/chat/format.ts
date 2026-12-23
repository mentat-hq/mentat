/** A run's time, at most 7 characters ("59m 59s", "12h 05m"), so the fixed time slots never wrap. */
export function fmtElapsed(sec: number): string {
  if (sec < 60) return sec + "s";
  if (sec < 3600) return Math.floor(sec / 60) + "m " + String(sec % 60).padStart(2, "0") + "s";
  return Math.floor(sec / 3600) + "h " + String(Math.floor(sec / 60) % 60).padStart(2, "0") + "m";
}
/** A step's time: tenths of a second below 10 s. */
export function fmtDur(ms: number): string {
  const s = ms / 1000;
  return s < 10 ? s.toFixed(1) + "s" : fmtElapsed(Math.round(s));
}
