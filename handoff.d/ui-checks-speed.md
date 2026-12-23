# Faster UI checks (2026-12-22, claude)
Done: a UI check takes about 10 minutes, was 13 (#720). The merge queue reuses the PR's own pass (#724, docs/merge-queue.md).

Know this:
- The queue draws everything again if main changed the panel, the agent or a recipe since the PR's run. That is intended.
  No real reuse seen yet: when it happens the draw jobs are skipped and the real-vscode job links the earlier run.
- "mentat settings frame not found" is a flake: VS Code rebuilds the gear button in the middle of the test's click. It
  threw #724 out of the queue once. Until the fix lands, arm the PR again once.
- Arm auto-merge only when GitHub shows the new commit as blocked, or the queue may take the old one.

Next: patches in the project files, handoff/queue-reuse/ (its README has the state of each). Apply with `git am`, one PR each:
1. 0005: click again when the click got lost (70 of 70 runs passed on a busy machine).
2. 0004: `approve.mjs --resolve` for conflicts in approved.json.
3. 0003: score on every core, 49 s to 17 s.
4. 0006: draw only mockups that changed. Not ready, Fable's fixes are listed in that README.
Delete this file when they are in.
