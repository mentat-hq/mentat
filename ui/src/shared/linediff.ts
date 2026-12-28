// An old line and its new self as one line: the old piece struck, the new one beside it. Which edits are small enough for
// that is said here once, for the Changes view and the chat's cards. The cases in tests/fixtures/line_diff.json hold it.

/** A piece of the line: in both, only in the old one, only in the new one, or old spaces that are gone and aren't drawn. */
export interface Bit { as: "same" | "old" | "now" | "cut"; text: string }
export interface Pair { gone: number; come: number; bits: Bit[] | null; share: number; old: Span[]; now: Span[] }  // bits: null when it stays two lines
export type Span = [from: number, to: number];
interface Place { old: string; now: string }

const PLACES = 3, PIECE = 24, STRUCK = 40, NEW = 40, ALL = 80;  // changed places in a line, letters of one old piece, of all; when they are spread, of the new ones that replace something, of all new ones
const WORDS = 200, AHEAD = 6, RUN = 100, LEFT = 3;  // words compared on each side, new lines looked through for an old one's new self, lines of one change, lines left between two pairs
const WORK = 2e7;  // words held against words in one file, about 0.2 s: what comes after stays as it is

// An operator is one word, so is a number with its decimals: `>` that became `>=` is a changed sign, not a sign more.
// A mark belongs to what stands before it: an accent to its letter, the sign that makes ✔ an emoji to the ✔.
const TOKEN = /(?:===|!==|\*\*=|\/\/=|\?\?=|\.\.\.|==|!=|<=|>=|=>|->|&&|\|\||\?\?|\?\.|\+=|-=|\*=|\/=|\*\*|\/\/|<<|>>|:=|::|\+\+|--|\d+(?:\.\d+)+|[\p{L}\p{N}_][\p{L}\p{M}\p{N}_]*|\s+|[^\p{L}\p{N}_\s])\p{M}*/gu;
const split = (s: string): string[] => s.match(TOKEN) ?? [];
const letters = (s: string): number => s.replace(/[^\p{L}\p{M}\p{N}_]/gu, "").length;
const solid = (all: string[]): number => all.filter((w) => w.trim()).length;

/** What stayed (a string) and what changed, in order. null: too long to compare. */
function places(a: string[], b: string[], spent: { work: number }): (string | Place)[] | null {
  let top = 0, end = 0;
  while (top < a.length && top < b.length && a[top] === b[top]) top++;
  while (end < a.length - top && end < b.length - top && a[a.length - 1 - end] === b[b.length - 1 - end]) end++;
  const x = a.slice(top, a.length - end), y = b.slice(top, b.length - end);
  if (x.length > WORDS || y.length > WORDS) return null;
  spent.work += x.length * y.length;
  const best = Array.from({ length: x.length + 1 }, () => new Uint16Array(y.length + 1));  // the longest common run of words, in order
  const at = (i: number, j: number): number => best[i]?.[j] ?? 0;
  for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) { const row = best[i]; if (row) row[j] = x[i] === y[j] ? at(i + 1, j + 1) + 1 : Math.max(at(i + 1, j), at(i, j + 1)); }
  const out: (string | Place)[] = [];
  const same = (s: string): void => { if (s) { if (typeof out.at(-1) === "string") out[out.length - 1] += s; else out.push(s); } };
  const differ = (old: string, now: string): void => {
    const between = out.at(-1), last = typeof between === "string" ? out.at(-2) : between;
    if (typeof last !== "object" || (typeof between === "string" && !/^\s{1,2}$/.test(between))) { out.push({ old, now }); return; }
    if (typeof between === "string") { last.old += between; last.now += between; out.pop(); }  // a lone space between two changes goes with them
    last.old += old; last.now += now;
  };
  same(a.slice(0, top).join(""));
  for (let i = 0, j = 0; i < x.length || j < y.length;) {
    if (i < x.length && j < y.length && x[i] === y[j]) { same(x[i++] ?? ""); j++; }
    else if (j >= y.length || (i < x.length && at(i + 1, j) >= at(i, j + 1))) differ(x[i++] ?? "", ""); else differ("", y[j++] ?? "");
  }
  same(a.slice(a.length - end).join(""));
  return out;
}
/** A minus that belongs to a number or a name takes it along: a sign that flipped must not be missed. */
function settled(all: (string | Place)[]): (string | Place)[] {
  const out: (string | Place)[] = [];
  all.forEach((c, i) => {
    const before = all[i - 1], after = all[i + 1];
    if (c === "") return;
    if (typeof c !== "string" && !(c.old + c.now).trim()) {  // more or fewer spaces: only those are the change
      let n = 0;
      while (n < c.old.length && c.old[n] === c.now[n]) n++;
      if (n) out.push(c.now.slice(0, n));
      c.old = c.old.slice(n); c.now = c.now.slice(n);
    }
    out.push(c);
    if (typeof c === "string" || typeof after !== "string" || !((c.old === "-" && !c.now) || (c.now === "-" && !c.old)) || /[\p{L}\p{N}_)\]]$/u.test(typeof before === "string" ? before : "")) return;
    const its = /^[\p{L}\p{N}_]+(?:\.\d+)*/u.exec(after)?.[0] ?? "";
    c.old += its; c.now += its; all[i + 1] = after.slice(its.length);
  });
  return out;
}

