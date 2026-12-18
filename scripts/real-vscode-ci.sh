#!/usr/bin/env bash
# Run every recipe that works in real VS Code with the fake model: scripts/uicheck/recipes/*.json and
# scripts/uicheck/real/*.json, minus "real": true (needs the real Ollama) and "realSkip": "why" (uses a
# run.mjs-only step). Dark and light. CI job "real-vscode" runs this; it runs the same on odin.
# Extra arguments go to vscode-real-check.mjs, e.g. --out DIR.
# --shard I/N runs only every N-th recipe starting at the I-th (1-based), so N parallel CI jobs together run
# exactly the full list once (the real-vscode workflow merges their outputs before scoring).
set -euo pipefail
cd "$(dirname "$0")/.."
shard=""
args=()
while [ $# -gt 0 ]; do
  if [ "$1" = "--shard" ]; then shard="$2"; shift 2; else args+=("$1"); shift; fi
done
mapfile -t recipes < <(node -e '
const fs = require("fs");
for (const d of ["scripts/uicheck/recipes", "scripts/uicheck/real"])
  for (const f of fs.readdirSync(d).filter((f) => f.endsWith(".json")).sort()) {
    const r = JSON.parse(fs.readFileSync(`${d}/${f}`, "utf8"));
    if (r.real) continue;
    if (r.realSkip) { console.error(`skip ${f}: ${r.realSkip}`); continue; }
    console.log(`${d}/${f}`);
  }')
if [ -n "$shard" ]; then
  i=${shard%/*}; n=${shard#*/}
  all=("${recipes[@]}"); recipes=()
  for k in "${!all[@]}"; do [ $((k % n)) -eq $((i - 1)) ] && recipes+=("${all[$k]}"); done
  echo "shard $shard: ${#recipes[@]} of ${#all[@]} recipes"
  [ ${#recipes[@]} -gt 0 ] || exit 0
fi
echo "${#recipes[@]} recipes, dark and light"
exec node scripts/vscode-real-check.mjs "${recipes[@]}" --theme dark,light ${args[@]+"${args[@]}"}
