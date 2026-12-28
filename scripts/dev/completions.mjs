// Turns the command lists of @withfig/autocomplete into plain data for src/mentat/completions.zip: `node completions.mjs PACKAGE`
// prints one JSON line per tool. Run by completions.py, which cuts it off from everything but the package's files
// and checks what comes out.
import { readdirSync, existsSync, readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { join } from "node:path";

const build = join(process.argv[2], "build");
const SKIP = new Set(["aws", "gcloud", "az", "fig", "index", "-"]); // the three cloud tools are most of the package's 77 MB
const files = new Map(readdirSync(build).filter((f) => f.endsWith(".js")).map((f) => [f.slice(0, -3), f.slice(0, -3)]));
// A tool with a list per version is a folder: 8.0.0.js, 8.6.0.js, index.js. The newest is taken.
for (const d of readdirSync(build, { withFileTypes: true }).filter((d) => d.isDirectory())) {
  const versions = readdirSync(join(build, d.name)).filter((f) => /^\d+\.\d+\.\d+\.js$/.test(f)).sort((a, b) => a.localeCompare(b, "en", { numeric: true }));
  if (versions.length && !files.has(d.name)) files.set(d.name, `${d.name}/${versions.at(-1).slice(0, -3)}`);
}
for (const t of SKIP) files.delete(t);

const list = (x) => (x === undefined || x === null ? [] : Array.isArray(x) ? x : [x]);
const short = (x) => (x.length > 200 ? x.slice(0, 199).replace(/[\ud800-\udbff]$/, "").trimEnd() + "…" : x);
const text = (x) => (typeof x === "string" ? short(x.replace(/[\p{Cc}\p{Cf}\u2028\u2029\s]+/gu, " ").trim()) : "");
// A name is typed for the person, so one that would have to be changed is left out.
const name = (x) => (typeof x === "string" && x && x.length <= 200 && !/[\p{Cc}\p{Cf}\u2028\u2029]/u.test(x) && x === x.trim() ? x : "");
const names = (x) => list(x).map(name).filter((n) => n && !/[<>]|\(default\)/.test(n)); // `branch.<name>.merge` is no name yet
const typed = (s) => (names(s.name).length ? names(s.name) : names(s.insertValue)); // "swift (default)" types swift
const all = (rows, how) => Promise.all(rows.map(how));
const put = (to, key, value) => {
  if (value !== "" && value !== undefined && value !== false && !(Array.isArray(value) && !value.length)) to[key] = value;
};

// What the package looks up by running a command, by a neutral name where the command leaves no doubt, else "?". Its commands
// themselves are never kept.
const LIVE = [
  [/^git branch -a\b/, "git.branch.all"], [/^git branch -r\b/, "git.branch.remote"], [/^git branch\b/, "git.branch"], [/^git remote -v$/, "git.remote"],
  [/^git tag --list\b/, "git.tag"], [/^git stash list$/, "git.stash"], [/^git (log --oneline|rev-list --all --oneline)$/, "git.commit"],
  [/^git status --short$/, "git.changed"], [/^git diff --cached --name-only$/, "git.staged"],
  [/^docker ps -a\b/, "docker.container.all"], [/^docker ps --filter status=paused\b/, "docker.container.paused"], [/^docker ps --format\b/, "docker.container"],
  [/^docker (image ls|images)\b/, "docker.image"],
  ...["volume", "network", "context", "service", "node", "plugin", "stack", "secret"].map((k) => [new RegExp(`^docker ${k} (ls|list)\\b`), `docker.${k}`]),
];
const code = (g) => ["script", "custom", "postProcess"].map((k) => (typeof g[k] === "function" ? Function.prototype.toString.call(g[k]) : "")).join("\n");
function live(g, tool) {
  const run = Array.isArray(g.script) ? g.script.join(" ").replace(/^git --no-optional-locks /, "git ") : "";
  if (tool === "make" && code(g).includes("make -qp")) return "make.target";
  if (["npm", "yarn", "pnpm", "bun"].includes(tool) && run.includes("cat package.json") && /\.scripts\b/.test(code(g))) return "npm.script";
  return LIVE.find(([re]) => re.test(run))?.[1] ?? "?";
}

// The package's helper for paths is code that keeps to itself whether it wants files with some ending or folders alone. So it is
// asked once, with a made-up folder that holds a file for every word of its tool's list.
const HELPER = /isDangerous:\w+,currentWorkingDirectory:\w+,searchT/;
const madeUp = new Map();
async function path(g, tool) {
  if (!madeUp.has(tool)) {
    const source = readFileSync(join(build, `${files.get(tool)}.js`), "utf8"); // endings stand there as "ts" or as /\.(ts|js)/
    const words = new Set([...source.matchAll(/"([\w.-]{1,30})"|\\\.\(?([\w|]{1,60})/g)].flatMap((m) => m[1] ?? m[2].split("|")));
    madeUp.set(tool, ["folder/", "file", ...[...words].flatMap((w) => [w, `x${w}`, `x.${w}`])].join("\n"));
  }
  const run = async () => ({ stdout: madeUp.get(tool), stderr: "", status: 0 });
  const got = await g.custom([tool, ""], run, { currentWorkingDirectory: "/x", environmentVariables: { HOME: "/x" }, searchTerm: "", isDangerous: false });
  return got.length && got.every((s) => s.name.endsWith("/")) ? "folders" : "filepaths";
}

async function argument(a, tool) {
  const out = {};
  put(out, "n", text(list(a.name)[0]));
  put(out, "d", text(a.description));
  const seen = new Set();
  put(out, "v", list(a.suggestions).map((s) => (typeof s === "string" ? { name: s } : s ?? {})).filter((s) => !s.hidden).flatMap((s) =>
    typed(s).filter((n) => !seen.has(n) && seen.add(n)).map((n) => (text(s.description) ? [n, text(s.description)] : [n]))));
  const gens = list(a.generators).filter((g) => typeof g === "object");
  const kinds = [...list(a.template), ...gens.flatMap((g) => list(g.template))].filter((t) => ["filepaths", "folders"].includes(t));
  const paths = gens.filter((g) => typeof g.custom === "function" && HELPER.test(code(g)));
  put(out, "t", [...new Set([...kinds, ...(await all(paths, (g) => path(g, tool)))])]);
  put(out, "opt", a.isOptional ? 1 : "");
  put(out, "many", a.isVariadic ? 1 : "");
  put(out, "c", a.isCommand ? 1 : "");
  put(out, "danger", a.isDangerous ? 1 : "");
  const looked = gens.filter((g) => !g.template && !paths.includes(g));
  put(out, "l", [...new Set(looked.map((g) => live(g, tool)))]);
  return out;
}

async function option(o, tool) {
  const out = {};
  put(out, "n", names(o.name));
  put(out, "d", text(o.description));
  put(out, "a", await all(list(o.args), (a) => argument(a, tool)));
  put(out, "r", o.isRequired ? 1 : "");
  put(out, "p", o.isPersistent ? 1 : "");
  put(out, "m", o.isRepeatable ? (typeof o.isRepeatable === "number" ? o.isRepeatable : 1) : "");
  put(out, "q", o.requiresEquals || o.requiresSeparator === true ? "=" : name(o.requiresSeparator));
  put(out, "x", names(o.exclusiveOn));
  put(out, "danger", o.isDangerous ? 1 : "");
  return out.n ? out : null;
}

async function node(x, tool, within = []) {
  const out = {};
  if (typeof x.loadSpec === "string" && !within.includes(x.loadSpec)) {
    if (files.has(x.loadSpec)) out.u = x.loadSpec; // goes on as this tool
    else if (!SKIP.has(x.loadSpec.split("/")[0]) && existsSync(join(build, `${x.loadSpec}.js`)))
      Object.assign(out, await node(await spec(x.loadSpec), tool, [...within, x.loadSpec]));
  }
  put(out, "n", names(x.name));
  put(out, "d", text(x.description) || out.d);
  const subs = await all(list(x.subcommands).filter((s) => s && !s.hidden), (s) => node(s, tool, within));
  put(out, "s", subs.filter((s) => s.n));
  put(out, "o", (await all(list(x.options).filter((o) => o && !o.hidden), (o) => option(o, tool))).filter(Boolean));
  put(out, "a", await all(list(x.args).filter(Boolean), (a) => argument(a, tool)));
  put(out, "w", x.parserDirectives?.flagsArePosixNoncompliant ? 1 : "");
  put(out, "danger", x.isDangerous ? 1 : "");
  return out;
}

const spec = async (at) => (await import(pathToFileURL(join(build, `${at}.js`)))).default;
for (const [tool, file] of files) {
  let line;
  try {
    const got = await spec(file);
    line = got && typeof got === "object" && names(got.name).length ? { tool, node: await node(got, tool) } : { tool, error: "no list" };
    // The file's name is the command. Other names in the list are those of a package or of another tool, or the same as R and r.
    if (line.node) line.node.n = [line.node.n.find((n) => n.toLowerCase() === tool) ?? tool];
  } catch (e) {
    line = { tool, error: String(e.message).slice(0, 200) };
  }
  console.log(JSON.stringify(line));
}
