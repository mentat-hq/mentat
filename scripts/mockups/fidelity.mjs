#!/usr/bin/env node
// UI fidelity gate: score every real VS Code state against its approved mockup (docs/mockups.md).
//
//   node scripts/mockups/fidelity.mjs --real DIR [--out DIR] [--gate 90] [--engine real|headless]
//
// DIR is the output of `scripts/vscode-real-check.mjs ... --regions` (scripts/real-vscode-ci.sh passes it).
// For each state there (<recipe>-<theme>-<shot>), the approved mockup is the same recipe drawn from the
// commit that scripts/mockups/approved.json names for it, in real VS Code (or headless at the real panel's
// size and theme with --engine headless). scripts/mockups/fidelity.py then scores each pair 0-100.
// Exit code 1 if any state scores under the gate or has no mockup, or if an element of the panel (an id in
// its code) shows in no state at all (coverage; exceptions in catalog.json "exempt"). Writes OUT/scores.json and OUT/summary.md,
// and appends the table to $GITHUB_STEP_SUMMARY when set.
import { spawnSync, execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const HERE = path.dirname(new URL(import.meta.url).pathname);
const ROOT = path.resolve(HERE, "..", "..");
const argv = process.argv.slice(2);
const opt = (name, dflt) => { const i = argv.indexOf(name); if (i < 0) return dflt; const v = argv[i + 1]; argv.splice(i, 2); return v; };
const realDir = path.resolve(opt("--real", ""));
const outDir = path.resolve(opt("--out", path.join(os.tmpdir(), "mentat-fidelity")));
const gate = opt("--gate", "90");
const engine = opt("--engine", "real");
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
const uncovered = [...codeIds].filter((id) => !shown.has(id) && !exempt[id] && !/^m-?tip/.test(id)).sort();
const staleExempt = Object.keys(exempt).filter((id) => !codeIds.has(id));
const themeDir = path.join(outDir, "themes");
fs.mkdirSync(themeDir, { recursive: true });
for (const [t, th] of Object.entries(themes)) if (th && th.vars && Object.keys(th.vars).length) fs.writeFileSync(path.join(themeDir, `${t}.json`), JSON.stringify(th, null, 1));

// Which commit each state's mockup comes from.
const approved = JSON.parse(fs.readFileSync(path.join(HERE, "approved.json"), "utf8"));
const shaOf = (s) => (approved.states[`${s.recipe}/${s.shot}`] || {}).sha || approved.default;

// Draw the mockups, one run per approved commit, only the recipes that need it. If the commit's
// vscode-extension/ is the same as this checkout's, the real render IS the approved look (same code, same
// machine), so it is used as the mockup and only quality defects can cost points. Otherwise the commit is
// checked out and drawn the same way: real VS Code (default), or headless Chromium with --engine headless
// (quicker, but its fonts and layout differ a little from VS Code's).
const groups = new Map();
for (const s of states) {
  const key = engine === "headless" ? `${shaOf(s)}@${s.size.join("x")}` : shaOf(s);
  if (!groups.has(key)) groups.set(key, { sha: shaOf(s), size: s.size, recipes: new Set(), themes: new Set() });
  groups.get(key).recipes.add(s.recipe); groups.get(key).themes.add(s.theme);
}
const groupKey = (s) => (engine === "headless" ? `${shaOf(s)}@${s.size.join("x")}` : shaOf(s));
const worktrees = [];
const mockOf = {};  // state -> { dir, png suffix }
const sameCode = new Set();
for (const [key, g] of groups) {
  let sha = g.sha;
  try { sha = git("rev-parse", "--verify", `${g.sha}^{commit}`); } catch {
    try { git("fetch", "--quiet", "--depth=1", "origin", g.sha); sha = git("rev-parse", "--verify", `${g.sha}^{commit}`); }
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
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "mentat-mockup-"));
  fs.rmSync(root, { recursive: true });
  git("worktree", "add", "--quiet", "--detach", root, sha);
  worktrees.push(root);
  const out = path.join(outDir, "mock", key.replace(/[^\w.@-]/g, "_"));
  const recipes = [...g.recipes].map((n) => recipeFile[n]).filter(Boolean);
  console.log(`mockups from ${sha.slice(0, 7)} (${engine}): ${recipes.length} recipes`);
  const args = engine === "headless"
    ? [path.join(ROOT, "scripts", "uicheck", "run.mjs"), ...recipes, "--theme", [...g.themes].join(","),
      "--width", String(g.size[0]), "--height", String(g.size[1]), "--regions", "--root", root, "--out", out]
    : [path.join(ROOT, "scripts", "vscode-real-check.mjs"), ...recipes, "--theme", [...g.themes].join(","),
      "--ext", path.join(root, "vscode-extension"), "--regions", "--out", out];
  const r = spawnSync("node", args, { stdio: ["ignore", "pipe", "inherit"], encoding: "utf8", env: { ...process.env, MENTAT_UICHECK_THEMES: themeDir } });
  // A failed check in the mockup run is not the gate's business (the uicheck and real-vscode jobs report it);
  // its pictures still count.
  for (const line of (r.stdout || "").split("\n")) if (/^(FAIL|\s+- )/.test(line)) console.log("   mockup " + line.trim().slice(0, 200));
  for (const s of states) if (mine(s)) mockOf[s.state] = { dir: out, png: engine === "headless" ? ".png" : ".panel.png" };
}
for (const wt of worktrees) { try { git("worktree", "remove", "--force", wt); } catch {} }

// One folder with every state's mockup, then score.
const mockAll = path.join(outDir, "mockups");
fs.mkdirSync(mockAll, { recursive: true });
for (const s of states) {
  const m = mockOf[s.state];
  if (!m) continue;
  for (const [from, to] of [[m.png, ".png"], [".regions.json", ".regions.json"]]) {
    const src = path.join(m.dir, s.state + from);
    if (fs.existsSync(src)) fs.copyFileSync(src, path.join(mockAll, s.state + to));
  }
}
const sc = spawnSync("python3", [path.join(HERE, "fidelity.py"), mockAll, realDir, "--out", path.join(outDir, "scores.json"),
  "--md", path.join(outDir, "summary.md"), "--gate", gate], { stdio: "inherit" });
let coverage = `\n### Coverage\n\n${codeIds.size} panel elements with an id; ${shown.size} shown in some state; ${Object.keys(exempt).length} exempt.\n`;
if (uncovered.length) coverage += `\nFAIL: shown in no state (add a recipe shot to scripts/uicheck/recipes, or an "exempt" reason in scripts/mockups/catalog.json): ${uncovered.map((i) => "`#" + i + "`").join(", ")}\n`;
if (staleExempt.length) coverage += `\nNote: exempt ids no longer in the code: ${staleExempt.join(", ")}\n`;
console.log(coverage);
fs.appendFileSync(path.join(outDir, "summary.md"), coverage);
if (process.env.GITHUB_STEP_SUMMARY && fs.existsSync(path.join(outDir, "summary.md"))) {
  const shas = [...new Set([...groups.values()].map((g) => g.sha.slice(0, 7)))].join(", ");
  fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, `## UI fidelity\n\nMockups from ${shas} (scripts/mockups/approved.json)` +
    (sameCode.size ? `; ${sameCode.size} states have the approved commit's UI code, so only quality defects count there` : "") + ". " +
    "Gate " + gate + ". How it is scored: docs/mockups.md.\n\n" + fs.readFileSync(path.join(outDir, "summary.md"), "utf8"));
}
process.exit(uncovered.length ? 1 : (sc.status ?? 1));
