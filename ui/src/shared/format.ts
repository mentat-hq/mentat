/** At most 7 characters ("59m 59s", "12h 05m"), so the fixed time slots never wrap. */
export function fmtElapsed(sec: number): string {
  if (sec < 60) return sec + "s";
  if (sec < 3600) return Math.floor(sec / 60) + "m " + String(sec % 60).padStart(2, "0") + "s";
  return Math.floor(sec / 3600) + "h " + String(Math.floor(sec / 60) % 60).padStart(2, "0") + "m";
}
/** The time of day under a finished answer: "3:42 PM". */
export const clock = (at: number): string => new Date(at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
/** How long ago or how long so far, in at most 5 characters: "4s", "12m", "1h05", "2d". */
export function shortDur(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return s < 60 ? s + "s" : s < 3600 ? Math.floor(s / 60) + "m" : s >= 86400 ? Math.floor(s / 86400) + "d" : Math.floor(s / 3600) + "h" + String(Math.floor(s % 3600 / 60)).padStart(2, "0");
}
/** A step's time: tenths of a second below 10 s. */
export function fmtDur(ms: number): string {
  const s = ms / 1000;
  return s < 10 ? s.toFixed(1) + "s" : fmtElapsed(Math.round(s));
}

export function firstLine(t: string | undefined): string {
  return ((t || "").split("\n").map((x) => x.trim()).find(Boolean) || "").slice(0, 120);
}

/** What was asked, as a job's title. */
export function shortTitle(text: string): string {
  let t = firstLine(text).replace(/^\/\S+\s*/, "") || "Work on the request";
  if (t.length > 60) t = t.slice(0, 60).replace(/\s+\S*$/, "") + "…";
  return t.charAt(0).toUpperCase() + t.slice(1);
}

/** Command output for the worker's tail: colour codes and control characters go. A lone \r stays, so the tail shows a
 *  progress bar's last state instead of every state glued together (issue 307). */
export function cleanOut(t: string | undefined): string {
  return (t || "").replace(/\x1b\[[0-9;?]*[A-Za-z]/g, "").replace(/\r\n/g, "\n").replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g, "");
}
