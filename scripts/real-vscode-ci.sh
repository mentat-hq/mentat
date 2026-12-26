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
# MENTAT_REAL_LANES=N (1 to 4, with --shard): run the shard as N lanes side by side, each recipe still in its own
# VS Code. Most of a recipe is waiting, so a 4-core runner has room for two.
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
lanes=1; [ -z "$shard" ] || lanes="${MENTAT_REAL_LANES:-1}"
[[ "$lanes" =~ ^[1-4]$ ]] || { echo "MENTAT_REAL_LANES must be 1 to 4, not '$lanes'" >&2; exit 2; }
# One line per piece of work: "<theme> <recipe file>" (all of it, or this shard's part).
# Into a variable first, so a crash here (a typo in durations.json) stops the script instead of reading as no work.
listed=$(SHARD="$shard" LANES="$lanes" node -e '
const fs = require("fs");
const units = [], times = JSON.parse(fs.readFileSync("scripts/uicheck/durations.json", "utf8"));
for (const d of ["scripts/uicheck/recipes", "scripts/uicheck/real"])
  for (const f of fs.readdirSync(d).filter((f) => f.endsWith(".json")).sort()) {
    const r = JSON.parse(fs.readFileSync(`${d}/${f}`, "utf8"));
    if (r.real) continue;
    if (r.realSkip) { console.error(`skip ${f}: ${r.realSkip}`); continue; }
    const cost = times[r.name || f.slice(0, -5)] ?? 20 + (r.slowSeconds || 0);
    for (const theme of ["dark", "light"]) units.push({ theme, file: `${d}/${f}`, cost, ssh: r.sshHosts });
  }
let mine = units;
if (process.env.SHARD) {
  const [i, n] = process.env.SHARD.split("/").map(Number), L = Number(process.env.LANES);
  const load = Array(n * L).fill(0), pick = Array.from({ length: n * L }, () => []);
  for (const u of [...units].sort((a, b) => b.cost - a.cost || (a.file + a.theme).localeCompare(b.file + b.theme))) {
    let k = load.indexOf(Math.min(...load));
    // Two lanes of one shard share the SSH test hosts, so only one of them may use them at a time.
    const taken = u.ssh ? pick.findIndex((p, j) => j % n === k % n && p.some((v) => v.ssh)) : -1;
    if (taken >= 0) k = taken;
    load[k] += u.cost; pick[k].push(u);
  }
  const own = Array.from({ length: L }, (_, l) => l * n + i - 1);
  mine = own.flatMap((k, l) => pick[k].map((u) => ({ ...u, lane: l })));
  console.error(`shard ${i}/${n}: ${mine.length} of ${units.length} recipe runs in ${L} lane(s), about ${Math.max(...own.map((k) => load[k]))} s`);
}
for (const u of mine) console.log(`${u.theme} ${u.file} ${u.lane || 0}`);')
work=(); [ -z "$listed" ] || mapfile -t work <<< "$listed"
[ -z "$list_only" ] || { [ ${#work[@]} -eq 0 ] || printf '%s\n' "${work[@]% *}"; exit 0; }
[ ${#work[@]} -gt 0 ] || { echo "nothing to run"; exit 0; }
dark=() light=()
for w in "${work[@]}"; do
  f="${w#* }"; f="${f% *}"
  if [ "${w%% *}" = dark ]; then dark+=("$f"); else light+=("$f"); fi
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
for ((l = 0; l < lanes; l++)); do rm -rf "$out.$l.dark" "$out.$l.light"; done  # pictures of an earlier run
# Each lane runs its own recipes one after another; the lanes run side by side, each recipe in its own VS Code.
run_lane() {
  local lane=$1 theme w list status=0
  for theme in dark light; do
    list=()
    for w in "${work[@]}"; do
      [ "${w%% *}" = "$theme" ] && [ "${w##* }" = "$lane" ] && { w="${w#* }"; list+=("${w% *}"); }
    done
    [ ${#list[@]} -gt 0 ] || continue
    echo "lane $lane: ${#list[@]} recipes, $theme"
    node "${MENTAT_REAL_CHECK:-scripts/vscode-real-check.mjs}" "${list[@]}" --theme "$theme" --out "$out.$lane.$theme" ${rest[@]+"${rest[@]}"} || status=1
  done
  return $status
}
mkdir -p "$(dirname "$out")"
status=0 pids=() parts=()
shown=0
# Stopped (GitHub's time limit): what the lanes printed so far still says where they were.
trap 'kill "${pids[@]}" 2>/dev/null; for ((l = shown; l < lanes; l++)); do cat "$out.$l.log"; done; exit 1' INT TERM
for ((l = 0; l < lanes; l++)); do run_lane "$l" >"$out.$l.log" 2>&1 & pids+=($!); done
# Each lane's output in one piece: mixed lines would name the wrong recipe beside a failure.
for l in "${!pids[@]}"; do
  wait "${pids[$l]}" || status=1
  cat "$out.$l.log"; shown=$((l + 1))
done
for ((l = 0; l < lanes; l++)); do
  for theme in dark light; do [ ! -d "$out.$l.$theme" ] || parts+=("$out.$l.$theme"); done
done
[ -z "${CI:-}" ] || { uptime; free -m | sed -n 2p; }
node scripts/mockups/merge-shards.mjs "$out" "${parts[@]}"
exit $status
