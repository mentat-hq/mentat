# Faster UI checks (2026-12-22, claude)
Done: a UI check takes about 10 minutes, was 13 (#720). The merge queue reuses the PR's own pass (#724, docs/merge-queue.md).

Know this:
- The queue draws everything again if main changed the panel, the agent or a recipe since the PR's run. That is intended.
  No real reuse seen yet: when it happens the draw jobs are skipped and the real-vscode job links the earlier run.
- Arm auto-merge only when GitHub shows the new commit as blocked, or the queue may take the old one.

Next: patches in the project files, handoff/queue-reuse/ (its README has the state of each). Apply with `git am`, one PR each:
1. 0004: `approve.mjs --resolve` for conflicts in approved.json.
Delete this file when they are in.
