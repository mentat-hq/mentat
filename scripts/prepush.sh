#!/usr/bin/env bash
# Local gate before a push, run by .githooks/pre-push. Same checks as CI's "checks" job, plus the runtime of the
# suite against this machine's baseline, so a slow PR shows up here as a number instead of a CI timeout.
#   MENTAT_PREPUSH_REAL=1|0   force the real VS Code run on or off (default: on where `git config mentat.realCheck true` was set)
#   MENTAT_PREPUSH_MAIN_S=N   baseline suite time in seconds, instead of the saved one
# Never bypass with --no-verify: fix the failure. The suite-time comparison is advisory (a warning, never a failure).
set -uo pipefail
# Clear git hook env vars (GIT_DIR, GIT_WORK_TREE, etc.) before running pytest/subprocess git commands:
# inside a git worktree `git push` exports an absolute GIT_DIR, which otherwise causes pytest's tmp_path
# `git init`/`git commit` fixtures to corrupt the real worktree and .git/config.
unset $(git rev-parse --local-env-vars 2>/dev/null) GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_PREFIX GIT_QUARANTINE_PATH 2>/dev/null || true
cd "$(git rev-parse --show-toplevel)"
# Its own systemd scope: systemd-oomd kills a whole control group at once, and on Dec 23 tests started by the Claude
# app took the app and every session down with them. No user systemd (macOS, CI, a container): no change.
# Over the cap, the kernel stops the biggest process (OOMPolicy=continue), so a test fails by name.
if [ -z "${MENTAT_PREPUSH_SCOPE:-}" ] && command -v systemd-run >/dev/null; then
  scope=(systemd-run --user --scope --quiet --collect -p MemoryMax="${MENTAT_PREPUSH_MEM:-12G}" -p MemorySwapMax=2G -p OOMPolicy=continue)
  if "${scope[@]}" true 2>/dev/null; then
    MENTAT_PREPUSH_SCOPE=1 exec "${scope[@]}" -- bash scripts/prepush.sh "$@"
  fi
  echo "prepush: no systemd scope here, so no memory cap" >&2
fi
for d in /tmp "${TMPDIR:-/tmp}" "$HOME/snap/chromium/common"; do
  [ -d "$d" ] && find "$d" -mindepth 1 -maxdepth 1 -user "$(id -u)" \( -name 'mentat-sandbox-*' -o -name 'mentat-uicheck-*' -o -name 'mentat-pr-*.md' -o -name 'mentat-vsix-*' \) -mmin +1440 -exec rm -rf {} + 2>/dev/null || true
done
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/mentat"; mkdir -p "$CACHE"
TIMEOUT_S=900  # ci.yml "checks" timeout-minutes: 15
base=$(git merge-base origin/main HEAD 2>/dev/null || echo "")
files=$( [ -n "$base" ] && git diff --name-only "$base" HEAD || git ls-files )
fail() { echo "prepush: FAIL: $*" >&2; exit 1; }

if python3 -I -c 'import sys; sys.path.insert(0,"scripts"); import prepush_lib as p; sys.exit(0 if p.docs_only(sys.stdin.read().split()) else 1)' <<<"$files"; then
  python3 scripts/ci_guards.py || fail "ci_guards"
  uv run --group dev pytest -q tests/test_handoff_fragments.py tests/test_agent.py -k "test_every_fragment or test_agents_md_fits_what_mentat_reads or test_lessons_file_fits_and_is_loaded" || fail "docs governance tests"
  echo "prepush: docs-only push, governance checks ok"; exit 0
fi

python3 -m compileall -q -f src tests scripts >/dev/null || fail "python compile"
uv run --group dev ruff check --select F,E9,B006,B011,B018,B023 src tests scripts || fail "ruff lint"
python3 scripts/ci_guards.py || fail "ci_guards"
node --check vscode-extension/extension.js || fail "extension syntax"
node scripts/webcheck.mjs vscode-extension/extension.js || fail "webview script syntax"
if grep -qE '^(ui|vscode-extension)/|^scripts/(uicheck|mockups)/|^src/mentat/events\.json$' <<<"$files"; then
  [ ui/node_modules/.package-lock.json -nt ui/package-lock.json ] || npm ci --ignore-scripts --no-audit --no-fund --prefix ui >/dev/null || fail "npm ci in ui"
  npm run --silent check --prefix ui || fail "Solid views"
fi
node --check scripts/vscode-real-check.mjs || fail "real-check script syntax"

# The baseline is this machine's own suite time, so the delta compares like with like (CI's "checks" job runs
# on other hardware and includes setup). It is seeded by the first run, kept for 7 days (so slow creep shows),
# and reset with MENTAT_PREPUSH_RESET=1 (do that on a clean main). MENTAT_PREPUSH_MAIN_S=N overrides it.
BASE="$CACHE/prepush-baseline-8w-s"
main_s="${MENTAT_PREPUSH_MAIN_S:-}"
[ -z "$main_s" ] && [ -f "$BASE" ] && [ -z "${MENTAT_PREPUSH_RESET:-}" ] && [ -n "$(find "$BASE" -mtime -7)" ] && main_s=$(cat "$BASE")

