#!/usr/bin/env node
// Approve UI states: their mockup is drawn from a given commit from now on (scripts/mockups/approved.json).
// Only for a UI change the person asked for or approved (docs/mockups.md).
//
//   node scripts/mockups/approve.mjs RECIPE/SHOT [RECIPE/SHOT...] [--sha REF] [--note "why"]
//   node scripts/mockups/approve.mjs RECIPE [--sha REF]          every shot of that recipe
//   node scripts/mockups/approve.mjs --default [--sha REF]       move the default (all unlisted states)
//
// REF defaults to HEAD: commit the UI change first, then approve, then commit approved.json. The commit
// must be pushed (CI fetches it by its id).
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const HERE = path.dirname(new URL(import.meta.url).pathname);
const ROOT = path.resolve(HERE, "..", "..");
const argv = process.argv.slice(2);
const opt = (name, dflt) => { const i = argv.indexOf(name); if (i < 0) return dflt; const v = argv[i + 1]; argv.splice(i, 2); return v; };
const flag = (name) => { const i = argv.indexOf(name); if (i < 0) return false; argv.splice(i, 1); return true; };
const sha = execFileSync("git", ["rev-parse", "--verify", `${opt("--sha", "HEAD")}^{commit}`], { cwd: ROOT, encoding: "utf8" }).trim();
const note = opt("--note", "");
const setDefault = flag("--default");
const file = path.join(HERE, "approved.json");
const data = JSON.parse(fs.readFileSync(file, "utf8"));
const date = new Date().toISOString().slice(0, 10);
if (setDefault) { data.default = sha; console.log(`default -> ${sha.slice(0, 7)}`); }
const recipeShots = (name) => {
  for (const d of ["scripts/uicheck/recipes", "scripts/uicheck/real"]) {
    const f = path.join(ROOT, d, `${name}.json`);
    if (fs.existsSync(f)) return JSON.parse(fs.readFileSync(f, "utf8")).steps.filter((s) => "shot" in s && !s.crop).map((s) => s.shot);
  }
  return null;
};
for (const a of argv) {
  const keys = a.includes("/") ? [a] : (recipeShots(a) || []).map((s) => `${a}/${s}`);
  if (!keys.length) { console.error(`no recipe or state ${a}`); process.exit(2); }
  for (const k of keys) { data.states[k] = { sha, date, ...(note ? { note } : {}) }; console.log(`${k} -> ${sha.slice(0, 7)}`); }
}
if (!setDefault && !argv.length) { console.error("usage: approve.mjs RECIPE/SHOT... | RECIPE | --default  [--sha REF] [--note why]"); process.exit(2); }
data.states = Object.fromEntries(Object.entries(data.states).sort());
fs.writeFileSync(file, JSON.stringify(data, null, 2) + "\n");
