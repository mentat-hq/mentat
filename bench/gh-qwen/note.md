# GitHub from the command line
Use `gh` through run_command. It is signed in, and this folder's repository is already selected.
- Lists: `gh pr list`, `gh issue list`, `gh run list`, `gh release list`. They show only 30 open items unless you add
  `--state all|merged|closed` and `--limit 100`.
- Dates: `gh pr list --state merged --search "merged:2026-01-01T00:00:00Z..2026-01-02T00:00:00Z" --json number,title`.
- One item: `gh pr view N`, `gh issue view N --comments`, `gh release view TAG`.
- Ask for few fields: `--json number,title --jq '.[] | "\(.number) \(.title)"'`. A wrong field name prints the valid ones.
- Files of a pull request: `gh pr view N --json files --jq '.files[] | "\(.deletions) \(.additions) \(.path)"'`.
- A failed run: `gh run view ID` names the failed job and step, `gh run view ID --log-failed | tail -40` shows why.
- Only the last 8,000 characters of output are kept, so filter long output.
