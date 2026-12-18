#!/usr/bin/env node
// UI fidelity gate: score every real VS Code state against its approved mockup (docs/mockups.md).
//
//   node scripts/mockups/fidelity.mjs --real DIR [--out DIR] [--gate 90]
//
// DIR is the output of `scripts/vscode-real-check.mjs ... --regions` (scripts/real-vscode-ci.sh passes it).
// For each state there (<recipe>-<theme>-<shot>), the approved mockup is the same recipe drawn headless
// (scripts/uicheck/run.mjs) from the commit that scripts/mockups/approved.json names for it, at the real
// panel's size and in the theme the real panel had. scripts/mockups/fidelity.py then scores each pair 0-100.
// Exit code 1 if any state scores under the gate or has no mockup. Writes OUT/scores.json and OUT/summary.md,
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
const themeDir = path.join(outDir, "themes");
fs.mkdirSync(themeDir, { recursive: true });
for (const [t, th] of Object.entries(themes)) if (th && th.vars && Object.keys(th.vars).length) fs.writeFileSync(path.join(themeDir, `${t}.json`), JSON.stringify(th, null, 1));

// Which commit each state's mockup comes from.
const approved = JSON.parse(fs.readFileSync(path.join(HERE, "approved.json"), "utf8"));
const shaOf = (s) => (approved.states[`${s.recipe}/${s.shot}`] || {}).sha || approved.default;

// Draw the mockups: one headless run per (commit, panel size), only the recipes that need it.
const groups = new Map();
for (const s of states) {
  const key = `${shaOf(s)}@${s.size.join("x")}`;
  if (!groups.has(key)) groups.set(key, { sha: shaOf(s), size: s.size, recipes: new Set(), themes: new Set() });
  groups.get(key).recipes.add(s.recipe); groups.get(key).themes.add(s.theme);
}
const head = git("rev-parse", "HEAD");
const worktrees = [];
const mockOf = {};  // state -> folder holding its mockup files
for (const [key, g] of groups) {
  let root = ROOT, sha = g.sha;
  try { sha = git("rev-parse", "--verify", `${g.sha}^{commit}`); } catch {
    try { git("fetch", "--quiet", "--depth=1", "origin", g.sha); sha = git("rev-parse", "--verify", `${g.sha}^{commit}`); }
    catch { console.error(`approved commit ${g.sha} not found (git fetch failed): its states get no mockup`); continue; }
  }
  if (sha !== head) {
    root = fs.mkdtempSync(path.join(os.tmpdir(), "mentat-mockup-"));
    fs.rmSync(root, { recursive: true });
    git("worktree", "add", "--quiet", "--detach", root, sha);
    worktrees.push(root);
  }
  const out = path.join(outDir, "mock", key.replace(/[^\w.@-]/g, "_"));
  const recipes = [...g.recipes].map((n) => recipeFile[n]).filter(Boolean);
  console.log(`mockups from ${sha.slice(0, 7)}${sha === head ? " (this checkout)" : ""} at ${g.size.join("x")}: ${recipes.length} recipes`);
  const r = spawnSync("node", [path.join(ROOT, "scripts", "uicheck", "run.mjs"), ...recipes, "--theme", [...g.themes].join(","),
    "--width", String(g.size[0]), "--height", String(g.size[1]), "--regions", "--root", root, "--out", out],
  { stdio: ["ignore", "pipe", "inherit"], encoding: "utf8", env: { ...process.env, MENTAT_UICHECK_THEMES: themeDir } });
  // A failed check in the mockup run is not the gate's business (the uicheck and real-vscode jobs report it);
  // its pictures still count.
  for (const line of (r.stdout || "").split("\n")) if (/^(FAIL|\s+- )/.test(line)) console.log("   mockup " + line.trim());
  for (const s of states) if (`${shaOf(s)}@${s.size.join("x")}` === key) mockOf[s.state] = out;
}
for (const wt of worktrees) { try { git("worktree", "remove", "--force", wt); } catch {} }

// One folder with every state's mockup, then score.
const mockAll = path.join(outDir, "mockups");
fs.mkdirSync(mockAll, { recursive: true });
for (const s of states) for (const ext of [".png", ".regions.json"]) {
  const src = mockOf[s.state] && path.join(mockOf[s.state], s.state + ext);
  if (src && fs.existsSync(src)) fs.copyFileSync(src, path.join(mockAll, s.state + ext));
}
const sc = spawnSync("python3", [path.join(HERE, "fidelity.py"), mockAll, realDir, "--out", path.join(outDir, "scores.json"),
  "--md", path.join(outDir, "summary.md"), "--gate", gate], { stdio: "inherit" });
if (process.env.GITHUB_STEP_SUMMARY && fs.existsSync(path.join(outDir, "summary.md"))) {
  const shas = [...new Set([...groups.values()].map((g) => g.sha.slice(0, 7)))].join(", ");
  fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, `## UI fidelity\n\nMockups from ${shas} (scripts/mockups/approved.json). ` +
    "Gate " + gate + ". How it is scored: docs/mockups.md.\n\n" + fs.readFileSync(path.join(outDir, "summary.md"), "utf8"));
}
process.exit(sc.status ?? 1);
