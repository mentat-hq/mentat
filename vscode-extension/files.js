// The project's files for the chat panel in full screen (ui/src/panel/views/FileList.tsx, FilePage.tsx): read only.
"use strict";
const fs = require("fs");
const path = require("path");
const cp = require("child_process");

const MAX = 200 * 1024, LINES = 10000, MOST = 500;

/** git's answer, or "" outside a repository. check-ignore ends with 1 when nothing is ignored. */
function git(cwd, args, input) {
  return new Promise((done) => {
    const p = cp.execFile("git", ["--no-optional-locks", ...args], { cwd, timeout: 5000, maxBuffer: 4 * 1024 * 1024, windowsHide: true }, (err, out) => done(err ? "" : out));
    p.stdin.on("error", () => {});
    p.stdin.end(input || "");
  });
}

/** A file's text, or null when it is not one the panel shows (a folder, a binary, a picture, too long). */
function readText(file) {
  try {
    const st = fs.statSync(file);
    if (!st.isFile() || st.size > MAX) return null;
    const raw = fs.readFileSync(file);
    if (raw.includes(0)) return null;
    const text = raw.toString("utf8").replace(/^\uFEFF/, "").replace(/\r\n/g, "\n").replace(/\n$/, "");
    return text.split("\n").length > LINES ? null : text;
  } catch { return null; }
}

const inside = (root, rel) => { const r = path.relative(root, path.resolve(root, rel)); return r !== ".." && !r.startsWith(".." + path.sep) && !path.isAbsolute(r); };

/** The project's folder where a worker's branch is checked out, else the project itself. */
async function worktree(root, branch) {
  if (!branch) return root;
  for (const block of (await git(root, ["worktree", "list", "--porcelain"])).split("\n\n")) {
    const lines = block.split("\n");
    if (lines.includes("branch refs/heads/" + branch) && lines[0].startsWith("worktree ")) return path.join(lines[0].slice(9), (await git(root, ["rev-parse", "--show-prefix"])).trim());
  }
  return root;
}

/** One folder, its folders first. Paths use "/" and start at root. */
function folder(root, dir) {
  let found = [];
  try { found = fs.readdirSync(path.join(root, dir), { withFileTypes: true }); } catch { return []; }
  return found.filter((e) => e.name !== ".git").map((e) => ({ path: (dir ? dir + "/" : "") + e.name, dir: e.isDirectory() }))
    .sort((a, b) => Number(b.dir) - Number(a.dir) || a.path.localeCompare(b.path));
}

/** What git status lists, as paths from root (which may be a folder inside the repository). */
async function changed(root) {
  const top = (await git(root, ["rev-parse", "--show-prefix"])).trim(), out = [];
  const parts = (await git(root, ["status", "--porcelain", "-z", "--untracked-files=all", "--", "."])).split("\0").filter(Boolean);
  for (let i = 0; i < parts.length && out.length < MOST; i++) {
    const st = parts[i].slice(0, 2), file = parts[i].slice(3);
    if (/[RC]/.test(st)) i++;  // the old name follows
    if (file.startsWith(top)) out.push(file.slice(top.length));
  }
  return out;
}

async function list(project, branch, dirs) {
  const root = await worktree(project, branch);
  const open = [...new Set(["", ...dirs])].filter((d) => inside(root, d)).slice(0, 100);
  const dirsOf = open.map((d) => folder(root, d)), all = dirsOf.flat().map((r) => r.path).join("\0");
  const [changes, ignored] = await Promise.all([changed(root), git(root, ["check-ignore", "-z", "--stdin"], all)]);
  const skip = new Set(ignored.split("\0"));
  return { root, changed: changes, dirs: Object.fromEntries(open.map((d, i) => [d, dirsOf[i].filter((r) => !skip.has(r.path)).slice(0, MOST)])) };
}

/** list() for mentat's folder of links: each project in it as a folder of its own. */
async function listEach(root, names, dirs) {
  names = names.filter((n) => fs.existsSync(path.join(root, n)));   // a chat's worktree can be gone
  const each = await Promise.all(names.map((n) => list(fs.realpathSync(path.join(root, n)), "", dirs.filter((d) => d.startsWith(n + "/")).map((d) => d.slice(n.length + 1)))));
  const out = { root, changed: [], dirs: { "": names.map((n) => ({ path: n, dir: true })) } };
  names.forEach((n, i) => {
    out.changed.push(...each[i].changed.map((f) => n + "/" + f));
    for (const [d, rows] of Object.entries(each[i].dirs)) out.dirs[d ? n + "/" + d : n] = rows.map((r) => ({ ...r, path: n + "/" + r.path }));
  });
  return out;
}

/** What changed in a file since the last commit; "" for a new file. */
const diff = (root, file) => git(root, ["--literal-pathspecs", "diff", "--no-ext-diff", "--no-textconv", "--no-color", "HEAD", "--", file]);

/** The file's text in the last commit. */
const head = (root, file) => git(root, ["show", "--no-textconv", "HEAD:./" + file]);

module.exports = { readText, list, listEach, diff, head, inside };