/** Only the spaces at its ends differ. */
function spacing(old: string, now: string): Bit[] {
  const text = now.trim(), [a = "", c = ""] = old.split(text), [b = "", d = ""] = now.split(text);
  const ends = (was: string, is: string): Bit[] => {
    let n = 0;
    while (n < was.length && was[n] === is[n]) n++;
    return [{ as: "same", text: is.slice(0, n) }, { as: "cut", text: was.slice(n) }, { as: "now", text: is.slice(n) }];
  };
  return tidy([...ends(a, b), { as: "same", text }, ...ends(c, d)]);
}
function tidy(bits: Bit[]): Bit[] {
  const out: Bit[] = [];
  for (const b of bits) { const last = out.at(-1); if (!b.text) continue; if (last?.as === b.as) last.text += b.text; else out.push(b); }
  return out;
}

/** A change of characters that nobody sees, such as a space without width, stays two lines: in one it would look like no change. */
const shown = (bits: Bit[]): Bit[] | null => (bits.some((b) => b.as !== "same" && /^\p{M}|^\p{DI}+$|[^\P{C}\t]|[^\P{Z} ]/u.test(b.text)) ? null : bits);

function small(all: (string | Place)[]): boolean {
  const its = all.filter((c) => typeof c !== "string"), sum = (of: "old" | "now"): number => its.reduce((n, c) => n + c[of].length, 0);
  return its.length > 0 && its.length <= PLACES && its.every((c) => c.old.length <= PIECE) && sum("old") <= STRUCK && (its.length === 1 || (sum("now") <= ALL && its.reduce((n, c) => n + (c.old ? c.now.length : 0), 0) <= NEW));
}
/** Where the changed pieces are in one of the two lines. */
function spans(all: (string | Place)[], of: "old" | "now"): Span[] {
  const out: Span[] = [];
  let at = 0;
  for (const c of all) { const n = typeof c === "string" ? c.length : c[of].length; if (typeof c !== "string" && n) out.push([at, at + n]); at += n; }
  return out;
}

/** The two as an old line and its new self; null when they have too little in common. alone: the only two left between their neighbours. */
function compare(old: string, now: string, spent: { work: number }, alone: boolean): Omit<Pair, "gone" | "come"> | null {
  const text = old.trim();
  if (text && old !== now && text === now.trim()) return { bits: shown(spacing(old, now)), share: 1, old: [], now: [] };
  const a = split(old), b = split(now), raw = places(a, b, spent);
  if (!raw) return null;
  // How much stayed is counted before a minus takes its name along: `return -total` is the old self of `return total`.
  const kept = raw.filter((c) => typeof c === "string").join(""), n = letters(kept), least = Math.min(letters(old), letters(now));
  const all = settled(raw), few = small(all), signs = solid(split(kept));
  // Two in five of the letters, or, in a line of signs and short names, three in five of the words and signs. A line alone
  // can only have become the other one, so there a sign is enough: `limit = 100` that is now `rows = 250`.
  const like = least > 0 && (n * 5 >= least * 2 || (n >= 2 && signs * 5 >= Math.max(solid(a), solid(b)) * 3));
  if (!like && !(alone && few && signs)) return null;
  const bits = few ? shown(tidy(all.flatMap((c): Bit[] => (typeof c === "string" ? [{ as: "same", text: c }] : [{ as: "old", text: c.old }, { as: "now", text: c.now }])))) : null;
  return { bits, share: n / Math.max(1, letters(old), letters(now)), old: spans(all, "old"), now: spans(all, "now") };
}

/** Old lines and the new ones after them: each old line's new self is the one most like it among the next few. In order. */
export function pairs(gone: readonly string[], come: readonly string[], spent = { work: 0 }): Pair[] {
  const like: Pair[] = [], out: Pair[] = [];
  if (gone.length > RUN || come.length > RUN) return out;
  let i = 0, j = 0;
  gone.forEach((old, g) => {
    let best: Pair | null = null;
    for (let k = j; k < Math.min(come.length, j + AHEAD) && spent.work < WORK; k++) {
      const got = compare(old, come[k] ?? "", spent, false);
      if (got && got.share > (best?.share ?? 0)) best = { ...got, gone: g, come: k };
    }
    if (best) { like.push(best); j = best.come + 1; }
  });
  j = 0;
  for (const p of [...like, null]) {
    const left = (p?.gone ?? gone.length) - i;
    if (left > 0 && left <= LEFT && left === (p?.come ?? come.length) - j && spent.work < WORK) {  // as many of each between two pairs: all of them in order, or none
      const its = gone.slice(i, i + left).flatMap((old, k) => { const got = compare(old, come[j + k] ?? "", spent, true); return got ? [{ ...got, gone: i + k, come: j + k }] : []; });
      if (its.length === left) out.push(...its);
    }
    if (p) { out.push(p); i = p.gone + 1; j = p.come + 1; }
  }
  return out;
}
