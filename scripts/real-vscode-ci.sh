#!/usr/bin/env bash
# Run every recipe that works in real VS Code with the fake model: scripts/uicheck/recipes/*.json and
# scripts/uicheck/real/*.json, minus "real": true (needs a real model) and "realSkip": "why" (uses a
# run.mjs-only step). Dark and light. CI job "real-vscode" runs this; it runs the same on your own PC.
# Extra arguments go to vscode-real-check.mjs, e.g. --out DIR.
#
# --shard I/N (CI): run only shard I of N. The work is every (recipe, theme) pair, dealt out so the N shards
# take about the same time (longest first, each to the least loaded shard), so N parallel jobs together run
# exactly the full list once. The real-vscode workflow merges their folders (scripts/mockups/merge-shards.mjs)
# before scoring. Times are the seconds measured on CI in scripts/uicheck/durations.json; a recipe not listed
# there counts as 20 s plus its "slowSeconds". A wrong or missing time only makes a shard longer, it never
# skips a recipe. To refresh them, put "seconds" from a run's report.json there.
#
# One recipe at a time per job. Two side by side (#1334) took 4.3 instead of 6.6 minutes, but 5 of 27 runs went red without
# their PR causing it, against at most 3 of 78 before (Dec 26 2026), and a PR thrown out of the queue costs about 26.
#
# --list: print the work ("<theme> <recipe file>" per line) and run nothing.
set -euo pipefail
cd "$(dirname "$0")/.."
shard="" out="" list_only="" args=()
while [ $# -gt 0 ]; do
  case "$1" in
    --shard) shard="$2"; shift 2 ;;
    --list) list_only=1; shift ;;
    --out) out="$2"; args+=("$1" "$2"); shift 2 ;;
    *) args+=("$1"); shift ;;
  esac
done
# One line per piece of work: "<theme> <recipe file>" (all of it, or this shard's part).
# Into a variable first, so a crash here (a typo in durations.json) stops the script instead of reading as no work.
listed=$(SHARD="$shard" node -e '
const fs = require("fs");
const units = [], times = JSON.parse(fs.readFileSync("scripts/uicheck/durations.json", "utf8"));
for (const d of ["scripts/uicheck/recipes", "scripts/uicheck/real"])
  for (const f of fs.readdirSync(d).filter((f) => f.endsWith(".json")).sort()) {
    const r = JSON.parse(fs.readFileSync(`${d}/${f}`, "utf8"));
    if (r.real) continue;
    if (r.realSkip) { console.error(`skip ${f}: ${r.realSkip}`); continue; }
    const cost = times[r.name || f.slice(0, -5)] ?? 20 + (r.slowSeconds || 0);
    for (const theme of ["dark", "light"]) units.push({ theme, file: `${d}/${f}`, cost });
  }
let mine = units;
if (process.env.SHARD) {
  const [i, n] = process.env.SHARD.split("/").map(Number);
  const load = Array(n).fill(0), pick = Array.from({ length: n }, () => []);
  for (const u of [...units].sort((a, b) => b.cost - a.cost || (a.file + a.theme).localeCompare(b.file + b.theme))) {
    const k = load.indexOf(Math.min(...load)); load[k] += u.cost; pick[k].push(u);
  }
  mine = pick[i - 1];
  console.error(`shard ${i}/${n}: ${mine.length} of ${units.length} recipe runs, about ${load[i - 1]} s`);
}
for (const u of mine) console.log(`${u.theme} ${u.file}`);')
work=(); [ -z "$listed" ] || mapfile -t work <<< "$listed"
[ -z "$list_only" ] || { [ ${#work[@]} -eq 0 ] || printf '%s\n' "${work[@]}"; exit 0; }
[ ${#work[@]} -gt 0 ] || { echo "nothing to run"; exit 0; }
dark=() light=()
for w in "${work[@]}"; do
  if [ "${w%% *}" = dark ]; then dark+=("${w#* }"); else light+=("${w#* }"); fi
done
# Recipes with "sshHosts" talk to throwaway Docker sshd hosts (scripts/ssh-test-hosts.sh): start them if
# they aren't up, and take down only what this run started.
mapfile -t sshdirs < <(node -e '
const fs = require("fs"), dirs = new Set();
for (const f of process.argv.slice(1)) { const r = JSON.parse(fs.readFileSync(f, "utf8")); if (r.sshHosts) dirs.add(r.sshHosts); }
for (const d of dirs) console.log(d);' ${dark[@]+"${dark[@]}"} ${light[@]+"${light[@]}"})
started=()
for d in ${sshdirs[@]+"${sshdirs[@]}"}; do
  if [ ! -f "$d/ssh_config" ]; then scripts/ssh-test-hosts.sh up "$d"; started+=("$d"); fi
done
# MENTAT_KEEP_SSH_HOSTS=1 (CI) leaves them up for the mockup drawing that follows.
[ -n "${MENTAT_KEEP_SSH_HOSTS:-}" ] || trap 'for d in ${started[@]+"${started[@]}"}; do scripts/ssh-test-hosts.sh down "$d" || true; done' EXIT
if [ -z "$shard" ]; then
  echo "${#dark[@]} recipes, dark and light"
  node "${MENTAT_REAL_CHECK:-scripts/vscode-real-check.mjs}" "${dark[@]}" --theme dark,light ${args[@]+"${args[@]}"}
  exit 0  # without this the list ran a second time below
fi
# A shard can hold a recipe in one theme only: run each theme on its own, then merge the two folders.
out="${out:-${TMPDIR:-/tmp}/mentat-real-check}"
rest=() skip=0
for a in ${args[@]+"${args[@]}"}; do
  if [ $skip = 1 ]; then skip=0; continue; fi
  if [ "$a" = --out ]; then skip=1; continue; fi
  rest+=("$a")
done
status=0 parts=()
for theme in dark light; do
  if [ "$theme" = dark ]; then list=(${dark[@]+"${dark[@]}"}); else list=(${light[@]+"${light[@]}"}); fi
  [ ${#list[@]} -gt 0 ] || continue
  echo "${#list[@]} recipes, $theme"
  node "${MENTAT_REAL_CHECK:-scripts/vscode-real-check.mjs}" "${list[@]}" --theme "$theme" --out "$out.$theme" ${rest[@]+"${rest[@]}"} || status=1
  parts+=("$out.$theme")
done
node scripts/mockups/merge-shards.mjs "$out" "${parts[@]}"
exit $status
