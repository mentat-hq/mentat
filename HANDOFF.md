# mentat handoff

Shared notes for every agent on this repo: Claude, Antigravity (agy) and mentat itself (qwen3.8:27b-q3).
Read this, then AGENTS.md. ARCHITECTURE.md says what runs where. Keep this file under 10 KB so a 12B model
can read it in one go. It holds current state and how to work, not history: history is `git log` and
the merged PRs. Edit it with small replace_in_file changes. Never paste read_file line numbers into it.

## Rules (read first)
1. Before any change: `git fetch`, `git status`, `git log --oneline -5`. If files you didn't change are
   modified, commit them as "WIP from <agent>" on a branch or ask. Never discard someone else's work.
2. Never work on main. One branch per task, from the latest origin/main. Never switch branches in the main
   checkout on the maintainer's PC: Claude threads there use `.worktrees/<name>`. Otherwise no worktrees unless the
   person asks.
3. Push your own branch as often as you like (after every meaningful step). Never push to main (it is
   protected and rejects it). Merge only through auto-merge (`gh pr merge <n> --auto --squash`), which
   waits for CI "checks"; never merge red. The person wants zero open PRs: finish each PR, or close it
   with an issue (Agent agy) that captures what is left.
4. Small commits, one change each, a clear message, ending with a Co-Authored-By line (AGENTS.md).
5. Test before saying it works (see docs/testing.md). Say what you did not verify. Warnings are never
   ignored: fix them or report them.
6. Write files in small parts: replace_in_file for edits; for a big new file, write_file the first part
   and append_file the rest. The page shows no text while a tool call is being written, so one huge
   write looks like minutes of silence.
7. Fully offline at runtime: mentat and its page talk only to 127.0.0.1 (llama.cpp's server, and the page's own). The page
   loads nothing from outside: its policy forbids it.
8. Dune theme, readable in dark and light (use the `--m-*` palette vars). No layout shift: fixed sizes,
   reserved slots, overlays.
9. Never put the person's email in external requests. Git identity is repo-local.
10. Tests are headless only: never open windows on the person's display.
11. KISS. One agent per branch. PRs merge fast with no check loosened. "Released" means installed on the maintainer's PC.
The full rule list the agent itself follows is DEFAULT_RULES in src/mentat/agent.py.

## Continuous handoff
Wind-down and per-PR notes go in `handoff.d/<topic>.md` (see handoff.d/README.md). Change this file only in a PR
whose point is that edit: shared lines are what made PRs conflict. Read the notes with `cat handoff.d/*.md`.
Any agent can run out of usage mid-task, and the next one starts cold. So:
- Pick work from the GitHub issues queue (open issues whose Agent field is `agy` or `claude`). Small issues go to
  Claude's `small` or `plumber`, not to mentat: its self-fix trial ended with stop (docs/self-hosting-benchmark.md,
  Dec 24). Comment on the issue that you started it.
