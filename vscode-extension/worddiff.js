"use strict";

// The words that differ between the old and new lines of a change, for the hover of incoming.js. No `vscode` import, so
// plain node can test it. A row is { sign: "-" or "+", parts: [[text, changed], ...] }.

const NEAR = 24;     // equal text kept beside a changed word, in characters
const WIDE = 110;    // a line up to here is shown whole, when its change is
const LONG = 160;    // a changed piece longer than this loses its middle
const ALL = 600;     // characters of one line in all
const WORDS = 400;   // words compared on each side
const ROWS = 12;     // lines shown
const AHEAD = 6;     // new lines looked through for an old line's new self

const words = (s) => s.match(/[\p{L}\p{M}\p{N}_]+|\s+|[^\p{L}\p{M}\p{N}_\s]/gu) || [];

const letters = (s) => s.replace(/[^\p{L}\p{M}\p{N}_]/gu, "").length;

/** Both lines as [[text, changed], ...] and the share of letters they have in common, or null when that is too little to mark words. */
function compare(old, now) {
  const a = words(old), b = words(now);
  let top = 0, end = 0;
  while (top < a.length && top < b.length && a[top] === b[top]) top++;
  while (end < a.length - top && end < b.length - top && a[a.length - 1 - end] === b[b.length - 1 - end]) end++;
  const x = a.slice(top, a.length - end), y = b.slice(top, b.length - end);
  const sameX = x.map(() => false), sameY = y.map(() => false);
  if (x.length <= WORDS && y.length <= WORDS) {  // the longest common run of words, in order
    const best = Array.from({ length: x.length + 1 }, () => new Uint16Array(y.length + 1));
    for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) best[i][j] = x[i] === y[j] ? best[i + 1][j + 1] + 1 : Math.max(best[i + 1][j], best[i][j + 1]);
    for (let i = 0, j = 0; i < x.length && j < y.length;) {
      if (x[i] === y[j]) { sameX[i++] = true; sameY[j++] = true; } else if (best[i + 1][j] >= best[i][j + 1]) i++; else j++;
    }
  }
  const side = (all, same) => join([...all.slice(0, top).map((w) => [w, false]), ...all.slice(top, all.length - end).map((w, i) => [w, !same[i]]), ...all.slice(all.length - end).map((w) => [w, false])]);
  const left = side(a, sameX), right = side(b, sameY);
  const kept = left.reduce((n, [t, changed]) => n + (changed ? 0 : letters(t)), 0), small = Math.min(letters(old), letters(now));
  return small && kept * 5 >= small * 2 ? { old: left, now: right, share: kept / Math.max(letters(old), letters(now)) } : null;
}

/** Neighbors of one kind become one part, and so does a lone space or sign between two changed words. */
function join(parts) {
  const out = [];
  const put = ([t, changed]) => { const last = out.at(-1); if (last && last[1] === changed) last[0] += t; else out.push([t, changed]); };
  parts.forEach(put);
  const flat = out.splice(0).map(([t, changed], i, all) => [t, changed || (i > 0 && i < all.length - 1 && !/[\p{L}\p{N}_]/u.test(t) && t.length < 3)]);
  flat.forEach(put);
  return out;
}

const chars = (s) => [...s];
const head = (s, n) => chars(s).slice(0, n).join("").replace(/([\s\S]*\S)\s+\S*$/, "$1 ");  // ends after a whole word, if it has one
const tail = (s, n) => chars(s).slice(-n).join("").replace(/^\S*\s+(?=\S)/, " ");

/** The line with its equal stretches cut down to what stands beside a change. */
function shorten(parts) {
  const length = parts.reduce((n, [t]) => n + t.length, 0);
  let left = ALL;
  const out = [];
  parts.forEach(([t, changed], i) => {
    let s = t;
    if (changed || parts.length === 1) { if (chars(t).length > LONG) s = parts.length === 1 && !changed ? head(t, LONG) + "…" : head(t, LONG - 40) + "…" + tail(t, 40); }
    else if (length > WIDE && t.length > (i && i < parts.length - 1 ? 2 : 1) * NEAR + 8) s = (i ? head(t, NEAR) : "") + "…" + (i < parts.length - 1 ? tail(t, NEAR) : "");
    if (left <= 0) return;
    if (s.length > left) s = head(s, left) + "…";
    left -= s.length;
    if (left <= 0 && i < parts.length - 1 && !s.endsWith("…")) s += "…";
    out.push([s, changed]);
  });
  return out;
}

/** The whitespace that every line begins with. */
function indent(lines) {
  const [first = "", ...rest] = lines.filter((l) => l.trim()).map((l) => /^\s*/.exec(l)[0]);
  let n = first.length;
  for (const r of rest) while (!r.startsWith(first.slice(0, n))) n--;
  return n;
}

/** The rows of a change, and how many lines are left out. text: its lines as git gives them, "-old" and "+new". No rows: only
 *  line endings change. */
function rows(text) {
  const side = (sign) => text.filter((l) => l[0] === sign).map((l) => l.slice(1));
  const allOld = side("-"), allNow = side("+");
  if (allOld.join("\n") === allNow.join("\n")) return { rows: [], more: 0 };
  const old = allOld.slice(0, ROWS + AHEAD), now = allNow.slice(0, ROWS + 2 * AHEAD), cut = indent([...old, ...now]);
  const known = new Map();
  const pair = (i, k) => { const at = i * 1000 + k; if (!known.has(at)) known.set(at, i < old.length ? compare(old[i].slice(cut), now[k].slice(cut)) : null); return known.get(at); };
  const share = (i, k) => (pair(i, k) || { share: 0 }).share;
  const out = [], whole = (sign, l) => out.push({ sign, parts: [[l.slice(cut), true]] });
  let j = 0;
  old.forEach((l, i) => {
    // The old line's new self: the one most like it among the next few, up to the first that the next old line is more like.
    let hit = -1;
    for (let k = j; k < Math.min(now.length, j + AHEAD) && share(i + 1, k) <= share(i, k); k++) if (share(i, k) > (hit < 0 ? 0 : share(i, hit))) hit = k;
    if (hit < 0) { whole("-", l); return; }
    while (j < hit) whole("+", now[j++]);
    out.push({ sign: "-", parts: pair(i, hit).old, two: true }, { sign: "+", parts: pair(i, hit).now });
    j++;
  });
  while (j < now.length) whole("+", now[j++]);
  const all = allOld.length + allNow.length;
  if (all > ROWS) out.splice(out[ROWS - 2].two ? ROWS - 2 : ROWS - 1);  // an old line isn't shown without its new one
  const wide = (t) => t.replace(/\t/g, "    ");
  return { rows: out.map(({ sign, parts }) => ({ sign, parts: shorten(parts.map(([t, c]) => [wide(t), c])) })), more: all - out.length };
}

module.exports = { compare, rows };
