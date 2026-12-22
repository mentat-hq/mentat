# PR task splits (dev-pr / blind-heldout-v2)

Each entry in `bench/selfhost/pr_tasks.json` has a `split` field.
- `dev-pr`: every task already seen during tuning. That is all reviewed tasks: the 15 M1 heldout-v1 tasks (pr201 ... pr410) and the HINGE ones.
- `blind-heldout-v2`: tasks nobody has tuned on yet. They carry `"heldout": true`, so `run.py --heldout` and `loc_eval.py --heldout` pick them.
- `from_prs.py` puts every new task in `blind-heldout-v2`.

Rules:
- Reviewing a blind task's prompt is allowed. Running it for tuning is not: run it only for a milestone score, then move it to `dev-pr`.
- Never move a task from `dev-pr` back to blind.
- `run.py --prs` skips blind tasks even when reviewed; only `--heldout` runs them.
- Dec 22 (#651): 29 of 30 blind prompts reviewed (agy 28, Claude pr97), none run. pr105 stays unreviewed: its check needs a rebuilt committed vsix (`test_vsix_in_sync`), which the bench tells the agent not to build, so it can't pass.

`from_prs.py` also takes `vscode-extension/` PRs that have no tests. The check is the uicheck recipe whose name shares a word with the branch topic. If no recipe matches, the check is `node --check` plus webcheck. These checks are not proven fail-to-pass, so check them when you review the task.
