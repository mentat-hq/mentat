#!/usr/bin/env node
// Merge the real-vscode CI shards (.github/workflows/real-vscode.yml) into one folder, as if one job had run
// every recipe: node scripts/mockups/merge-shards.mjs OUT SHARD_DIR...
// Renders (<recipe>-<theme>-<shot>.*, unique across shards) go to OUT, report.json entries are concatenated,
// and each shard's drawn mockups (SHARD/mockups-drawn) go to OUT/mockups-drawn. A file name seen in two shards
// is an error, since that would mean a recipe ran twice and one result would hide the other.
import fs from "node:fs";
import path from "node:path";

const [out, ...shards] = process.argv.slice(2);
if (!out || !shards.length) { console.error("usage: merge-shards.mjs OUT SHARD_DIR..."); process.exit(2); }
fs.mkdirSync(out, { recursive: true });
const mockOut = path.join(out, "mockups-drawn");
// Made only when a shard has mockups: real-vscode-ci.sh merges a shard's own dark and light runs with this
// too, and an empty mockups-drawn there would make the workflow's later `mv` nest the drawn mockups inside it.
if (shards.some((d) => fs.existsSync(path.join(d, "mockups-drawn")))) fs.mkdirSync(mockOut, { recursive: true });
const report = [];
const seen = new Map();
const copy = (from, toDir, shard) => {
  for (const f of fs.readdirSync(from, { withFileTypes: true })) {
    if (!f.isFile() || f.name === "report.json" || f.name === "session.json" || f.name === "vscode-version") continue;
    // Every shard names its mockup meta file meta-<pid>.json, and fresh runners can share a pid.
    const dest = path.join(toDir, f.name.startsWith("meta-") ? `meta-${shard}.json` : f.name);
    if (seen.has(dest)) { console.error(`${f.name} is in both ${seen.get(dest)} and ${shard}`); process.exit(1); }
    seen.set(dest, shard);
    fs.copyFileSync(path.join(from, f.name), dest);
  }
};
for (const d of shards) {
  const shard = path.basename(d);
  const rep = path.join(d, "report.json");
  if (fs.existsSync(rep)) report.push(...JSON.parse(fs.readFileSync(rep, "utf8")));
  copy(d, out, shard);
  if (fs.existsSync(path.join(d, "mockups-drawn"))) copy(path.join(d, "mockups-drawn"), mockOut, shard);
}
fs.writeFileSync(path.join(out, "report.json"), JSON.stringify(report, null, 1));
console.log(`${shards.length} shards: ${report.length} recipe runs, ${seen.size} files merged into ${out}`);
