#!/usr/bin/env bash
# Stand-in for `mentat try ... --json` in the real VS Code check (MENTAT_TRY_CLI): answers from a fixed PR list
# and never installs anything. `try --list` -> three green PRs (one a draft), the dev profile on main;
# `try REF` -> after 2 s, now on REF. Update times are relative to now, so the ages ("2h") never drift.
ago() { date -u -d "-$1" +%Y-%m-%dT%H:%M:%SZ; }
case "$2" in
  --list) echo "{\"prs\": [{\"number\": 482, \"title\": \"Install git in WSL when missing; document git requirement\", \"branch\": \"claude/wsl-git\", \"updated\": \"$(ago '2 hours')\", \"sha\": \"b1\", \"ci\": \"pass\"}, {\"number\": 479, \"title\": \"Show workers as one compact line, with a step popover and a split-view transcript that wraps when long\", \"branch\": \"claude/worker-line\", \"updated\": \"$(ago '5 hours')\", \"sha\": \"b2\", \"ci\": \"pass\"}, {\"number\": 470, \"title\": \"Experiment: schema calls for small workers\", \"branch\": \"claude/schema-calls\", \"updated\": \"$(ago '1 day')\", \"sha\": \"b3\", \"draft\": true, \"ci\": \"pass\"}], \"current\": {\"label\": \"main\"}}" ;;
  main) sleep 2; echo '{"current": {"label": "main"}}' ;;
  *) sleep 2; echo "{\"current\": {\"label\": \"PR $2\", \"pr\": $2, \"sha\": \"b1\"}}" ;;
esac
