// What a data table (DataTable.tsx) works out: how wide its columns are, which are in view, which cells to read next, and how a cell is written.
import { inside } from "./building";

/** empty: cells without a value. */
export interface Head { name: string; kind: "number" | "time" | "words"; low: string; high: string; different: number; empty: number; listed: boolean; no: Record<string, never>; first: readonly never[] }
export const ROW = 25, HEAD = 46, EDGE = 12;  // px (table.css). EDGE: behind the last row and column, for the bars
export const ROWS = 500, COLS = 24;  // of a block, which is read at once
/** px: browsers draw no box higher than some 16 to 33 million. A longer table goes by faster than its box: see scrolled() and drawnTop(). */
export const MOST = 8_000_000;
const LETTER = 7.2, SMALL = 6.3, PAD = 20, SIGN = 18, LEAST = 64, WIDEST = 260, NARROW = 12;

export const gaps = (c: Pick<Head, "empty">, rows: number): string => { const p = rows ? (100 * c.empty) / rows : 0; return !p || c.empty === rows ? "" : `${p < 1 ? "<1" : p > 99 ? ">99" : Math.round(p)}% empty`; };

/** wides: px of each column. at: where each begins behind the first, which stays in sight. */
export interface Spots { wides: readonly number[]; at: readonly number[]; wide: number; stay: number; head: number }
/** across: px of the view, of which the first column takes no more than a third. */
export function lay(heads: readonly Head[], rows: number, across: number): Spots {
  const wides = heads.map((c, i) => {
    const cell = Math.max(c.low.length, c.high.length, c.kind === "time" ? 10 : NARROW * Number(c.kind === "words" && !c.listed)), under = inside(c).length + (gaps(c, rows) ? gaps(c, rows).length + 2 : 0);
    return Math.round(Math.min(i || !across ? WIDEST : Math.min(WIDEST, Math.max(LEAST, across / 3)), Math.max(LEAST, PAD + SIGN + c.name.length * LETTER, PAD + cell * LETTER, PAD + under * SMALL)));
  });
  const number = Math.max(52, 20 + rows.toLocaleString("en").length * LETTER), at = [0, 0];
  wides.slice(1).forEach((w, i) => at.push((at[i + 1] ?? 0) + w));
  const stay = Math.round(number) + (wides[0] ?? 0);
  return { wides, at, wide: stay + (at.at(-1) ?? 0) + EDGE, stay, head: HEAD };
}
/** The columns behind the first that are in view, and one beyond each side: from, to. */
export function edges(s: Spots, x: number, wide: number): [number, number] {
  const n = s.wides.length, first = s.at.findIndex((a, i) => i > 0 && i < n && a + (s.wides[i] ?? 0) > x), after = s.at.findIndex((a, i) => i > 0 && i < n && a > x + wide - s.stay);
  return first < 0 ? [Math.max(1, n), n] : [Math.max(1, first - 1), Math.min(n, (after < 0 ? n : after) + 1)];
}

export const heightOf = (rows: number): number => Math.min(MOST, rows * ROW);
/** Where the table is after its box went by `by` px. `box`: the box is as high as the table, so its own place counts. */
export const scrolled = (y: number, by: number, end: number, box?: number): number => Math.min(end, Math.max(0, box ?? y + by));
/** Where the box stands for a place in a table that is longer than it: with room to go on both ways, and at its own end only where the table ends. */
export function drawnTop(y: number, end: number, box: number): number {
  if (end <= box) return y;
  const room = box / 4;
  return y <= room ? y : end - y <= room ? box - (end - y) : room + ((y - room) / (end - 2 * room)) * (box - 2 * room);
}
/** The bar beside it, px: the thumb's place and length, and how far it can go. null: all of it is in view. */
export function thumb(at: number, all: number, view: number): { at: number; long: number; way: number } | null {
  if (view <= 0 || all <= view + 1) return null;
  const long = Math.max(40, (view * view) / all), way = view - long;
  return { at: (way * Math.min(at, all - view)) / (all - view), long, way };
}

/** Cells as text, null without a value. void: what the file has in one that counts as empty, by "row,column" in this block. */
export interface Block { from: number; col: number; rows: readonly (readonly (string | null)[])[]; void: ReadonlyMap<string, string> }
export interface Want { key: string; from: number; to: number; columns: number[] }
export const blockOf = (row: number, col: number): string => `${Math.floor(row / ROWS)},${Math.floor(col / COLS)}`;
/** The block to read next, null when all that is in view is here. The first column is always in view. */
export function wanted(have: ReadonlyMap<string, Block>, first: number, last: number, from: number, to: number, of: { rows: number; columns: readonly Head[] }): Want | null {
  const cols = [0];
  for (let c = Math.floor(from / COLS); c * COLS < to; c++) if (!cols.includes(c)) cols.push(c);
  for (let r = Math.floor(first / ROWS); r * ROWS < last; r++) for (const c of cols) {
    const key = `${r},${c}`;
    if (!have.has(key)) return { key, from: r * ROWS, to: Math.min(of.rows, (r + 1) * ROWS), columns: of.columns.flatMap((_, i) => (Math.floor(i / COLS) === c ? [i] : [])) };
  }
  return null;
}
export const fetched = (want: Want, rows: readonly (readonly (string | null)[])[], lost: readonly [number, number, string][]): Block => ({ from: want.from, col: want.columns[0] ?? 0, rows, void: new Map(lost.map(([i, k, text]) => [`${i},${k}`, text])) });

/** How a column's cells are written: the places behind the point, or the letters of a time. */
export type Look = number;
const places = (v: string): number => { const t = plain(v); return /e/i.test(t) ? 0 : t.split(".")[1]?.length ?? 0; };
/** Without what a float can't hold: 0.30000000000000004 is 0.3. What has more digits than one, and whole numbers, stay as they are. */
const plain = (v: string): string => {
  if (/^-?\d+$/.test(v) || v.replace(/e.*|^[-0.]+|\D/gi, "").length > 17) return v;
  const all = String(Number(v)), short = String(Number(Number(v).toPrecision(15)));
  return short.length < all.length - 3 ? short : all;
};
export function looks(b: Block, heads: readonly Head[]): [number, Look][] {
  return (b.rows[0] ?? []).flatMap((_, k): [number, Look][] => {
    const col = b.col + k, kind = heads[col]?.kind, some = b.rows.flatMap((r) => r[k] ?? []);
    if (!some.length || kind === "words") return [];
    return [[col, kind === "number" ? Math.min(6, Math.max(...some.map(places))) : some.every((v) => v.length <= 10 || v.endsWith(" 00:00:00")) ? 10 : some.every((v) => v.length <= 16 || v.slice(16) === ":00") ? 16 : 19]];
  });
}
export function shownAs(v: string | null, c: Pick<Head, "kind">, look: Look | undefined): string {
  if (v === null) return "";
  if (c.kind === "number") {
    const t = plain(v), has = places(v);
    return (t === "NaN" ? v : look !== undefined && look > has && !/e/i.test(t) ? t + (has ? "" : ".") + "0".repeat(look - has) : t).replace("-", "\u2212");
  }
  return c.kind === "time" && look !== undefined && (v.slice(look).replace(/[ :0]/g, "") === "") ? v.slice(0, look) : v;
}
