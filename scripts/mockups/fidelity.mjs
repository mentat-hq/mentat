#!/usr/bin/env node
// UI fidelity gate: score every state of mentat's page against its approved mockup (docs/mockups.md).
//
//   node scripts/uicheck/run.mjs scripts/uicheck/recipes/*.json --regions --out DIR
//   node scripts/mockups/fidelity.mjs --real DIR [--out DIR] [--gate 90]
//
// For each state in DIR (<recipe>-<theme>-<shot>), the approved mockup is the same recipe drawn from the commit that
// scripts/mockups/approved.json names for it, on this machine. scripts/mockups/fidelity.py then scores each pair 0-100.
// Exit code 1 if any state scores under the gate or has no mockup, or if an element of the page (an id in
// its code) shows in no state at all (coverage; exceptions in catalog.json "exempt"). Writes OUT/scores.json and OUT/summary.md,
// and appends the table to $GITHUB_STEP_SUMMARY when set.
import { spawnSync, execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { sideBySide } from "./sidebyside.mjs";
import { idsIn } from "./views.mjs";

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
if (!fs.existsSync(path.join(realDir, "report.json"))) { console.error("usage: fidelity.mjs --real DIR (what run.mjs --regions --out DIR left)"); process.exit(2); }
fs.rmSync(outDir, { recursive: true, force: true });
fs.mkdirSync(outDir, { recursive: true });
const git = (...a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();

// Recipes by name.
const recipeFile = {};
const RECIPES = path.join(ROOT, "scripts", "uicheck", "recipes");
for (const f of fs.readdirSync(RECIPES).filter((f) => f.endsWith(".json"))) {
  const r = JSON.parse(fs.readFileSync(path.join(RECIPES, f), "utf8"));
  recipeFile[r.name || path.basename(f, ".json")] = path.join(RECIPES, f);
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

// Coverage: every element the page's code gives an id must be visible in at least one state, so
// nothing new ships without a mockup. Exceptions live in catalog.json "exempt" ({ id: why }).
const catalog = JSON.parse(fs.readFileSync(path.join(HERE, "catalog.json"), "utf8"));
const exempt = catalog.exempt || {};
const codeIds = idsIn(ROOT);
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
const mockAll = path.join(outDir, "mockups");
fs.mkdirSync(mockAll, { recursive: true });
const score = (out) => spawnSync("python3", [path.join(HERE, "fidelity.py"), mockAll, realDir, "--out", out, "--gate", gate, "--md", path.join(outDir, "summary.md")],
  { stdio: "inherit" });

// Draw the mockups, one run per approved commit, only the recipes that need it. If the commit's page is the same as this
// checkout's, the picture IS the approved look (same code, same machine), so it is used as the mockup and only quality
// defects can cost points. Otherwise the commit is checked out and drawn the same way.
const PAGE = ["src/mentat/page", "src/mentat/webhost.py"];
const groupKey = (s) => `${shaOf(s)}@${s.size.join("x")}`;
const groups = new Map();
for (const s of states) if (!groups.has(groupKey(s))) groups.set(groupKey(s), { sha: shaOf(s), size: s.size });
const worktrees = [];
// Recipes with "sshHosts" need the throwaway Docker ssh hosts (scripts/ssh-test-hosts.sh) while their mockup is
// drawn too. Started only if not up; taken down after.
const sshStarted = [];
const sshUp = (recipes) => {
  for (const f of recipes) {
    let dir = ""; try { dir = JSON.parse(fs.readFileSync(f, "utf8")).sshHosts || ""; } catch {}
    if (!dir || fs.existsSync(path.join(dir, "ssh_config"))) continue;
    const r = spawnSync(path.join(ROOT, "scripts", "ssh-test-hosts.sh"), ["up", dir], { stdio: ["ignore", "inherit", "inherit"] });
    if (r.status === 0) sshStarted.push(dir); else console.error(`ssh test hosts did not start in ${dir}: its recipes' mockups will fail`);
  }
};
const mockOf = {};  // state -> the folder with its mockup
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
  try { execFileSync("git", ["diff", "--quiet", sha, "--", ...PAGE], { cwd: ROOT }); same = true; } catch {}
  if (same) {
    console.log(`mockups from ${sha.slice(0, 7)}: same page as this checkout, its picture is the mockup`);
    for (const s of states) if (mine(s)) { mockOf[s.state] = realDir; sameCode.add(s.state); }
    continue;
  }
  const need = states.filter(mine);
  const needThemes = [...new Set(need.map((s) => s.theme))].join(",");
  const root = fs.mkdtempSync(path.join(scratchBase(), "mentat-mockup-"));
  fs.rmSync(root, { recursive: true });
  git("worktree", "add", "--quiet", "--detach", root, sha);
  worktrees.push(root);
  const out = path.join(outDir, "mock", key.replace(/[^\w.@-]/g, "_"));
  const recipes = [...new Set(need.map((s) => s.recipe))].map((n) => recipeFile[n]).filter(Boolean);
  console.log(`mockups from ${sha.slice(0, 7)}: ${recipes.length} recipes`);
  sshUp(recipes);
  const args = [path.join(ROOT, "scripts", "uicheck", "run.mjs"), ...recipes, "--theme", needThemes,
    "--width", String(g.size[0]), "--height", String(g.size[1]), "--regions", "--root", root, "--out", out];
  const missing = () => need.filter((s) => !fs.existsSync(path.join(out, s.state + ".png"))).map((s) => s.state);
  // A lost browser would score its states 0 as "no mockup": draw the group once more before giving up, and say which are missing.
  for (let attempt = 1; attempt <= 2; attempt++) {
    const r = spawnSync("node", args, { stdio: ["ignore", "pipe", "inherit"], encoding: "utf8", env: { ...process.env, MENTAT_UICHECK_THEMES: themeDir } });
    // A failed check in the mockup run is not the gate's business (uicheck reports it);
    // its pictures still count.
    for (const line of (r.stdout || "").split("\n")) if (/^(FAIL|\s+- )/.test(line)) console.log("   mockup " + line.trim().slice(0, 200));
    const left = missing();
    if (!left.length) break;
    console.error(`   mockup draw ${attempt} from ${sha.slice(0, 7)} left no picture for: ${left.join(", ")}${attempt < 2 ? " (drawing again)" : ""}`);
  }
  for (const s of need) mockOf[s.state] = out;
}
for (const wt of worktrees) { try { git("worktree", "remove", "--force", wt); } catch {} }
for (const dir of sshStarted) spawnSync(path.join(ROOT, "scripts", "ssh-test-hosts.sh"), ["down", dir], { stdio: "ignore" });

// Every mockup in one folder, then score.
for (const s of states) {
  if (!mockOf[s.state]) continue;
  for (const x of [".png", ".regions.json"]) {
    const src = path.join(mockOf[s.state], s.state + x);
    if (fs.existsSync(src)) fs.copyFileSync(src, path.join(mockAll, s.state + x));
  }
}
const sc = score(path.join(outDir, "scores.json"));
let coverage = `\n### Coverage\n\n${codeIds.size} elements with an id; ${shown.size} shown in some state; ${Object.keys(exempt).length} exempt.\n`;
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

// Mockup | actual | changed areas pictures for the states under the gate.
const scoresPath = path.join(outDir, "scores.json");
if (fs.existsSync(scoresPath)) {
  const rows = JSON.parse(fs.readFileSync(scoresPath, "utf8")).states;
  const floor1 = (x) => Math.floor(x * 10) / 10;
  const bad = rows.filter((r) => r.score < Number(gate));
  const sbs = path.join(outDir, "side-by-side");
  for (const r of bad) {
    const m = path.join(mockAll, r.state + ".png"), a = path.join(realDir, r.state + ".png");
    if (!fs.existsSync(m) || !fs.existsSync(a)) continue;
    fs.mkdirSync(sbs, { recursive: true });
    try { sideBySide(m, a, path.join(sbs, r.state + ".png")); } catch (e) { console.error(`no side-by-side picture for ${r.state}: ${e.message}`); }
  }
}
process.exit(uncovered.length ? 1 : (sc.status ?? 1));
