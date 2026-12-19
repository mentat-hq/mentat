# PR watch: why did my PR go red?

When "CI" or "real-vscode" fails on a PR, `.github/workflows/pr-watch.yml` keeps one comment on it (from
`github-actions[bot]`, starting `<!-- mentat-pr-watch`). It shows each failing job, its first error line, the kind of
failure, whether a retry can help, and about 40 log lines around the error. Agents watching a PR get it like any
comment: read it before opening logs.

| Kind | Means | Do |
|---|---|---|
| `test-fail` | a test, syntax check or real VS Code recipe failed | reproduce locally, fix, push |
| `timeout` | the job hit `timeout-minutes` (a cancel near the limit counts) | find what got slower vs main; no retry |
| `fidelity` | a state this PR changed scores under 90 | fix the UI; a re-run re-scores the same screenshots |
| `stale-approval` | the states under 90 have no mockup or fail on main too | the person approves (docs/mockups.md); never re-approve to go green |
| `conflict` | merge conflict with main (checked after every CI run on main) | merge main in; auto-merge waits silently until then |
| `infra` | runner, network, download, rate limit | re-run automatically, once per commit, first attempt only |

Superseded runs (cancelled by a newer push) say nothing. A new error posts a fresh comment (so watchers are
notified) and deletes the old one; the same error or a green run edits it in place. "Same error on #N" means another
open PR fails the same way: fix it once.

Classify a downloaded log yourself: `python3 scripts/ci_classify.py job.log --step "Python tests"`.
Try the comment without posting: `GITHUB_TOKEN=... GITHUB_REPOSITORY=reshdesu/mentat python3 scripts/pr_watch.py RUN_ID --dry-run`.

Security: the workflow runs on `workflow_run` with main's token, so it never checks out or runs PR code. It runs
main's scripts and reads runs only through the API. Log text and job/step names are PR-controlled and rendered inert
(fenced, escaped, plain characters). The comment is advisory, never a merge gate.
