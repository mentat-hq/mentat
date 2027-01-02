// A heatmap out of what src/mentat/erg/heat.py worked out: a cell for each pair, its number where there is room, and what "All" have at the edges.
import { add, cut, TOP } from "./paint";
import type { Painted, Rect, Tip } from "./paint";
import type { Sheet } from "./glide";

/** n: how many, v: the number, null for a count. color: from -1 to 1, null for none. */
type Cell = readonly [n: number, v: number | null, color: number | null];
/** two: the colors go both ways from the middle. plain: what has none. */
export interface Key { two: boolean; low: string; high: string; plain: string }
/** cells: each by its column and row. side: one a row, foot: one a column. heads: how the columns are called. */
export interface Heat { what: string; x: string; group: string; across: readonly string[]; down: readonly string[]; heads: readonly string[]; per: string; digits: number; key: Key;
  cells: readonly (readonly [x: number, y: number, ...cell: Cell])[]; side: readonly (readonly [y: number, ...cell: Cell])[]; foot: readonly (readonly [x: number, ...cell: Cell])[] }

const LETTER = 6.4, LONG = 16, LINE = 12, SIDE = 12, CROWD = 600;
const wide = (names: readonly string[]): number => Math.max(0, ...names.map((n) => cut(n, LONG * LETTER).length)) * LETTER;
/** The room for the names of the rows, and for the one of their column at the far left. */
export const named = (p: Heat): number => 36 + wide(p.down);

