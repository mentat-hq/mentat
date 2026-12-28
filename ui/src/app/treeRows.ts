// The rows of the file tree, from the project's paths. No page in here: only what to show, in which order.
import type { Change } from "../shared/filediff";

export type State = Change["state"];
export interface TreeRow {
  path: string;  // of a folder: the last one of its row
  name: string;  // of folders that hold only one folder: all of them, a/b/c
  depth: number;
  parent: number;  // its folder's place among the rows, -1 at the top
  folder: boolean; open: boolean;
}
interface Folder { path: string; folders: Map<string, Folder>; files: string[] }

const order = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });
/** As people count, with .names last. */
const byName = (a: string, b: string): number => Number(a.startsWith(".")) - Number(b.startsWith(".")) || order.compare(a, b) || (a < b ? -1 : 1);
const nameOf = (path: string): string => path.slice(path.lastIndexOf("/") + 1);

function folders(paths: Iterable<string>): Folder {
  const top: Folder = { path: "", folders: new Map(), files: [] }, known = new Map([["", top]]);
  const at = (path: string): Folder => {
    const have = known.get(path);
    if (have) return have;
    const cut = path.lastIndexOf("/"), it: Folder = { path, folders: new Map(), files: [] };
    at(path.slice(0, Math.max(0, cut))).folders.set(path.slice(cut + 1), it);
    known.set(path, it);
    return it;
  };
  for (const p of paths) at(p.slice(0, Math.max(0, p.lastIndexOf("/")))).files.push(p);
  return top;
}

/** open: says whether a folder shows what is in it. */
export function treeRows(paths: Iterable<string>, open: (path: string) => boolean): TreeRow[] {
  const rows: TreeRow[] = [];
  const add = (f: Folder, depth: number, parent: number): void => {
    for (const [first, its] of [...f.folders].sort(([a], [b]) => byName(a, b))) {
      let at = its, name = first, one = [...at.folders];
      while (!at.files.length && one.length === 1 && one[0]) { name += "/" + one[0][0]; at = one[0][1]; one = [...at.folders]; }
      const me = rows.push({ path: at.path, name, depth, parent, folder: true, open: open(at.path) }) - 1;
      if (rows[me]?.open) add(at, depth + 1, me);
    }
    for (const p of f.files.sort((a, b) => byName(nameOf(a), nameOf(b)))) rows.push({ path: p, name: nameOf(p), depth, parent, folder: false, open: false });
  };
  add(folders(paths), 0, -1);
  return rows;
}

/** The paths that have every word typed, in any order. */
export function matching(paths: readonly string[], typed: string): readonly string[] {
  const words = typed.toLowerCase().split(/\s+/).filter(Boolean);
  return words.length ? paths.filter((p) => { const low = p.toLowerCase(); return words.every((w) => low.includes(w)); }) : paths;
}

/** Every folder with one of these files somewhere in it. */
export function above(paths: Iterable<string>): Set<string> {
  const out = new Set<string>();
  for (const p of paths) for (let i = p.lastIndexOf("/"); i > 0 && !out.has(p.slice(0, i)); i = p.lastIndexOf("/", i - 1)) out.add(p.slice(0, i));
  return out;
}

/** The first row to show, so that the row of this path stays `slot` rows from the top, as far as there are rows. was: the answer when it is gone. */
export function hold(rows: readonly TreeRow[], path: string, slot: number, fits: number, was: number): number {
  const i = rows.findIndex((r) => r.path === path);
  return Math.max(0, Math.min(i < 0 ? was : i - slot, rows.length - fits));
}
