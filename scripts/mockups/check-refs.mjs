#!/usr/bin/env node
// Are the approved reference pictures still up to date? (docs/mockups.md) Runs before anything is drawn.
//
//   node scripts/mockups/check-refs.mjs [--base REF]
//
// A state's reference is drawn from the commit approved.json names, so that commit already pins the mockup. What can
// go out of date is the palette: if a colour in palette.css that the approved commit had was changed or removed
// since, the reference shows the old colour. Then this fails with "reference out of date" and names the states.
// A colour added since is fine: the old mockup never used it.
// --base REF: also warn (not fail) about states this change adds without approving them. They are scored against
// the default commit, which may not have the feature at all.
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const PALETTE = "vscode-extension/media/palette.css";
const DIRS = ["scripts/uicheck/recipes", "scripts/uicheck/real"];
const base = process.argv.includes("--base") ? process.argv[process.argv.indexOf("--base") + 1] : "";
const git = (...a) => execFileSync("git", a, { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
const has = (sha) => { try { git("cat-file", "-e", `${sha}^{commit}`); return true; } catch { return false; } };

// { "selector --token": value }
function tokens(css) {
  const out = {}, tidy = (s) => s.replace(/\s+/g, " ").trim();
  for (const [, sel, body] of css.replace(/\/\*[\s\S]*?\*\//g, "").matchAll(/([^{}]+)\{([^{}]*)\}/g))
    for (const d of body.split(";")) {
      const i = d.indexOf(":");
      if (i > 0) out[`${tidy(sel)} ${tidy(d.slice(0, i))}`] = tidy(d.slice(i + 1));
    }
  return out;
}
// The states ("recipe/shot") that CI scores, from recipe files given as [name without .json, text].
function statesOf(files) {
  const out = [];
  for (const [name, text] of files) {
    const r = JSON.parse(text);
    if (r.real || r.realSkip) continue;
    for (const s of r.steps || []) if ("shot" in s && !s.crop) out.push(`${r.name || name}/${s.shot}`);
  }
  return out;
}
const jsonIn = (names) => names.filter((f) => f.endsWith(".json"));
const states = statesOf(DIRS.flatMap((d) => jsonIn(fs.readdirSync(d)).map((f) => [f.slice(0, -5), fs.readFileSync(`${d}/${f}`, "utf8")])));
const approved = JSON.parse(fs.readFileSync("scripts/mockups/approved.json", "utf8"));

const bySha = new Map();
for (const s of states) {
  const sha = approved.states[s]?.sha || approved.default;
  bySha.set(sha, [...(bySha.get(sha) || []), s]);
}
const now = tokens(fs.readFileSync(PALETTE, "utf8"));
const old = [], changed = new Set();
for (const [sha, mine] of bySha) {
  let css;
  try {
    if (!has(sha)) git("fetch", "--quiet", "--no-tags", "--depth=1", "--filter=blob:none", "origin", sha);
    css = git("show", `${sha}:${PALETTE}`);
  } catch { console.log(`::warning::approved commit ${sha.slice(0, 7)}: could not read its palette.css, not checked`); continue; }
  const diff = Object.entries(tokens(css)).filter(([k, v]) => now[k] !== v);
  if (!diff.length) continue;
  old.push(...mine);
  for (const [k, v] of diff) changed.add(`${k}: ${v} -> ${now[k] ?? "removed"}`);
}

if (base) {
  const files = DIRS.flatMap((d) => jsonIn(git("ls-tree", "--name-only", base, `${d}/`).split("\n"))
    .map((f) => [path.basename(f, ".json"), git("show", `${base}:${f}`)]));
  const before = new Set(statesOf(files));
  const fresh = states.filter((s) => !before.has(s) && !approved.states[s]);
  if (fresh.length) console.log(`::warning::${fresh.length} new state(s) have no approved mockup and are scored against ` +
    `the default commit ${approved.default.slice(0, 7)}: ${fresh.join(", ")}`);
}

if (old.length) {
  console.log(`reference out of date: ${old.length} of ${states.length} states were approved before palette.css changed`);
  for (const c of changed) console.log(`  ${c}`);
  console.log(`States: ${old.sort().join(", ")}`);
  console.log("Undo the colour change, or, once the person has approved the new look, commit it and run:");
  console.log(`  node scripts/mockups/approve.mjs ${[...new Set(old)].join(" ")}`);
  process.exit(1);
}
console.log(`references up to date: ${states.length} states, ${bySha.size} approved commits`);