export function heat(on: Sheet, p: Heat): Painted {
  const count = p.cells.every((c) => c[3] === null), says = (n: number, v: number | null): string => (v === null ? n.toLocaleString("en") : v.toLocaleString("en", { minimumFractionDigits: p.digits, maximumFractionDigits: p.digits })).replace("-", "\u2212");
  const left = named(p), rim = on.w > 420 && p.side.length > 0, across = Math.max(1, p.across.length), down = Math.max(1, p.down.length);
  const longest = Math.max(0, ...p.cells.map((c) => says(c[2], c[3]).length)) * 6.6, sides = Math.max(44, ...p.side.map((c) => says(c[1], c[2]).length * 6.6 + 12)), right = rim ? sides + SIDE : 4;
  const w = Math.max(1, on.w - left - right), slot = w / across, lying = wide(p.heads) + 8 <= slot, names = lying ? 22 : Math.min(wide(p.heads) + 10, on.h * 0.3), top = on.y + TOP + (rim ? 16 : 0);
  const room = on.h - (top - on.y) - names - 22, low = rim && p.foot.length > 0 && room > 180 ? Math.min(26, room / (down + 1)) : 0, h = Math.max(1, room - (low ? low + SIDE : 0)), high = h / down;
  const plot: Rect = { x: on.x + left, y: top, w, h }, gap = Math.min(2, slot * 0.1, high * 0.1), numbers = longest + 8 <= slot && high >= 15, skip = Math.max(1, Math.ceil(LINE / high)), every = lying ? 1 : Math.max(1, Math.ceil(LINE / slot)), crowd = p.cells.length > CROWD;
  const cell = (name: string, at: Rect, n: number, v: number | null, color: number | null, says_ = true): void => {
    if (color !== null) on.put(`cell:${name}`, "rect", { x: at.x + gap / 2, y: at.y + gap / 2, width: Math.max(0.5, at.w - gap), height: Math.max(0.5, at.h - gap), rx: Math.min(3, at.w / 6, at.h / 6), class: color < 0 || !p.key.two ? "cell low" : "cell high", style: `--t: ${Math.abs(color).toFixed(3)}`, "data-name": name }, "", { crowd });
    if (says_) on.put(`cellsays:${name}`, "text", { x: at.x + at.w / 2, y: at.y + at.h / 2 + 4, class: color === null ? "tick" : "in", "text-anchor": "middle" }, says(n, v), { crowd });
  };
  const places = new Map<string, readonly [Rect, string, Cell]>(), keep = (i: number, j: number, r: Rect, head: string, c: Cell): void => { places.set(`${i}:${j}`, [r, head, c]); };
  const called = (i: number): string => p.heads[i] ?? "", row = (j: number): string => p.down[j] ?? "";
  for (const [i, j, ...c] of p.cells) { const r = { x: plot.x + i * slot, y: plot.y + j * high, w: slot, h: high }; cell(`${p.across[i] ?? ""}|${row(j)}`, r, c[0], c[1], c[2], numbers); keep(i, j, r, `${row(j)}, ${called(i)}`, c); }
  const edge = plot.x + w + SIDE, under = plot.y + h + SIDE;
  if (rim) {
    on.put("all:side", "text", { x: edge + sides / 2, y: plot.y - 7, class: "tick on", "text-anchor": "middle" }, "All");
    for (const [j, ...c] of p.side) { const r = { x: edge, y: plot.y + j * high, w: sides, h: high }; cell(`|${row(j)}`, r, c[0], c[1], c[2], high >= 11 || j % skip === 0); keep(across, j, r, `${row(j)}, all`, c); }
  }
  if (low) {
    on.put("all:foot", "text", { x: plot.x - 10, y: under + low / 2 + 4, class: "tick on", "text-anchor": "end" }, "All");
    for (const [i, ...c] of p.foot) { const r = { x: plot.x + i * slot, y: under, w: slot, h: low }; cell(`${p.across[i] ?? ""}|`, r, c[0], c[1], c[2], says(c[0], c[1]).length * 6.6 + 8 <= slot && low >= 15); keep(i, down, r, `All, ${called(i)}`, c); }
  }
  p.down.forEach((n, j) => { if (j % skip === 0) on.put(`tick:${p.group}:${n}`, "text", { x: plot.x - 10, y: plot.y + (j + 0.5) * high + 4, class: "tick", "text-anchor": "end" }, cut(n, LONG * LETTER)); });
  const foot = plot.y + h + (low ? low + SIDE : 0);
  p.heads.forEach((n, i) => {
    if (i % every) return;
    const x = plot.x + (i + 0.5) * slot, name = cut(n, lying ? LONG * LETTER : names - 8);
    on.put(`under:${p.x}:${p.across[i] ?? ""}`, "text", lying ? { x, y: foot + 16, class: "tick", "text-anchor": "middle" } : { x: 0, y: 0, class: "tick", "text-anchor": "end", transform: `translate(${x + 4} ${foot + 6}) rotate(-90)` }, name);
  });
  on.put("name:x", "text", { x: plot.x + w / 2, y: on.y + on.h - 8, class: "name", "text-anchor": "middle" }, cut(p.x, w));
  on.put("name:y", "text", { x: 0, y: 0, class: "name", "text-anchor": "middle", transform: `translate(${on.x + 11} ${plot.y + h / 2}) rotate(-90)` }, cut(p.group, h));
  const totals = new Map(p.side.map(([j, n]) => [j, n])), cross = on.over;
  const at = (px: number, py: number): Tip | null => {
    cross.replaceChildren();
    const i = px >= edge && rim ? across : Math.floor((px - plot.x) / slot), j = py >= under && low ? down : Math.floor((py - plot.y) / high), hit = places.get(`${i}:${j}`);
    if (!hit || px < plot.x || py < plot.y) return null;
    const [r, head, [n, v]] = hit, of = totals.get(j);
    if (px > r.x + r.w || py > r.y + r.h) return null;
    add(cross, "rect", { x: r.x + gap / 2, y: r.y + gap / 2, width: Math.max(1, r.w - gap), height: Math.max(1, r.h - gap), rx: 3, class: "ring" });
    return { x: r.x + r.w / 2, y: Math.min(r.y + 8, plot.y + h - 60), head, rows: [...(v === null ? [] : [{ name: p.what, tone: "", says: says(n, v) }]), { name: count ? "rows" : "readings", tone: "", says: n.toLocaleString("en") }, ...(count && of && i < across ? [{ name: "of its row", tone: "", says: `${((100 * n) / of).toFixed(1)}%` }] : [])] };
  };
  return { rects: { y: { x: on.x, y: plot.y, w: left, h }, x: { x: plot.x, y: foot, w, h: on.y + on.h - foot }, plot }, at };
}
