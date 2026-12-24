#!/usr/bin/env bash
# While an eval runs on GitHub: keeps its public lines in one comment on the spend ledger issue, since a running job's log can't be
# read through GitHub's API.
#   scripts/live_comment.sh FILE PID    until PID ends; needs GH_TOKEN, NAME, GITHUB_REPOSITORY and GITHUB_RUN_ID
# FILE comes from public_result.py, which takes out what could end the code block. A failed call is tried again, and never stops the eval.
set -uo pipefail
api=repos/$GITHUB_REPOSITORY/issues; id=; shown=; alive=1
while [ $alive = 1 ]; do
  sleep "${LIVE_EVERY:-30}"
  kill -0 "$2" 2>/dev/null || { alive=0; sleep "${LIVE_LAST:-10}"; }  # its last lines come a moment later
  now=$(head -c 50000 "$1" 2>/dev/null) || continue
  if [ -z "$now" ] || [ "$now" = "$shown" ]; then continue; fi
  # shellcheck disable=SC2016 # the backticks are Markdown
  body=$(printf 'Run `%s`, live. The verdict comes in [its log](https://github.com/%s/actions/runs/%s).\n```\n%s\n```\n' \
    "$NAME" "$GITHUB_REPOSITORY" "$GITHUB_RUN_ID" "$now" | jq -Rs '{body: .}')
  if [ -z "$id" ]; then
    id=$(gh api "$api/${MENTAT_SPEND_ISSUE:-345}/comments" --input - --jq .id <<<"$body")
    [[ $id =~ ^[0-9]+$ ]] || { id=; continue; }
  else  # an edit notifies nobody
    gh api -X PATCH "$api/comments/$id" --input - <<<"$body" >/dev/null || continue
  fi
  shown=$now
done
