#!/usr/bin/env node
// UI fidelity gate: score every real VS Code state against its approved mockup (docs/mockups.md).
//
//   node scripts/mockups/fidelity.mjs --real DIR [--out DIR] [--gate 90] [--engine real|headless]
//                                     [--draw-only | --mockups DIR] [--cache DIR --vscode VERSION]
//
// DIR is the output of `scripts/vscode-real-check.mjs ... --regions` (scripts/real-vscode-ci.sh passes it).
// For each state there (<recipe>-<theme>-<shot>), the approved mockup is the same recipe drawn from the
// commit that scripts/mockups/approved.json names for it, in real VS Code (or headless at the real panel's
// size and theme with --engine headless). scripts/mockups/fidelity.py then scores each pair 0-100.
// Exit code 1 if any state scores under the gate or has no mockup, or if an element of the panel (an id in
// its code) shows in no state at all (coverage; exceptions in catalog.json "exempt"). Writes OUT/scores.json and OUT/summary.md,
// and appends the table to $GITHUB_STEP_SUMMARY when set.
// CI splits the work across parallel jobs: each shard draws its own states' mockups with --draw-only (writes
// OUT/mockups and OUT/mockups/meta-*.json, no scoring), then one job merges every shard's real and mockup
// folders and scores them all together with --mockups DIR (no drawing). Same states, same scores, same gate.
// --cache keeps drawn mockups between runs, one file pair per state. Drawing takes a state from it only if that
// picture passes the gate against the real one, and draws the rest, so an outdated picture can cost time but
// never turn a run red. Scoring with --mockups fills it again, only after everything passed.
import { spawnSync, execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const HERE = path.dirname(new URL(import.meta.url).pathname);
const ROOT = path.resolve(HERE, "..", "..");
const argv = process.argv.slice(2);
const opt = (name, dflt) => { const i = argv.indexOf(name); if (i < 0) return dflt; const v = argv[i + 1]; argv.splice(i, 2); return v; };
const realDir = path.resolve(opt("--real", ""));
const outDir = path.resolve(opt("--out", path.join(os.tmpdir(), "mentat-fidelity")));
// Scratch folders go on disk when /tmp is RAM (tmpfs): on Dec 18 /tmp held 9 GB of RAM when the PC froze.
function scratchBase() {
  const t = os.tmpdir();
  if (process.platform !== "linux" || process.env.TMPDIR) return t;
  let ram = false;
  try { ram = fs.readFileSync("/proc/mounts", "utf8").split("\n").some((l) => { const f = l.split(" "); return f[1] === t && f[2] === "tmpfs"; }); } catch {}
  if (!ram) return t;
  const d = path.join(os.homedir(), ".cache", "mentat", "tmp");
  fs.mkdirSync(d, { recursive: true });
  return d;
}
const gate = opt("--gate", "90");
const engine = opt("--engine", "real");
const mockIn = opt("--mockups", "");
const vscodeVersion = opt("--vscode", "");
const cacheDir = (() => { const d = opt("--cache", ""); return d && /^\d+\.\d+\.\d+$/.test(vscodeVersion) ? path.resolve(d) : ""; })();
const drawOnly = (() => { const i = argv.indexOf("--draw-only"); if (i < 0) return false; argv.splice(i, 1); return true; })();
if (!fs.existsSync(path.join(realDir, "report.json"))) { console.error("usage: fidelity.mjs --real DIR (a vscode-real-check --regions output folder)"); process.exit(2); }
fs.rmSync(outDir, { recursive: true, force: true });
fs.mkdirSync(outDir, { recursive: true });
const git = (...a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();

// Recipes by name.
const recipeFile = {};
for (const d of ["scripts/uicheck/recipes", "scripts/uicheck/real"])
  for (const f of fs.readdirSync(path.join(ROOT, d)).filter((f) => f.endsWith(".json"))) {
    const r = JSON.parse(fs.readFileSync(path.join(ROOT, d, f), "utf8"));
    recipeFile[r.name || path.basename(f, ".json")] = path.join(ROOT, d, f);
  }

// States from the real run, and the theme and panel size each theme had.
const report = JSON.parse(fs.readFileSync(path.join(realDir, "report.json"), "utf8"));
const states = [];  // { state, recipe, theme, shot, size }
const themes = {};
for (const r of report) {
  for (const f of fs.readdirSync(realDir).filter((f) => f.startsWith(`${r.recipe}-${r.theme}-`) && f.endsWith(".regions.json"))) {
    const state = f.slice(0, -".regions.json".length);
    const shot = state.slice(`${r.recipe}-${r.theme}-`.length);
    const reg = JSON.parse(fs.readFileSync(path.join(realDir, f), "utf8"));
    themes[r.theme] ||= reg.theme;
    states.push({ state, recipe: r.recipe, theme: r.theme, shot, size: [reg.w, reg.h] });
  }
}
if (!states.length) { console.error(`no states with regions in ${realDir}`); process.exit(1); }

// Coverage: every element the panel's code gives an id must be visible in at least one real state, so
// nothing new ships without a mockup. Exceptions live in catalog.json "exempt" ({ id: why }).
const catalog = JSON.parse(fs.readFileSync(path.join(HERE, "catalog.json"), "utf8"));
const exempt = catalog.exempt || {};
const codeIds = new Set();
for (const f of ["panel.html", "panel.js", "chatview.js", "rail.js"]) {
  const p = path.join(ROOT, "vscode-extension", "media", f);
  if (!fs.existsSync(p)) continue;
  const src = fs.readFileSync(p, "utf8");
  for (const m of src.matchAll(/\bid="([A-Za-z][\w-]*)"|\.id\s*=\s*"([A-Za-z][\w-]*)"/g)) codeIds.add(m[1] || m[2]);
}
const shown = new Set();
for (const s of states)
  for (const r of JSON.parse(fs.readFileSync(path.join(realDir, s.state + ".regions.json"), "utf8")).regions)
    if (r.name.startsWith("#")) shown.add(r.name.slice(1));
const uncovered = [...codeIds].filter((id) => !shown.has(id) && !exempt[id] && !/^m-?tip/i.test(id)).sort();
const staleExempt = Object.keys(exempt).filter((id) => !codeIds.has(id));
const themeDir = path.join(outDir, "themes");
fs.mkdirSync(themeDir, { recursive: true });
for (const [t, th] of Object.entries(themes)) if (th && th.vars && Object.keys(th.vars).length) fs.writeFileSync(path.join(themeDir, `${t}.json`), JSON.stringify(th, null, 1));

// Which commit each state's mockup comes from.
const approved = JSON.parse(fs.readFileSync(path.join(HERE, "approved.json"), "utf8"));
const shaOf = (s) => (approved.states[`${s.recipe}/${s.shot}`] || {}).sha || approved.default;

// One folder with every state's mockup.
const mockAll = mockIn ? path.resolve(mockIn) : path.join(outDir, "mockups");
fs.mkdirSync(mockAll, { recursive: true });
const score = (out, ...more) => spawnSync("python3", [path.join(HERE, "fidelity.py"), mockAll, realDir, "--out", out, "--gate", gate, ...more],
  { stdio: more.length ? "inherit" : "ignore" });

// The cache's name for a state: its approved commit, its recipe, and everything of this checkout and machine that
// draws it. The panel and the agent both come from the approved commit, so this checkout's src doesn't matter.
const cacheParts = [".png", ".regions.json"];
const drawCode = createHash("sha256").update(process.env.ImageVersion || "");  // GitHub's runner image: its fonts
if (cacheDir) for (const f of git("ls-files", "--", "scripts/vscode-real-check.mjs", "scripts/mockups/regions.mjs", "scripts/uicheck/fake_ollama.py", "scripts/uicheck/run.mjs", "scripts/uicheck/engine_env.mjs",
  "scripts/uicheck/serve.py", "scripts/uicheck/real/stubs", "scripts/ssh-test-hosts.sh", "tests/ssh_hosts").split("\n").filter(Boolean)) drawCode.update(f).update(fs.readFileSync(path.join(ROOT, f)));
const drawnBy = drawCode.digest("hex");
const cacheName = (s) => path.join(cacheDir, `${s.state}.` + createHash("sha256")
  .update(JSON.stringify([vscodeVersion, engine, drawnBy, shaOf(s), s.size, fs.readFileSync(recipeFile[s.recipe], "utf8")])).digest("hex").slice(0, 16));
const cached = new Set();
if (cacheDir && !mockIn) {
  const have = states.filter((s) => recipeFile[s.recipe] && cacheParts.every((x) => fs.existsSync(cacheName(s) + x)));
  for (const s of have) for (const x of cacheParts) fs.copyFileSync(cacheName(s) + x, path.join(mockAll, s.state + x));
  if (have.length) {
    const file = path.join(outDir, "cached.json");
    score(file);
    let rows = []; try { rows = JSON.parse(fs.readFileSync(file, "utf8")).states; } catch {}
    const pass = new Set(rows.filter((r) => r.score >= Number(gate)).map((r) => r.state));
    for (const s of have) if (pass.has(s.state)) cached.add(s.state); else for (const x of cacheParts) fs.rmSync(path.join(mockAll, s.state + x));
  }
  console.log(`mockups from the cache: ${cached.size} of ${states.length} states (${have.length - cached.size} outdated or failing, drawn again)`);
}

// Draw the mockups, one run per approved commit, only the recipes that need it. If the commit's
// vscode-extension/ is the same as this checkout's, the real render IS the approved look (same code, same
// machine), so it is used as the mockup and only quality defects can cost points. Otherwise the commit is
// checked out and drawn the same way: real VS Code (default), or headless Chromium with --engine headless
// (quicker, but its fonts and layout differ a little from VS Code's).
const groups = new Map();
for (const s of mockIn ? [] : states) {
  const key = engine === "headless" ? `${shaOf(s)}@${s.size.join("x")}` : shaOf(s);
  if (!groups.has(key)) groups.set(key, { sha: shaOf(s), size: s.size });
}
const groupKey = (s) => (engine === "headless" ? `${shaOf(s)}@${s.size.join("x")}` : shaOf(s));
const worktrees = [];
// Recipes with "sshHosts" need the throwaway Docker ssh hosts (scripts/ssh-test-hosts.sh) while their mockup is
// drawn too. The real run (scripts/real-vscode-ci.sh) takes its hosts down when it ends, so without this every
// ssh state of a PR that touches vscode-extension/ got "no mockup". Started only if not up; taken down after.
const sshStarted = [];
const sshUp = (recipes) => {
  for (const f of recipes) {
    let dir = ""; try { dir = JSON.parse(fs.readFileSync(f, "utf8")).sshHosts || ""; } catch {}
    if (!dir || fs.existsSync(path.join(dir, "ssh_config"))) continue;
    const r = spawnSync(path.join(ROOT, "scripts", "ssh-test-hosts.sh"), ["up", dir], { stdio: ["ignore", "inherit", "inherit"] });
    if (r.status === 0) sshStarted.push(dir); else console.error(`ssh test hosts did not start in ${dir}: its recipes' mockups will fail`);
  }
};
const mockOf = {};  // state -> { dir, png suffix }
const sameCode = new Set();
for (const [key, g] of groups) {
  let sha = g.sha;
  try { sha = git("rev-parse", "--verify", `${g.sha}^{commit}`); } catch {
    // Retried: one failed connection to github.com once left every state of a run with no mockup (score 0).
    const fetch = () => { for (let i = 1; ; i++) { try { return git("fetch", "--quiet", "--depth=1", "origin", g.sha); }
      catch (e) { if (i >= 4) throw e; console.error(`git fetch failed (try ${i}), retrying`); execFileSync("sleep", [String(i * 10)]); } } };
    try { fetch(); sha = git("rev-parse", "--verify", `${g.sha}^{commit}`); }
    catch { console.error(`approved commit ${g.sha} not found (git fetch failed): its states get no mockup`); continue; }
  }
  const mine = (s) => groupKey(s) === key;
  let same = false;
  try { execFileSync("git", ["diff", "--quiet", sha, "--", "vscode-extension"], { cwd: ROOT }); same = engine !== "headless"; } catch {}
  if (same) {
    console.log(`mockups from ${sha.slice(0, 7)}: same vscode-extension/ as this checkout, the real render is the mockup`);
    for (const s of states) if (mine(s)) { mockOf[s.state] = { dir: realDir, png: ".panel.png" }; sameCode.add(s.state); }
    continue;
  }
  const need = states.filter((s) => mine(s) && !cached.has(s.state));
  if (!need.length) continue;
  const needThemes = [...new Set(need.map((s) => s.theme))].join(",");
  const root = fs.mkdtempSync(path.join(scratchBase(), "mentat-mockup-"));
  fs.rmSync(root, { recursive: true });
  git("worktree", "add", "--quiet", "--detach", root, sha);
  worktrees.push(root);
  const out = path.join(outDir, "mock", key.replace(/[^\w.@-]/g, "_"));
  const recipes = [...new Set(need.map((s) => s.recipe))].map((n) => recipeFile[n]).filter(Boolean);
  console.log(`mockups from ${sha.slice(0, 7)} (${engine}): ${recipes.length} recipes`);
  sshUp(recipes);
  const args = engine === "headless"
    ? [path.join(ROOT, "scripts", "uicheck", "run.mjs"), ...recipes, "--theme", needThemes,
      "--width", String(g.size[0]), "--height", String(g.size[1]), "--regions", "--root", root, "--out", out]
    : [path.join(ROOT, "scripts", "vscode-real-check.mjs"), ...recipes, "--theme", needThemes,
      "--ext", path.join(root, "vscode-extension"), "--regions", "--out", out];
  const png = engine === "headless" ? ".png" : ".panel.png";
  const missing = () => need.filter((s) => !fs.existsSync(path.join(out, s.state + png))).map((s) => s.state);
  // A real VS Code draw sometimes loses a window (e.g. "settings frame not found"): its states would score 0 as
  // "no mockup". Draw the group once more before giving up, and say which states are still missing.
  for (let attempt = 1; attempt <= 2; attempt++) {
    const r = spawnSync("node", args, { stdio: ["ignore", "pipe", "inherit"], encoding: "utf8", env: { ...process.env, MENTAT_UICHECK_THEMES: themeDir } });
    // A failed check in the mockup run is not the gate's business (the uicheck and real-vscode jobs report it);
    // its pictures still count.
    for (const line of (r.stdout || "").split("\n")) if (/^(FAIL|\s+- )/.test(line)) console.log("   mockup " + line.trim().slice(0, 200));
    const left = missing();
    if (!left.length) break;
    console.error(`   mockup draw ${attempt} from ${sha.slice(0, 7)} left no picture for: ${left.join(", ")}${attempt < 2 ? " (drawing again)" : ""}`);
  }
  for (const s of need) mockOf[s.state] = { dir: out, png };
}
for (const wt of worktrees) { try { git("worktree", "remove", "--force", wt); } catch {} }
for (const dir of sshStarted) spawnSync(path.join(ROOT, "scripts", "ssh-test-hosts.sh"), ["down", dir], { stdio: "ignore" });

// Every drawn mockup joins the cached ones, then score.
for (const s of mockIn ? [] : states) {
  const m = mockOf[s.state];
  if (!m) continue;
  for (const [from, to] of [[m.png, ".png"], [".regions.json", ".regions.json"]]) {
    const src = path.join(m.dir, s.state + from);
    if (fs.existsSync(src)) fs.copyFileSync(src, path.join(mockAll, s.state + to));
  }
}
// Which commits the mockups came from, kept beside them so the merging job can name them in the summary.
const meta = { shas: [...new Set([...groups.values()].map((g) => g.sha.slice(0, 7)))], sameCode: [...sameCode], cached: [...cached].filter((x) => !sameCode.has(x)).length };
if (!mockIn) fs.writeFileSync(path.join(mockAll, `meta-${process.pid}.json`), JSON.stringify(meta));
else for (const f of fs.readdirSync(mockAll).filter((f) => /^meta-.*\.json$/.test(f))) {
  const m = JSON.parse(fs.readFileSync(path.join(mockAll, f), "utf8"));
  meta.shas.push(...m.shas.filter((x) => !meta.shas.includes(x))); for (const x of m.sameCode) sameCode.add(x); meta.cached += m.cached || 0;
}
if (drawOnly) { console.log(`drew mockups for ${states.length} states into ${mockAll} (--draw-only: not scored)`); process.exit(0); }
const sc = score(path.join(outDir, "scores.json"), "--md", path.join(outDir, "summary.md"));
let coverage = `\n### Coverage\n\n${codeIds.size} panel elements with an id; ${shown.size} shown in some state; ${Object.keys(exempt).length} exempt.\n`;
if (uncovered.length) coverage += `\nFAIL: shown in no state (add a recipe shot to scripts/uicheck/recipes, or an "exempt" reason in scripts/mockups/catalog.json): ${uncovered.map((i) => "`#" + i + "`").join(", ")}\n`;
if (staleExempt.length) coverage += `\nNote: exempt ids no longer in the code: ${staleExempt.join(", ")}\n`;
console.log(coverage);
fs.appendFileSync(path.join(outDir, "summary.md"), coverage);
if (process.env.GITHUB_STEP_SUMMARY && fs.existsSync(path.join(outDir, "summary.md"))) {
  const shas = meta.shas.join(", ");
  fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, `## UI fidelity\n\nMockups from ${shas} (scripts/mockups/approved.json)` +
    (sameCode.size ? `; ${sameCode.size} states have the approved commit's UI code, so only quality defects count there` : "") + (meta.cached ? `; ${meta.cached} mockups reused from an earlier run` : "") + ". " +
    "Gate " + gate + ". How it is scored: docs/mockups.md.\n\n" + fs.readFileSync(path.join(outDir, "summary.md"), "utf8"));
}

// Reports beside the job summary: mockup | actual | diff pictures for states under the gate (in the
// artifact), comment.md for the sticky PR comment, and history.json, one line of scores.jsonl on the
// fidelity-history branch per merge to main (.github/workflows/real-vscode.yml).
const scoresPath = path.join(outDir, "scores.json");
if (fs.existsSync(scoresPath)) {
  const rows = JSON.parse(fs.readFileSync(scoresPath, "utf8")).states;
  const floor1 = (x) => Math.floor(x * 10) / 10;
  const bad = rows.filter((r) => r.score < Number(gate));
  const sbs = path.join(outDir, "side-by-side");
  for (const r of bad) {
    const m = path.join(mockAll, r.state + ".png"), a = path.join(realDir, r.state + ".panel.png");
    if (!fs.existsSync(m) || !fs.existsSync(a)) continue;
    fs.mkdirSync(sbs, { recursive: true });
    spawnSync("python3", [path.join(HERE, "sidebyside.py"), m, a, path.join(sbs, r.state + ".png")], { stdio: "inherit" });
  }
  const run = process.env.GITHUB_RUN_ID ? `${process.env.GITHUB_SERVER_URL}/${process.env.GITHUB_REPOSITORY}/actions/runs/${process.env.GITHUB_RUN_ID}` : "";
  const worst = (r) => (r.worst && r.worst[0] ? `\`${r.worst[0].name}\` ${r.worst[0].off_px}px dE ${r.worst[0].dE}` : r.error || "");
  const row = (r) => `| ${r.state} | ${r.score < Number(gate) ? "**" + floor1(r.score) + "**" : floor1(r.score)} | ${(r.defects || []).length} | ${worst(r)} |`;
  const min = rows.length ? Math.min(...rows.map((r) => r.score)) : 0;
  const mean = rows.length ? rows.reduce((t, r) => t + r.score, 0) / rows.length : 0;
  const ok = !bad.length && !uncovered.length;
  let c = `<!-- mentat-ui-fidelity -->\n### UI fidelity: ${ok ? "pass" : "FAIL"}\n\n`
    + `${rows.length - bad.length}/${rows.length} states at ${gate}+, lowest ${floor1(min)}, mean ${floor1(mean)}. `
    + `Coverage: ${uncovered.length ? "**" + uncovered.length + " element(s) in no state**: " + uncovered.map((i) => "`#" + i + "`").join(", ") : "every panel element shows in some state"}.\n\n`;
  const list = bad.length ? bad : [...rows].sort((x, y) => x.score - y.score).slice(0, 8);
  c += `${bad.length ? "Under the gate" : "Lowest states"}:\n\n| State | Score | Defects | Worst region |\n|---|---|---|---|\n${list.map(row).join("\n")}\n\n`;
  if (bad.length) c += "Mockup | actual | diff pictures: `fidelity/side-by-side/` in the run's real-vscode-screenshots artifact.\n";
  c += (run ? `Full table: [job summary](${run}). ` : "") + "How it is scored: docs/mockups.md.\n";
  fs.writeFileSync(path.join(outDir, "comment.md"), c);
  let sha = ""; try { sha = git("rev-parse", "HEAD"); } catch {}
  fs.writeFileSync(path.join(outDir, "history.json"), JSON.stringify({ sha, time: new Date().toISOString(), gate: Number(gate),
    states: rows.length, pass: rows.length - bad.length, min: floor1(min), mean: floor1(mean), uncovered,
    scores: Object.fromEntries(rows.map((r) => [r.state, floor1(r.score)])) }));
}
// Every state passed: the drawn mockups are the cache now, and nothing older. Not the real renders that stood in for
// a mockup (sameCode): they ran this checkout's agent. A failure here costs the next run time, never this one its pass.
if (cacheDir && mockIn && sc.status === 0) try {
  fs.rmSync(cacheDir, { recursive: true, force: true });
  fs.mkdirSync(cacheDir, { recursive: true });
  for (const s of states) if (!sameCode.has(s.state)) for (const x of cacheParts) fs.copyFileSync(path.join(mockAll, s.state + x), cacheName(s) + x);
} catch (e) { console.error(`mockup cache not kept: ${e.message}`); fs.rmSync(cacheDir, { recursive: true, force: true }); }
process.exit(uncovered.length ? 1 : (sc.status ?? 1));
