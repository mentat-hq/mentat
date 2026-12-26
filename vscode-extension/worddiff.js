"use strict";

// The words that differ between the old and new lines of a change, for the hover of incoming.js. No `vscode` import, so
// plain node can test it. A row is { sign: "-" or "+", parts: [[text, changed], ...] }.

const NEAR = 24;     // equal text kept beside a changed word, in characters
const WIDE = 110;    // a line up to here is shown whole, when its change is
const LONG = 160;    // a changed piece longer than this loses its middle
const ALL = 600;     // characters of one line in all
const WORDS = 400;   // words compared on each side
const ROWS = 12;     // lines shown

const words = (s) => s.match(/[\p{L}\p{N}_]+|\s+|[^\p{L}\p{N}_\s]/gu) || [];

/** Both lines as [[text, changed], ...], or null when they have too little in common to mark words. */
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
  const kept = (parts) => parts.reduce((n, [t, changed]) => n + (changed ? 0 : t.replace(/[^\p{L}\p{N}_]/gu, "").length), 0);
  const size = (s) => s.replace(/[^\p{L}\p{N}_]/gu, "").length;
  return kept(left) * 5 >= Math.min(size(old), size(now)) * 2 ? [left, right] : null;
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

/** The rows of a change, and how many lines are left out. text: its lines as git gives them, "-old" and "+new". */
function rows(text) {
  const old = [], now = [];
  for (const l of text) (l[0] === "-" ? old : now).push(l.slice(1).replace(/\t/g, "    "));
  const filled = [...old, ...now].filter((l) => l.trim());
  const indent = filled.length ? Math.min(...filled.map((l) => l.length - l.trimStart().length)) : 0;
  const whole = (sign, l) => ({ sign, parts: [[l, true]] });
  const out = [], at = (list, i) => list[i].slice(indent);
  let j = 0, wait = [];
  const flush = () => { out.push(...wait); wait = []; };
  for (let i = 0; i < old.length; i++) {
    // The old line's new self is the next one that it shares words with, at most a few lines on.
    let hit = -1, pair = null;
    for (let k = j; k < Math.min(now.length, j + 6) && hit < 0; k++) if (old[i].trim() && (pair = compare(at(old, i), at(now, k)))) hit = k;
    if (hit < 0) { out.push(whole("-", at(old, i))); continue; }
    while (j < hit) wait.push(whole("+", at(now, j++)));
    flush();
    out.push({ sign: "-", parts: pair[0] }, { sign: "+", parts: pair[1] });
    j++;
  }
  while (j < now.length) out.push(whole("+", at(now, j++)));
  const more = out.length > ROWS ? out.length - ROWS + 1 : 0;
  return { rows: (more ? out.slice(0, ROWS - 1) : out).map(({ sign, parts }) => ({ sign, parts: shorten(parts) })), more };
}

module.exports = { compare, rows };
