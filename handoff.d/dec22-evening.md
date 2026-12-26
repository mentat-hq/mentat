# Dec 22 evening (2026-12-22, claude)
Goal: beat Haiku, at least 13 of 15 PR tasks (docs/plans/beat-haiku.md). Second goal: 0 open issues each Sunday
(docs/issue-triage.md#filing). Check each fact with `gh` before acting on it.

Done: UI freeze lifted, one UI change at a time (#675). Slim input mockup merged (#676). Big plans moved to docs/plans/.

Running: four rental evals, launched from the maintainer's PC, so keep it on and lightly loaded until they end.
- M1 rerun, against 23 of 73: 26 or more reaches 35%, 24-25 may be luck, 23 or fewer means no gain.
- Switch test, model test (gemma, Ornith, Qwen 27B), harness comparison. Vast limits status checks (#683), so new
  launches are paused. Fix #683 before launching more.

Next, in order:
1. No own PC needed: #683, #416 (rebuild claude/flake-ledger from main; it must not file issues), #567 item 2, #488,
   #500 (both need a release tag from the person), #536, #463.
2. After the evals: one real VS Code batch on the maintainer's PC, then merge the UI branches one by one: #529, #673, #660,
   #674/#681, #679 (built on its branch, see its last comment).
   Then #156, #582, #320, #570, #293, #301.
3. Same batch: push local branch claude/recovered-ui-mockups (93ac7bf, approved mockups for #570, #293, #301).
   It exists only there. Check the two 10.0.4.x sample hosts first; the repo is public.
4. Agent core, only once the evals are read: re-run #311 live, then #509, #518, #373, #357, #297. Close #366.