# One full run at a time on this machine, with at most 8 workers: 24 of them beside other jobs is a memory burst. The
# clock starts once it is our turn. -o: a process a test leaves behind must not keep the lock.
log=$(mktemp); started_at=$(mktemp); trap 'rm -f "$log" "$started_at"' EXIT
workers=$(python3 -c 'import os; print(min(8, os.cpu_count() or 1))')
# A hung run is stopped after 30 min and a wait gives up after 30, so neither can block this machine's pushes for good.
lock="$CACHE/prepush-tests.lock"; turn=(); limit=()
command -v timeout >/dev/null && limit=(timeout -k 10 1800)
if command -v flock >/dev/null; then
  turn=(flock -o -w 1800 -E 75 "$lock")
  flock -n "$lock" true || echo "prepush: waiting for another full test run on this machine" >&2
fi
# In the background with a trap: a stopped push must also stop its tests, or its place in the queue.
stop() { local c; for c in $(pgrep -P "$1"); do stop "$c"; done; kill "$1" 2>/dev/null; }
trap 'stop "$tests"; exit 143' TERM INT HUP
${turn[@]+"${turn[@]}"} bash -c 'date +%s >"$0"; exec "$@"' "$started_at" ${limit[@]+"${limit[@]}"} \
  uv run --group dev pytest -q -n "${workers:-8}" --dist worksteal >"$log" 2>&1 &
tests=$!; wait "$tests"; rc=$?
trap - TERM INT HUP
[ -s "$started_at" ] || fail "another full test run kept $lock for 30 min"
[ $rc -ne 124 ] || fail "tests hung: stopped after 30 min"
secs=$(( $(date +%s) - $(cat "$started_at") ))
tail -n 5 "$log"
if [ $rc -ne 0 ]; then
  grep -E '^(FAILED|ERROR)' "$log" | head -n 50 >&2 || true
  fail "tests failed ($(grep -cE '^(FAILED|ERROR)' "$log") failing, ${secs} s); log: re-run 'uv run --group dev pytest -q -n ${workers:-8}'"
fi
out=$(python3 -I scripts/prepush_lib.py verdict "$secs" "${main_s:-0}" "$TIMEOUT_S"); st=${out%% *}; line=${out#* }
echo "prepush: $line"
[ -z "$main_s" ] && [ "$st" = ok ] && echo "$secs" >"$BASE" && echo "prepush: saved $secs s as this machine's baseline"
[ -n "${MENTAT_PREPUSH_RESET:-}" ] && [ "$st" = ok ] && echo "$secs" >"$BASE"
[ "$st" = warn ] && echo "prepush: WARNING (advisory, push not blocked): $line"

if python3 -I -c 'import sys; sys.path.insert(0,"scripts"); import prepush_lib as p; sys.exit(0 if p.ui_changed(sys.stdin.read().split()) else 1)' <<<"$files"; then
  real="${MENTAT_PREPUSH_REAL:-}"
  if [ -z "$real" ]; then
    want=$(git config --type=bool --get mentat.realCheck 2>/dev/null); rc=$?  # 1: not set, 128: not a yes or no
    [ $rc -le 1 ] || echo "prepush: WARNING: mentat.realCheck is not true or false, so the real VS Code check is off" >&2
    [ "$want" = true ] && real=1 || real=0
  fi
  if command -v google-chrome chromium chromium-browser >/dev/null 2>&1; then
    # They mostly wait: on 4 cores 166 recipes took 167 s with 8 at a time, 320 s with 4. A bigger PC keeps run.mjs's 6.
    pages=$(python3 -c 'import os; n = os.cpu_count() or 1; print(6 if n >= 6 else min(8, 2 * n))')
    MENTAT_UICHECK_SOLID_DEV=1 node scripts/uicheck/run.mjs --page scripts/uicheck/recipes/*.json --jobs "${pages:-4}" || fail "uicheck"
    node scripts/uicheck/page.mjs && node scripts/uicheck/page_use.mjs || fail "the page"
  else
    echo "prepush: no Chromium here, skipped uicheck"
  fi
  if [ "$real" = 1 ]; then
    mapfile -t real_list < <(python3 -I scripts/prepush_lib.py real-recipes scripts/uicheck/real/*.json)
    if [ ${#real_list[@]} -gt 0 ]; then
      mapfile -t sshdirs < <(python3 -I scripts/prepush_lib.py ssh-hosts "${real_list[@]}")
      started=()
      for d in ${sshdirs[@]+"${sshdirs[@]}"}; do
        if [ ! -f "$d/ssh_config" ]; then scripts/ssh-test-hosts.sh up "$d" || fail "ssh test hosts"; started+=("$d"); fi
      done
      real_rc=0
      node scripts/vscode-real-check.mjs --regions "${real_list[@]}" || real_rc=$?
      for d in ${started[@]+"${started[@]}"}; do scripts/ssh-test-hosts.sh down "$d" || true; done
      [ $real_rc -eq 0 ] || fail "real VS Code check"
    fi
  else
    echo "prepush: real VS Code check skipped (MENTAT_PREPUSH_REAL=1 runs it once, 'git config mentat.realCheck true' always). CI doesn't run it for a PR."
  fi
fi
echo "prepush: ok"
