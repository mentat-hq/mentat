#!/usr/bin/env bash
# Local gate before a push, run by .githooks/pre-push. Same checks as CI's "checks" job, plus the runtime of the
# suite against main's last green run, so a slow PR shows up here as a number instead of a CI timeout.
#   MENTAT_PREPUSH_REAL=1|0   force the real VS Code run on or off (default: on only when the host is odin)
#   MENTAT_PREPUSH_MAIN_S=N   main's suite time in seconds (skips the gh lookup)
# Never bypass with --no-verify: fix the failure. The suite-time comparison is advisory (a warning, never a failure).
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/mentat"; mkdir -p "$CACHE"
TIMEOUT_S=900  # ci.yml "checks" timeout-minutes: 15
base=$(git merge-base origin/main HEAD 2>/dev/null || echo "")
files=$( [ -n "$base" ] && git diff --name-only "$base" HEAD || git ls-files )
fail() { echo "prepush: FAIL: $*" >&2; exit 1; }

if python3 -I -c 'import sys; sys.path.insert(0,"scripts"); import prepush_lib as p; sys.exit(0 if p.docs_only(sys.stdin.read().split()) else 1)' <<<"$files"; then
  echo "prepush: docs-only push, skipping tests"; exit 0
fi

python3 -m compileall -q -f src tests scripts >/dev/null || fail "python compile"
node --check vscode-extension/extension.js || fail "extension syntax"
node scripts/webcheck.mjs vscode-extension/extension.js || fail "webview script syntax"
node --check scripts/vscode-real-check.mjs || fail "real-check script syntax"

# main's last green "checks" time: env override, else the GitHub run, else the cached local timing.
main_s="${MENTAT_PREPUSH_MAIN_S:-}"
if [ -z "$main_s" ] && command -v gh >/dev/null 2>&1; then
  rid=$(gh api "repos/{owner}/{repo}/actions/workflows/ci.yml/runs?branch=main&status=success&per_page=1" --jq '.workflow_runs[0].id' 2>/dev/null || true)
  if [ -n "$rid" ]; then
    main_s=$(gh api "repos/{owner}/{repo}/actions/runs/$rid/jobs" --jq '.jobs[] | select(.name=="checks") | ((.completed_at|fromdateiso8601) - (.started_at|fromdateiso8601))' 2>/dev/null || true)
  fi
fi
[ -n "$main_s" ] && echo "$main_s" >"$CACHE/prepush-main-s"
[ -z "$main_s" ] && [ -f "$CACHE/prepush-main-s" ] && main_s=$(cat "$CACHE/prepush-main-s")

t0=$(date +%s)
log=$(mktemp); trap 'rm -f "$log"' EXIT
uv run --group dev pytest -q >"$log" 2>&1; rc=$?
secs=$(( $(date +%s) - t0 ))
tail -n 5 "$log"
if [ $rc -ne 0 ]; then
  fail "tests failed ($(grep -cE '^(FAILED|ERROR)' "$log") failing, ${secs} s); log: re-run 'uv run --group dev pytest -q'"
fi
out=$(python3 -I scripts/prepush_lib.py verdict "$secs" "${main_s:-0}" "$TIMEOUT_S"); st=${out%% *}; line=${out#* }
echo "prepush: $line"
[ "$st" = warn ] && echo "prepush: WARNING (advisory, push not blocked): $line"

if python3 -I -c 'import sys; sys.path.insert(0,"scripts"); import prepush_lib as p; sys.exit(0 if p.ui_changed(sys.stdin.read().split()) else 1)' <<<"$files"; then
  real="${MENTAT_PREPUSH_REAL:-}"
  [ -z "$real" ] && { [ "$(hostname -s)" = odin ] && real=1 || real=0; }
  if command -v google-chrome chromium chromium-browser >/dev/null 2>&1; then
    node scripts/uicheck/run.mjs scripts/uicheck/recipes/*.json || fail "uicheck"
  else
    echo "prepush: no Chromium here, skipped uicheck"
  fi
  if [ "$real" = 1 ]; then
    node scripts/vscode-real-check.mjs --regions scripts/uicheck/real/*.json || fail "real VS Code check"
  else
    echo "prepush: real VS Code check skipped (not odin; set MENTAT_PREPUSH_REAL=1 to run it). CI real-vscode still runs."
  fi
fi
echo "prepush: ok"
