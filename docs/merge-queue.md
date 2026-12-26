# GitHub merge queue

Since Dec 26 2026 "real-vscode" runs only by hand and is not required (the extension leaves with the web app). What this page
says about its runs on PRs, in the queue and on main describes the time before.

The workflow "CI" (job `checks`) runs on the `merge_group` event, so the required check reports on the queue's temporary branch (`gh-readonly-queue/main/...`). Without that trigger a
queue would wait forever. The queue is **on** for main (seen on Dec 22: every merge goes through it), so an armed PR
that passes its own checks is tested again there before it merges.

When a PR enters the queue GitHub clears its `auto_merge` field. `scripts/pr_watch.py` therefore asks GitHub whether a
PR is queued before it closes one as "not armed" (on Dec 23 it closed PR 705 while it was merging).
A PR the queue drops stays un-armed, so it gets 15 minutes from the drop before it is closed (PRs 1078 and 1141 were
closed within 25 seconds of theirs).

## What the queue needs (GitHub docs, checked Dec 19)
- Only **public repos owned by an organization** (or private ones on Enterprise Cloud). The repo moved from `reshdesu/mentat`
  (user-owned, no queue setting) to the free org as `mentat-hq/mentat` on Dec 19. Never recreate `reshdesu/mentat`:
  that would break GitHub's redirect for old installs.
- After the transfer: re-check that branch protection (required check `checks`, auto-merge, delete on
  merge) survived, update clone URLs (GitHub redirects the old ones), `gh` calls using the old name
  (scripts, workflows read `GITHUB_REPOSITORY`; `OWNER` in scripts/pr_size.py and tools/pr-stall-check.sh name the
  repo), the Vast timers on the maintainer's PC, and the Claude project's repo setting.
- Done since: Settings, Branches (or Rulesets), main: tick "Require merge queue", method squash, build concurrency 1-3,
  and set the status check timeout above the real-vscode time (about 15 min).

## What it replaces
Auto-merge plus "merge main in, re-run CI" by hand. The queue tests each PR on top of main plus the PRs ahead of it,
so a PR that would conflict or break with its neighbours fails in the queue, not on main. It does not stop textual
conflicts before queueing (see the conflict poller), and a queue run costs one CI per PR.

The CI checks run once if they can. GitHub runs a PR's checks on the PR merged into main. When main hasn't moved since,
the queue commit holds exactly the same files (the same git tree), so the queue takes over that pass
(`scripts/ci_pass.py`). It counts only from the PR's own run on its current head, from this repo, passed at the first try
(live SSH tests included), on the same UTC day and at most 6 hours ago. One file different anywhere, or any doubt, and
everything runs again. What can still differ is what the files don't pin: GitHub's machine image, the uv version and
minor Node and Python versions. The live SSH tests aren't required and always run.

The real VS Code check runs once if it can. When a PR passes, its run leaves an artifact `ui-pass-<hash>`, the hash
of the code a picture or its score depends on: the extension, the agent, the recipes, the approved mockups, the
drawing scripts, the workflow and the VS Code version (`INPUTS` in `scripts/ui_pass.py`). In the queue that pass counts
only if the queue commit has the same hash and the run was this PR's own, on its current head, from this repo.
Otherwise everything is drawn again, for example when another UI or agent change merged in between. It then still starts from
the mockups the PR's own run drew (`ui_pass.py mockups`), each checked again before use. Not in the hash:
GitHub's runner image, its fonts and the Node version. Every PR's own run draws everything, so it shows a change in those.

The push to main after a merge doesn't draw again either. The queue moves main to the very commit it tested, so
`ui_pass.py merged` finds the queue's run on that commit, or the PR's run whose pass the queue took over, with the same
hash. One job then takes that run's pictures and scores them again, which keeps the score history and the mockup cache
that new PRs start from. If no such run is found, or some of its pictures are gone, all 12 jobs draw as before. The
screenshots artifact is then on the run it names, not on main's.

After a push, arm auto-merge only once GitHub shows the new commit as blocked. Earlier, the queue can take the old one.