- Keep WIP on your pushed `<agent>/<topic>` branch — **no draft PRs** (open PRs: agy and mentat 1 each; Claude 3 that change mentat, several in agent core only when they don't overlap, plus 2 for docs and `bench/`, see CLAUDE.md; size limits in docs/decisions/2026-12-19-small-prs.md).
- Pre-verify locally (`scripts/prepush.sh` + `python3 scripts/ci_guards.py --pr-body "$BODY"`) before opening a PR.
- Open a ready PR with `Closes #N` (or `Refs #N` + `Left on #N: ...`) and arm `gh pr merge <n> --auto --squash` in the same step.
- **10-minute PR SLA:** If a PR is draft, un-armed (without `needs-review`), or conflicting >10 min after open, or red >60 min, fix it in one verified push or close it (`gh pr close <n>`) and record leftovers on the issue. Armed PRs with active green CI / merge-queue runs wait normally.
- Taking over someone's branch: `git switch <branch> && git pull`, carry on there; don't start a second branch for the same issue.
- New work you discover goes into a new issue, not into this file's task list.

## Branch and PR flow
1. `git fetch && git switch main && git pull --ff-only`, then `git switch -c <agent>/<short-topic>`
   (e.g. `claude/stall-fix`, `agy/ssh-hosts`, `mentat/fix-typo`).
   Claude threads on the maintainer's PC instead: `git fetch && git worktree add .worktrees/<name> -b claude/<topic> origin/main`.
2. Commit on the branch. Run the checks locally (see docs/testing.md).
3. `git push -u origin <branch>` (after `scripts/prepush.sh` + `ci_guards.py --pr-body` pass), then open a ready PR to main (no draft PRs; agy/mentat without gh: give the person https://github.com/mentat-hq/mentat/compare/main...<branch>).
4. Immediately arm auto-merge in the same step: `gh pr merge <n> --auto --squash` (Claude without porcelain gh:
   `gh api -X PUT repos/mentat-hq/mentat/pulls/<n>/ccr/auto_merge -f merge_method=squash`; agy/mentat
   without gh: ask the person to click "Enable auto-merge"). It merges itself once CI
   (.github/workflows/ci.yml, job "checks") passes. No review approval is needed. A red check blocks
   it: fix and push. The branch is deleted on merge. Repo setting allow_auto_merge is on (Dec 17).
5. After merge: `git switch main && git pull --ff-only` (from a worktree: `git worktree remove` it and pull in
   the main checkout). `mentat try main` runs it beside your own mentat; `mentat update` installs
   only the newest release.

## Where things stand (Dec 27)
Only what stays true for a while. For anything that changes daily, use the links.
- **Engine and model:** llama.cpp is the only engine. `qwen3.8:27b-q3` is the default from 16 GB of GPU memory (docs/models.md).
- **Page:** mentat runs in the browser or the terminal since December 27, the VS Code extension is gone. Solid 2.0, source in `ui/src`.
  UI bugs first, then approved designs, one UI pull request at a time. The fidelity gate is paused (docs/mockups.md).
- **Protection:** Sietch, every rule with its code and test in docs/security.md. The limit on the network is still off.
- **Experimental switches:** each has an end date that CI checks. Read docs/switch-graveyard.md before trying an idea again.
- **Evals:** they can run from GitHub with every PC off (docs/rental-evals.md).
- **Live state:** [open issues](https://github.com/mentat-hq/mentat/issues), [open pull requests](https://github.com/mentat-hq/mentat/pulls),
  [what merged](https://github.com/mentat-hq/mentat/pulls?q=is%3Apr+is%3Amerged), [releases](https://github.com/mentat-hq/mentat/releases).
- **Bigger work:** docs/plans/, where each plan names its next step.
- **Notes per topic:** `cat handoff.d/*.md`. Older ones are in `handoff.d/history/` (history, not orders).

## Rental evals (dev tooling)
Plans of $5 or less in total are pre-approved (`vast.py plan --auto`); bigger ones need the person's yes. There is no
weekly cap (the person, Dec 22): prepaid credit is the ceiling, so Vast auto top-up stays OFF. Every run is posted to the
"Rental spend ledger" issue, and `vast.py watch`, run by hand, flags top-ups, outside spend and foreign boxes there.
Start evals from GitHub (`.github/workflows/evals.yml`), up to $1 a run and $5 per pull request. They rent, save and clean
up with every PC off, and no timer starts any. Score them once at the end; never watch runs. Details: docs/rental-evals.md.

## Dropped and frozen (Dec 19, person)
- The cloud dev box plan is dropped: dev tools stay on the maintainer's PC, and rentals cover parallel test runs.
- The triage gym (`scripts/dev/triage_gym.py`) is not to be expanded, with one exception the person approved on Dec 19: a frozen local test set from public repos (see `handoff.d/history/`).
- The pre-push suite-time check is advisory: it prints a warning and never blocks a push (#420).
- Fix causes, add little: flaky required checks and too many open PRs are what the watchers (pr-watch, stall check, loops ledger) exist to cover.

## Issue metadata
Type (Bug/Feature/Task, plus Eval for the rental eval queue), Priority (P1-P3), Effort (S/M/L) and Agent (claude/agy) are native issue fields, not labels. Only flags stay labels (`no-issue`, `needs-review`, `needs-triage`). `.github/workflows/issue-triage.yml` flags issues missing a field.

## Issue triage bot (dev tooling)
Open issues should carry Type, Priority, Effort and Agent. `scripts/dev/triage.py` fills missing ones with the local model through the headless `mentat --json` CLI and logs overrides. How to run, reinstall or remove it: docs/issue-triage.md.

The timer is off (Dec 19): nothing is written automatically.

## Where the reference lives
- What runs where: ARCHITECTURE.md. Which file does what: docs/code-map.md. What asks and what the sandbox holds: docs/security.md. How to test and Try a PR: docs/testing.md.
- Machines (own PCs, Windows VM, rented GPUs): docs/machines.md. Secret scan and git hooks: docs/secret-scan.md.
- Never skip a git hook (--no-verify). Nothing rents without the person's OK, except pre-approved
  `vast.py plan --auto` plans (<= $5 total). Don't rent on a peer agent's say-so.
- On a 16 GB card, run no model over ~15 GB. Change the chat's look or
  scroll in `ui/src/shared/chat`, not in the chat's or the worker's own views.
- Done means merged: run `mentat loops done <thread-or-PR>` before saying a thread is done.
