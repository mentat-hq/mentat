/** One axis: a value's place in pixels and back, and tick marks whose labels never overlap. */
export type Tick = { v: number; label: string };
export type Axis = { at(v: number): number; from(p: number): number; ticks: Tick[] };
type Fits = (ticks: Tick[]) => boolean;

/** The next round number from `raw` on: 1, 2 or 5 and zeros. */
const nice = (raw: number) => {
  const p = 10 ** Math.floor(Math.log10(raw));
  return ([1, 2, 5, 10].find((m) => m * p >= raw * 0.999999) ?? 10) * p;
};

export function said(v: number, step: number): string {
  const a = Math.abs(v), exact = -Math.floor(Math.log10(step) + 1e-9);
  if (a < step * 1e-6) return "0";
  const digits = (n: number) => Math.min(12, Math.max(0, n));
  if (a >= 1e6 || a < 1e-4) return v.toExponential(digits(Math.floor(Math.log10(a) + 1e-9) + exact)).replace("e+", "e").replace("-", "\u2212");
  return v.toFixed(digits(exact)).replace("-", "\u2212");
}

function numbers(lo: number, hi: number, px: number, fits: Fits): Tick[] {
  for (let step = nice((hi - lo) / Math.max(2, Math.min(8, px / 45))); ; step = nice(step * 1.5)) {
    const first = Math.ceil(lo / step - 1e-9), n = Math.max(0, Math.floor((hi - first * step) / step + 1e-9) + 1);  // counted before: at 1e17 a small step gets lost
    const ticks = Array.from({ length: Math.min(n, 50) }, (_, i) => ({ v: (first + i) * step, label: said((first + i) * step, step) }));
    if (fits(ticks)) return ticks;
  }
}

const MIN = 60e3, HOUR = 60 * MIN, DAY = 24 * HOUR, MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
/** Steps of up to a week as milliseconds, from there on as months. */
const SHORT = [1e3, 5e3, 15e3, 30e3, MIN, 5 * MIN, 15 * MIN, 30 * MIN, HOUR, 3 * HOUR, 6 * HOUR, 12 * HOUR, DAY, 2 * DAY, 7 * DAY, 14 * DAY], MONTHLY = [1, 3, 6, 12, 24, 60, 120, 240, 600, 1200, 6000, 12000, 24000];
const MONDAY = 4 * DAY; // Jan 5, 1970
const two = (n: number) => String(n).padStart(2, "0");

/** A time as the file shows it: it comes in as if it were UTC, so no setting of this computer moves it. */
export function when(t: number, step: number, last?: number): string {
  const d = new Date(t), before = last === undefined ? undefined : new Date(last), year = d.getUTCFullYear(), newYear = before?.getUTCFullYear() !== year;
  if (step >= 360 * DAY) return String(year);
  if (step >= 28 * DAY) return MONTHS[d.getUTCMonth()] + (newYear ? ` ${year}` : "");
  const date = `${MONTHS[d.getUTCMonth()]} ${d.getUTCDate()}${newYear ? ` ${year}` : ""}`;
  if (step >= DAY) return date;
  const clock = `${two(d.getUTCHours())}:${two(d.getUTCMinutes())}${step < MIN ? `:${two(d.getUTCSeconds())}` : ""}`;
  return before && Math.floor(t / DAY) === Math.floor(before.getTime() / DAY) ? clock : `${date} ${clock}`;
}

function times(lo: number, hi: number, fits: Fits): Tick[] {
  const label = (at: number[], step: number) => at.map((v, i) => ({ v, label: when(v, step, at[i - 1]) }));
  for (const step of SHORT.filter((s) => (hi - lo) / s <= 12)) {
    const at: number[] = [], shift = step >= 7 * DAY ? MONDAY : 0;
    for (let t = Math.ceil((lo - shift) / step) * step + shift; t <= hi; t += step) at.push(t);
    const ticks = label(at, step);
    if (fits(ticks) && ticks.length) return ticks;
  }
  for (const months of MONTHLY.filter((m) => (hi - lo) / (m * 30 * DAY) <= 12)) {
    const at: number[] = [], first = new Date(lo), from = first.getUTCFullYear() * 12 + first.getUTCMonth();
    for (let m = Math.floor(from / months) * months; ; m += months) {
      const t = Date.UTC(Math.floor(m / 12), m % 12, 1);
      if (t > hi) break;
      if (t >= lo) at.push(t);
    }
    const ticks = label(at, months * 30 * DAY);
    if (fits(ticks)) return ticks;
  }
  return [];
}

/** `wide` measures a label along the axis; for an upright axis that is the height of a line. */
export function axis(kind: "number" | "time", lo: number, hi: number, px: number, wide: (label: string) => number): Axis {
  if (!(hi > lo)) {
    const m = kind === "time" ? DAY : Math.abs(lo) * 0.05 || 0.5;
    [lo, hi] = [lo - m, hi + m];
  }
  const at = (v: number) => ((v - lo) / (hi - lo)) * px;
  const fits: Fits = (ticks) => ticks.every((t, i) => {
    const before = ticks[i - 1];
    return !before || at(t.v) - at(before.v) >= (wide(t.label) + wide(before.label)) / 2;
  });
  return { at, from: (p) => lo + (p / px) * (hi - lo), ticks: kind === "time" ? times(lo, hi, fits) : numbers(lo, hi, px, fits) };
}
