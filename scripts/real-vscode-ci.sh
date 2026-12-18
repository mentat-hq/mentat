#!/usr/bin/env bash
# Run every recipe that works in real VS Code with the fake model: scripts/uicheck/recipes/*.json and
# scripts/uicheck/real/*.json, minus "real": true (needs the real Ollama) and "realSkip": "why" (uses a
# run.mjs-only step). Dark and light. CI job "real-vscode" runs this; it runs the same on odin.
# Extra arguments go to vscode-real-check.mjs, e.g. --out DIR.
set -euo pipefail
cd "$(dirname "$0")/.."
mapfile -t recipes < <(node -e '
const fs = require("fs");
for (const d of ["scripts/uicheck/recipes", "scripts/uicheck/real"])
  for (const f of fs.readdirSync(d).filter((f) => f.endsWith(".json")).sort()) {
    const r = JSON.parse(fs.readFileSync(`${d}/${f}`, "utf8"));
    if (r.real) continue;
    if (r.realSkip) { console.error(`skip ${f}: ${r.realSkip}`); continue; }
    console.log(`${d}/${f}`);
  }')
# Recipes with "sshHosts" talk to throwaway Docker sshd hosts (scripts/ssh-test-hosts.sh): start them if
# they aren't up, and take down only what this run started.
mapfile -t sshdirs < <(node -e '
const fs = require("fs"), dirs = new Set();
for (const f of process.argv.slice(1)) { const r = JSON.parse(fs.readFileSync(f, "utf8")); if (r.sshHosts) dirs.add(r.sshHosts); }
for (const d of dirs) console.log(d);' "${recipes[@]}")
started=()
for d in "${sshdirs[@]}"; do
  if [ ! -f "$d/ssh_config" ]; then scripts/ssh-test-hosts.sh up "$d"; started+=("$d"); fi
done
trap 'for d in "${started[@]}"; do scripts/ssh-test-hosts.sh down "$d" || true; done' EXIT
echo "${#recipes[@]} recipes, dark and light"
node scripts/vscode-real-check.mjs "${recipes[@]}" --theme dark,light "$@"
