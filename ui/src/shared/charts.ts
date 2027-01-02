// A chart of an answer, as mentat keeps it with the chat (src/mentat/chartpage.py): what it shows, never its numbers.
export interface Chart { path: string; what: Readonly<Record<string, unknown>>; was?: unknown; head: string;
  /** The step of a comparison's trend, if someone chose one: the description only has the test's. "" draws the boxes alone. */
  step?: string;
  /** Made by hand in the Chart Builder: its filters keep the axes, and its p counts what was filtered out (src/mentat/chartfilter.py). */
  made?: boolean;
  long?: Long }
/** In a long table: the parameter whose readings the chart takes out of the column `value`, where `column` names it. No name: one chart for each of them. */
export interface Long { name: string; column: string; value: string }

const CHART = "M2 2v12h12M5 6h3v5H5zM6.5 3.5V6M6.5 11v1.5M12 3v2M12 10v2M10.5 5h3v5h-3z";
export const CHART_ICON = CHART;
/** A few words for its button and its tab. */
export function nameOf(c: Chart): string {
  const { split, by: step } = c.what, { long } = c;
  if (long) { const of = (v: unknown): unknown => (v === long.value ? long.name || "parameters" : v); return nameOf({ ...c, long: undefined, what: { ...c.what, y: of(c.what.y), x: of(c.what.x), ...(!long.name && { split: undefined }) } }); }
  return typeof split === "string" ? `${nameOfOne(c)}, each ${typeof step === "string" && step ? step : split}` : nameOfOne(c);
}
function nameOfOne(c: Chart): string {
  const { chart, x, y, group, within } = c.what, by = typeof group === "string" ? ` by ${group}` : "";
  if (!chart) return "New chart";
  if (chart === "control") return `${String(y)}, ${within === "range" ? "XBar/R" : within === "sd" ? "XBar/S" : "control"}`;
  if (chart === "histogram") return String(y) + (by && `, histogram${by}`);
  if (chart === "scatter") return `${String(y)}, ${String(x)}${by}`;
  if (chart === "bar" || chart === "heatmap") return `${typeof y === "string" && c.what.stat !== "count" ? y : "rows"} by ${String(x)}${typeof group === "string" ? `${chart === "bar" ? "," : " and"} ${group}` : ""}`;
  return `${String(y)}${chart === "line" ? " over time" : ""}${by}`;
}
const obj = (x: unknown): Readonly<Record<string, unknown>> | undefined => (typeof x === "object" && x && !Array.isArray(x) ? Object.fromEntries(Object.entries(x)) : undefined);
/** From a message or from before a reload. */
export function chartOf(x: unknown): Chart | undefined {
  const c = obj(x), what = obj(c?.what), long = obj(c?.long);
  return c && what && typeof c.path === "string" && c.path ? { path: c.path, what, was: c.was, head: typeof c.head === "string" ? c.head : "", ...(typeof c.step === "string" ? { step: c.step } : {}), ...(c.made === true ? { made: true } : {}), ...(long ? { long: { name: String(long.name), column: String(long.column), value: String(long.value) } } : {}) } : undefined;
}
