#!/usr/bin/env node
// Build the UI mockup gallery: every state of the mentat panel, drawn from the real panel code with the
// fake model (scripts/uicheck/run.mjs), in dark and light, at several panel widths, as one HTML page.
// See docs/mockups.md.
//
//   node scripts/mockups/build.mjs [--out DIR] [--widths 300,420,640] [--jobs 3] [--only a,b] [--fidelity scores.json]
//
// States: every `shot` of every recipe in scripts/uicheck/recipes and scripts/uicheck/real (not "real": true,
// those need Ollama), plus proposals in scripts/mockups/proposals (marked "proposal"). Grouped and named by
// scripts/mockups/catalog.json. Output: DIR/index.html + DIR/img/*.webp (one picture per state and theme,
// the widths side by side). --fidelity adds each state's score from scripts/mockups/fidelity.mjs.
// Needs Chrome/Chromium (as uicheck does), python3 and Pillow.
import { spawn, execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const HERE = path.dirname(new URL(import.meta.url).pathname);
const ROOT = path.resolve(HERE, "..", "..");
const argv = process.argv.slice(2);
const opt = (name, dflt) => { const i = argv.indexOf(name); if (i < 0) return dflt; const v = argv[i + 1]; argv.splice(i, 2); return v; };
const outDir = path.resolve(opt("--out", path.join(os.tmpdir(), "mentat-gallery")));
const widths = opt("--widths", "300,420,640").split(",").map(Number);
const jobs = Number(opt("--jobs", "3"));
const only = opt("--only", "").split(",").filter(Boolean);
const fidFile = opt("--fidelity", "");

// ---------- recipes ----------
const recipes = [];
for (const [dir, kind] of [["scripts/uicheck/recipes", "state"], ["scripts/uicheck/real", "state"], ["scripts/mockups/proposals", "proposal"]]) {
  const d = path.join(ROOT, dir);
  if (!fs.existsSync(d)) continue;
  for (const f of fs.readdirSync(d).filter((f) => f.endsWith(".json")).sort()) {
    const r = JSON.parse(fs.readFileSync(path.join(d, f), "utf8"));
    r.name ||= path.basename(f, ".json");
    if (r.real || (only.length && !only.includes(r.name))) continue;
    if (!(r.steps || []).some((s) => "shot" in s)) continue;
    recipes.push({ file: path.join(d, f), recipe: r, kind });
  }
}
console.log(`${recipes.length} recipes, widths ${widths.join(", ")}, dark and light, ${jobs} at a time`);

// ---------- draw ----------
fs.rmSync(outDir, { recursive: true, force: true });
const raw = path.join(outDir, "raw");
fs.mkdirSync(path.join(outDir, "img"), { recursive: true });
// Recipes with "engine": "real" (the Settings tab, the view title: things run.mjs's fake host has no copy of)
// are drawn in real VS Code by vscode-real-check.mjs, at VS Code's default sidebar width, one window each.
const realOnes = recipes.filter((r) => r.recipe.engine === "real").map((r) => r.file);
const fakeOnes = recipes.filter((r) => r.recipe.engine !== "real").map((r) => r.file);
const chunks = Array.from({ length: Math.min(jobs, fakeOnes.length) }, () => []);
fakeOnes.forEach((f, i) => chunks[i % chunks.length].push(f));
const runChunk = (files, i) => new Promise((resolve) => {
  const p = spawn("node", [path.join(ROOT, "scripts/uicheck/run.mjs"), ...files, "--theme", "dark,light",
    "--width", widths.join(","), "--out", path.join(raw, String(i))], { stdio: ["ignore", "pipe", "inherit"] });
  p.stdout.on("data", (d) => process.stdout.write(d.toString().split("\n").filter((l) => /^(PASS|FAIL)/.test(l)).map((l) => l + "\n").join("")));
  p.on("close", () => resolve());
});
const runReal = (files) => new Promise((resolve) => {
  if (!files.length) return resolve();
  const p = spawn("node", [path.join(ROOT, "scripts/vscode-real-check.mjs"), ...files, "--theme", "dark,light",
    "--out", path.join(raw, "real")], { stdio: ["ignore", "pipe", "inherit"] });
  p.stdout.on("data", (d) => process.stdout.write(d.toString().split("\n").filter((l) => /^(PASS|FAIL)/.test(l)).map((l) => l + "\n").join("")));
  p.on("close", () => resolve());
});
await Promise.all([...chunks.map(runChunk), runReal(realOnes)]);
const results = chunks.flatMap((_, i) => { try { return JSON.parse(fs.readFileSync(path.join(raw, String(i), "report.json"), "utf8")); } catch { return []; } })
  .concat((() => { try { return JSON.parse(fs.readFileSync(path.join(raw, "real", "report.json"), "utf8")).map((x) => ({ ...x, width: "real" })); } catch { return []; } })());

// Every picture says which build it shows: the commit, and whether files were changed on top of it.
let commit = "";
try { commit = execFileSync("git", ["rev-parse", "--short", "HEAD"], { cwd: ROOT, encoding: "utf8" }).trim(); } catch {}
let label = commit && `mentat ${commit}`;
try { if (execFileSync("git", ["status", "--porcelain", "--", "vscode-extension", "scripts"], { cwd: ROOT, encoding: "utf8" }).trim()) label += " + uncommitted changes"; } catch {}

// ---------- states ----------
const catalog = JSON.parse(fs.readFileSync(path.join(HERE, "catalog.json"), "utf8"));
const groupOf = {};
catalog.groups.forEach((g, gi) => g.recipes.forEach((n, ri) => { groupOf[n] = [gi, ri]; }));
const fid = fidFile && fs.existsSync(fidFile) ? JSON.parse(fs.readFileSync(fidFile, "utf8")).states : [];
const fidOf = Object.fromEntries(fid.map((s) => [s.state, s]));
const human = (s) => s.replace(/[-_]+/g, " ").replace(/^./, (c) => c.toUpperCase());
const states = [];
for (const { recipe: r, kind } of recipes) {
  const shotNames = (r.steps || []).filter((s) => "shot" in s && !s.crop).map((s) => s.shot);
  for (const [si, shot] of shotNames.entries()) {
    const st = { id: `${r.name}--${shot}`.replace(/[^\w-]+/g, "-"), recipe: r.name, shot, kind,
      title: catalog.titles[`${r.name}/${shot}`] || `${human(r.name)}: ${shot.replace(/[-_]+/g, " ")}`,
      about: si === 0 ? (typeof r.proposal === "object" ? r.proposal.about : r.about) || "" : "",
      group: kind === "proposal" ? "Proposals" : (groupOf[r.name] ? catalog.groups[groupOf[r.name][0]].name : "More"),
      order: kind === "proposal" ? [998, 0, si] : groupOf[r.name] ? [...groupOf[r.name], si] : [997, 0, si],
      widths: r.engine === "real" ? ["real"] : r.width ? [r.width] : widths, img: {}, failed: {}, fidelity: {} };
    for (const theme of ["dark", "light"]) {
      const files = st.widths.map((w) => results.find((x) => x.recipe === r.name && x.theme === theme && x.width === w))
        .map((res) => res && res.shots.find((f) => f.endsWith(`-${shot}.png`)));
      const failed = st.widths.filter((w) => { const x = results.find((y) => y.recipe === r.name && y.theme === theme && y.width === w); return x && !x.ok; });
      if (failed.length) st.failed[theme] = failed;
      if (files.some((f) => !f || !fs.existsSync(f))) continue;
      const name = `${st.id}-${theme}.webp`;
      execFileSync("python3", [path.join(HERE, "compose.py"), path.join(outDir, "img", name), ...files,
        "--bg", theme === "dark" ? "20,17,13" : "236,229,216", ...(label ? ["--label", label] : [])]);
      st.img[theme] = `img/${name}`;
      const f = fidOf[`${r.name}-${theme}-${shot}`];
      if (f) st.fidelity[theme] = f.score;
    }
    if (st.img.dark || st.img.light) states.push(st);
  }
}
states.sort((a, b) => a.order[0] - b.order[0] || a.order[1] - b.order[1] || a.order[2] - b.order[2]);

// ---------- page ----------
const data = { built: new Date().toISOString(), commit, widths, states: states.map(({ order, ...s }) => s) };
const page = fs.readFileSync(path.join(HERE, "gallery.html"), "utf8")
  .replace("/*DATA*/null", JSON.stringify(data).replace(/</g, "\\u003c"));
fs.writeFileSync(path.join(outDir, "index.html"), page);
fs.rmSync(raw, { recursive: true, force: true });
const bad = states.filter((s) => Object.keys(s.failed).length).length;
console.log(`${states.length} states (${bad} with a failed check) -> ${path.join(outDir, "index.html")}`);
