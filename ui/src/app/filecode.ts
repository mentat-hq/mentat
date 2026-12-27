// Colours for code, line by line: comments, strings with numbers, and keywords. No parser: a line needs only what was still
// open at the end of the one before it, so a file is coloured as far as it has been looked at.

export type Piece = [text: string, look: string];  // look: classes, "" for plain text
export type Span = [from: number, to: number];

interface Lang { token: RegExp; words: Set<string>; anyCase?: boolean }

const NUM = String.raw`\b(?:0[xXbBoO][\da-fA-F_]+|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?)n?\b`;
const DQ = String.raw`"[^"\\]*(?:\\.[^"\\]*)*"?`, SQ = String.raw`'[^'\\]*(?:\\.[^'\\]*)*'?`;
const WORD = String.raw`[A-Za-z_$][\w$]*`;
const set = (s: string): Set<string> => new Set(s.split(" "));
/** c: a comment to the line's end, o: opens what can go over lines, s: a string or number, k: a keyword wherever it stands, w: one if it is in words. */
function lang(p: { c?: string; o?: string; s?: string; k?: string }, words = "", anyCase = false): Lang {
  const groups = Object.entries({ c: p.c, o: p.o, k: p.k, s: p.s, w: words && WORD }).filter(([, r]) => r).map(([n, r]) => `(?<${n}>${r})`);
  return { token: new RegExp(groups.join("|"), "g"), words: set(words), anyCase };
}
/** What ends each opener, and how it looks. A backslash hides the end of a template string only. */
const ENDS: Record<string, { end: RegExp; look: string }> = {
  "/*": { end: /\*\//g, look: "c" }, "<!--": { end: /-->/g, look: "c" }, "`": { end: /(?<!\\)(?:\\\\)*`/g, look: "s" },
  '"""': { end: /"""/g, look: "s" }, "'''": { end: /'''/g, look: "s" }, "```": { end: /```/g, look: "" },
};

const JS = "as async await break case catch class const continue debugger declare default delete do else enum export extends false finally for from function get if implements import in instanceof interface keyof let new null of private protected public readonly return satisfies set static super switch this throw true try type typeof undefined var void while with yield";
const PY = "False None True and as assert async await break case class continue def del elif else except finally for from global if import in is lambda match nonlocal not or pass raise return self try while with yield";
const SH = "case do done elif else esac exit export fi for function if in local readonly return set shift source then trap unset until while";
const SQL = "add all alter and as asc between by case cast check column constraint create cross default delete desc distinct drop else end except exists false foreign from full group having if in index inner insert intersect into is join key left like limit not null offset on or order outer over partition primary references returning right select set table then true truncate union unique update using values view when where window with";
const C = "abstract as async auto await bool break byte case catch char class const constexpr continue crate default defer delete do double dyn else enum explicit export extends extern false final finally float fn for foreach func go goto if impl implements import in inline int interface internal let long loop map match mod module move mut namespace new nil null nullptr operator override package private protected pub public range readonly ref return self short signed sizeof static string struct super switch template this throw throws trait true try type typedef typename union unsafe unsigned use using val var virtual void volatile where while yield";
const RB = "alias and begin break case class def do else elsif end ensure false for if in module next nil not or redo require rescue retry return self super then true undef unless until when while yield";

const HASH = String.raw`(?<![^\s;(])#.*`;
const BY_END = new Map<string, Lang>();
for (const [ends, its] of [
  // A regular expression only after what can't end a value, or a division would open one.
  ["js mjs cjs jsx ts mts cts tsx", lang({ c: "//.*", o: "/\\*|`", s: `${DQ}|${SQ}|(?<=(?:^|[=(,:;!&|?{}[]|return)\\s*)/(?![*/\\s])(?:[^\\\\/[]|\\\\.|\\[(?:[^\\]\\\\]|\\\\.)*\\])+/[a-z]*|${NUM}` }, JS)],
  ["py pyi pyw", lang({ c: "#.*", o: `"""|'''`, s: `${DQ}|${SQ}|${NUM}`, k: String.raw`^\s*@[\w.]+` }, PY)],
  ["json jsonc jsonl json5 ipynb", lang({ c: "//.*", o: "/\\*", k: `"[^"\\\\]*(?:\\\\.[^"\\\\]*)*"(?=\\s*:)`, s: `${DQ}|-?${NUM}` }, "false null true")],
  ["html htm xml svg vue svelte xaml csproj", lang({ o: "<!--", k: String.raw`<\/?[A-Za-z][\w:.-]*|<!\w+|\/?>`, s: `(?<==\\s*)(?:"[^"]*"?|'[^']*'?)` })],
  ["css scss less", lang({ o: "/\\*", s: String.raw`${DQ}|${SQ}|#[\da-fA-F]{3,8}\b|-?\b\d+(?:\.\d+)?(?:%|[a-z]+\b)?`, k: String.raw`@[\w-]+|--[\w-]+|\b[\w-]+(?=\s*:\s)` })],
  ["sh bash zsh fish env dockerfile makefile mk gitignore dockerignore", lang({ c: HASH, s: String.raw`${DQ}|'[^']*'?|\$(?:\w+|\{[^}]*\}|[@#?*!$-])` }, SH)],
  ["sql ddl", lang({ c: "--.*", o: "/\\*", s: `'[^']*(?:''[^']*)*'?|${NUM}` }, SQL, true)],
  ["yaml yml", lang({ c: HASH, k: String.raw`^\s*(?:-\s+)*[\w./$-]+(?=\s*:(?:\s|$))|^(?:---|\.\.\.)$`, s: `${DQ}|'[^']*'?|${NUM}` }, "false no null off on true yes")],
  ["toml ini cfg conf editorconfig gitconfig properties", lang({ c: "[#;].*", o: `"""|'''`, k: String.raw`^\s*\[.*\]\s*$|^\s*[\w.-]+(?=\s*=)`, s: `${DQ}|${SQ}|${NUM}` }, "false true")],
  ["md markdown mdx", lang({ o: "```|<!--", k: String.raw`^#{1,6}\s.*|\*\*[^*]+\*\*|^\s*(?:[-*+]|\d+[.)])(?=\s)`, c: String.raw`^>.*`, s: "`[^`]+`|(?<=\\])\\([^)\\s]*\\)" })],
  ["c h cc cpp hpp cs go rs java kt kts swift scala dart php proto jsl groovy gradle zig", lang({ c: "//.*|^\\s*#\\w+", o: "/\\*", s: `${DQ}|'(?:[^'\\\\]|\\\\.[^']*)'|${NUM}` }, C)],
  ["rb rake gemfile", lang({ c: HASH, s: `${DQ}|${SQ}|:\\w+\\b|${NUM}` }, RB)],
] satisfies [string, Lang][]) for (const e of ends.split(" ")) BY_END.set(e, its);

/** The language, by the file's name. */
export function langOf(path: string): Lang | undefined {
  const parts = (path.split(/[\\/]/).pop() ?? "").toLowerCase().split(".");
  return BY_END.get(parts.at(-1) ?? "") ?? BY_END.get(parts[0] ?? "");  // the second for Dockerfile and its like
}

export const LONG = 3000;  // a longer line, as in packed files, is left plain and drawn in part

function colour(line: string, open: string, by: Lang): { pieces: Piece[]; open: string } {
  const pieces: Piece[] = [];
  const put = (t: string, look: string): void => { const last = pieces.at(-1); if (!t) return; if (last && last[1] === look) last[0] += t; else pieces.push([t, look]); };
  let at = 0;
  /** To the end of what is open, or of the line. from: where to look for that end. */
  const through = (opener: string, from: number): boolean => {
    const how = ENDS[opener];
    if (!how) return true;
    how.end.lastIndex = from;
    const hit = how.end.exec(line), to = hit ? hit.index + hit[0].length : line.length;
    put(line.slice(at, to), how.look);
    at = to;
    return hit !== null;
  };
  if (open && !through(open, 0)) return { pieces, open };
  for (;;) {
    by.token.lastIndex = at;
    const m = by.token.exec(line), g = m?.groups;
    if (!m || !g || !m[0]) break;
    put(line.slice(at, m.index), "");
    at = m.index;
    if (g.o) { if (!through(g.o, at + g.o.length)) return { pieces, open: g.o }; continue; }
    put(m[0], g.c ? "c" : g.s ? "s" : g.k || (line[m.index - 1] !== "." && by.words.has(by.anyCase ? m[0].toLowerCase() : m[0])) ? "k" : "");
    at += m[0].length;
  }
  put(line.slice(at), "");
  return { pieces, open: "" };
}

/** The coloured pieces of each line. fresh: lines before which text is missing (a diff's gaps), so nothing is open there. */
export function colours(lines: readonly string[], by: Lang | undefined, fresh: ReadonlySet<number> = new Set()): (i: number) => Piece[] {
  if (!by) return (i) => [[lines[i] ?? "", ""]];
  const open = [""];  // before each line, as far as looked at
  const look = (i: number): Piece[] => {
    const line = lines[i] ?? "", before = fresh.has(i) ? "" : open[i] ?? "";
    const got = line.length > LONG ? { pieces: [[line, ""] satisfies Piece], open: before } : colour(line, before, by);
    open[i + 1] = got.open;
    return got.pieces;
  };
  return (i) => { for (let k = open.length - 1; k < i; k++) look(k); return look(i); };
}

/** The same pieces, with one more look over these spans (in order, apart from each other). */
export function over(pieces: Piece[], spans: readonly Span[], look: string): Piece[] {
  if (!spans.length) return pieces;
  const out: Piece[] = [];
  let at = 0, k = 0;
  for (const [text, was] of pieces) {
    for (let from = 0; from < text.length;) {
      while (k < spans.length && (spans[k]?.[1] ?? 0) <= at + from) k++;
      const [a, b] = spans[k] ?? [Infinity, Infinity], inside = a <= at + from, to = Math.min(text.length, (inside ? b : a) - at);
      out.push([text.slice(from, to), inside ? (was + " " + look).trim() : was]);
      from = to;
    }
    at += text.length;
  }
  return out;
}

/** The pieces of a part of the line. */
export function part(pieces: readonly Piece[], from: number, to: number): Piece[] {
  const out: Piece[] = [];
  let at = 0;
  for (const [text, look] of pieces) {
    const its = text.slice(Math.max(0, from - at), Math.max(0, to - at));
    if (its) out.push([its, look]);
    at += text.length;
  }
  return out;
}
