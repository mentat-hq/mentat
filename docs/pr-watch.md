# PR watch: why did my PR go red?

When "CI" fails on a PR, `.github/workflows/pr-watch.yml` keeps one comment on it (from
`github-actions[bot]`, starting `<!-- mentat-pr-watch`). It shows each failing job, its first error line, the kind of
failure, whether a retry can help, and about 40 log lines around the error. Agents watching a PR get it like any
comment: read it before opening logs.

| Kind | Means | Do |
|---|---|---|
| `test-fail` | a test, syntax check or screen recipe failed | reproduce locally, fix, push |
| `timeout` | the job hit `timeout-minutes` (a cancel near the limit counts) | find what got slower vs main; no retry |
| `fidelity` | a state this PR changed scores under 90 | fix the UI; a re-run re-scores the same screenshots |
| `stale-approval` | the states under 90 have no mockup or fail on main too | the person approves (docs/mockups.md); never re-approve to go green |
| `conflict` | merge conflict with main (checked after every CI run on main) | merge main in; auto-merge waits silently until then |
| `infra` | runner, network, download, rate limit | re-run automatically, once per commit, first attempt only |

Superseded runs (cancelled by a newer push) say nothing. A new error posts a fresh comment (so watchers are
notified) and deletes the old one; the same error or a green run edits it in place. "Same error on #N" means another
open PR fails the same way: fix it once.

Classify a downloaded log yourself: `uv run python -m mentat.ci_classify job.log --step "Python tests"`.
Try the comment without posting: `GITHUB_TOKEN=... GITHUB_REPOSITORY=mentat-hq/mentat python3 scripts/pr_watch.py RUN_ID --dry-run`.

Security: the workflow runs on `workflow_run` with main's token, so it never checks out or runs PR code. It runs
main's scripts and reads runs only through the API. Log text and job/step names are PR-controlled and rendered inert
(fenced, escaped, plain characters). The comment is advisory, never a merge gate.

## In mentat: `mentat pr watch N`
Works in any folder whose git remote is on GitHub, through your own signed-in `gh`. It waits for pull request N and ends
with one line: merged, ready, conflict, closed, not ready, or red with the job, its first error line and the kind from the
table above (`unknown` for a check whose log it can't read). Exit code 0 means merged or ready, 1 anything else, 2 that
GitHub couldn't be asked.

It asks once a minute, then more slowly, for 2 hours at most. It only reads: it never re-runs, repairs or merges. It
doesn't compare with main, so an old approval that fails there too shows as `fidelity`. Next steps:
[the plan](plans/pr-watch.md).

## Flake ledger
A flake is a commit that failed and then passed the same workflow. `.github/workflows/flake-ledger.yml` logs every
finished CI run on the `flake-ledger` branch; its
[README](https://github.com/mentat-hq/mentat/blob/flake-ledger/README.md) lists the last 7 days, worst first. Bold =
3 or more times: file one issue for it (the script never does). It also names each test that
[passed on a second try](merge-queue.md#a-second-try-for-a-chance-failure-trial-until-january-4-2027) in the queue. Try it: `scripts/flake_ledger.py RUN_ID ATTEMPT --dry-run`.

## Auto-close
The conflict poll (next section) also closes one of the owner's agents' PRs open 15 minutes that is a draft, has no auto-merge armed,
conflicts with main, or has a check that failed over 60 minutes ago (a push starts that again). A PR that the merge queue
drops comes back un-armed, so its 15 minutes start again when it left the queue (at every drop, no cap). The hourly cleanup then deletes
the branch unless something is pushed to it; the commits stay at `refs/pull/N/head`. The
`needs-review` label exempts a PR. A PR is an agent's when its branch is in this repo and is named `claude/*`, `agy/*` or `mentat/*`, or its body starts with the
attribution line (the author is the owner's login, so it cannot tell). A fork is never an agent's, whatever it says.
Anyone else's PR is never closed: if it conflicts or a check failed, it gets one friendly comment, once.

## Merge conflicts: the poller
A PR that conflicts with main never starts CI, so no run exists for PR watch to read. `.github/workflows/conflict-poll.yml`
runs `pr_watch.py --scan` on every push to main and every 15 minutes (and by hand: Actions, "Conflict poll", Run workflow).
It re-reads every open PR until GitHub's lazy `mergeable` is known, then for a conflicting PR adds the `conflict` label
and posts the watch comment ("merge conflict with main, CI won't run"); when the PR is clean again it removes both.
Still unknown after about a minute: left for the next poll. This replaced the scan that ran after CI on main, which
crashed on every run (the workflow_run payload has no `repository.default_branch`) and so never flagged anything.
Try it: `GITHUB_TOKEN=... GITHUB_REPOSITORY=mentat-hq/mentat python3 scripts/pr_watch.py --scan --dry-run`.
