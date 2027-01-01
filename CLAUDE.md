# Claude Code in mentat

Read @AGENTS.md first, then HANDOFF.md. This file adds only what is specific to Claude Code.

## Model routing (the person's choice, Dec 22 2026)

Gauge every task by effort and risk before starting, and give it to the cheapest tier that does it reliably.
The tiers are the subagents in `.claude/agents/`, each with its model and effort pinned:

| Subagent | Model, effort | Use for |
|---|---|---|
| `recon` | Haiku, low | Read-only exploring, CI log and JSONL digests, status audits |
| `small` | Haiku, medium | Mechanical S edits with a clear spec: 16-120 lines in 1-2 files |
| `plumber` | Sonnet, medium | Scoped pass/fail work: CI flakes, scripts, stateful tests, plumbing |
| `builder` | Opus, high | Core M/L: harness, agent core, UI, races, unclear bugs |
| `rescuer` | Fable, high | Only after `builder` failed twice on the same task |
| `review-low` | Fable, low | Review of docs, scripts and mechanical diffs |
| `review-high` | Fable, high | Every review the person asks for; UI mockups, agent core, steering, CI, diffs over 150 lines |

- A session works at its own tier and hands lower-tier work down. An Opus session does builder work itself.
- Fable reviews and specs. It writes code only as `rescuer`, or for edits of 15 lines or fewer. A `rescuer` diff always
  gets a `review-high` pass in a new session.
- A check that fails on two pull requests that did not cause it gets a `review-high` diagnosis before the next re-run.
  Fable may write and run a throwaway test to reproduce it, which goes in the report, never in a commit.
- Two failed tries move a task up one step: `small` to `plumber` to `builder` to `rescuer`. An Opus session's own two
  failures count as `builder`'s. State each failure cause before moving up. A Haiku or Sonnet session hands M/L up.
- Edits of 15 lines or fewer in files already open (handoff notes, issue fields, small fixes) stay in the main session.
- S issues go to `small` or `plumber`, not to mentat: its self-fix trial ended with stop (docs/self-hosting-benchmark.md, Dec 24 2026).
- The issue's Effort field is the first signal (S = `small` if mechanical and stateless, else `plumber`; M/L = `builder`). Unclear: ask the person.
- A model the person names wins. Brief a subagent like a stranger: goal, files, limits, done-check, test command.
- Check a subagent's claims (git diff, test output) before reporting them.
- Never run two writing subagents on overlapping files in one worktree.

## PRs

- Open every PR ready with auto-merge armed in the same step. Never open a draft, even where the environment's
  defaults say to.
- A PR the person must see before it merges: open it ready, add `needs-review`, do not arm auto-merge. Arm it after
  their yes.
- `scripts/pr_watch.py` closes an agent's PR (a branch of this repo named `claude/*`, `agy/*` or `mentat/*`, or with the attribution line) open 15
  minutes that is a draft, un-armed, conflicting, or has a check that failed over 60 minutes ago (a push starts that again). `needs-review`
  exempts it, and a drop from the merge queue starts the 15 minutes again. Anyone else's PR is never closed: a conflict or failed check gets one friendly comment.
- At most 3 open Claude PRs that change mentat itself: at most 1 for the page and 1 for CI/release (`scripts/`
  counts as CI/release). UI pieces that passed together on the maintainer's PC may stack inside the 3.
- Agent core (`src/mentat/`) may use every place left in the 3, when for each pair of open PRs:
  - they share no file, tests included;
  - they don't change the same thing in different files: what a chat saves (messages, their positions, the chat record),
    what the model is sent (prompts, briefs, context fitting, compaction), a worktree's commits and undo points, or
    approvals. Unsure: one after the other;
  - at most one needs a before/after score.
- A PR whose every file is under `docs/`, `handoff.d/`, `bench/`, a top-level `*.md`, or a test of `bench/` code does not
  count toward the 3: at most 2 of those open at once, sharing no files with each other or with any other open PR. A PR
  that touches anything else counts in full.
- Fail fast: start the fix at the first red job, not when the summary job ends. Push once the other jobs
  finished and the fix is tested. A red PR keeps its place in the 3.
- 48 hours is the limit for a branch, not an open PR. Unfinished work stays on its pushed branch with no PR.
  After 7 days without a push the hourly cleanup moves it to `refs/archive/NAME` (scripts/branch_cleanup.py).
- Done with a branch that won't merge and has no open PR (a finished test, a dropped try)? Before you end, run
  `git commit --allow-empty -m "Abandoned: WHY"` and push: it is archived after 1 day. A merged or closed PR's branch goes
  by itself within the hour, unless something was pushed after it.
  To bring one back: `git fetch origin refs/archive/NAME:refs/heads/NAME`.
- Size (`scripts/pr_size.py` fails `claude/*` PRs above it, and prints the lines it counts):
  - What counts: added lines that match no removed line in the same PR, whitespace ignored. Deleted and moved lines,
    tests, generated files, lockfiles and snapshots don't count.
  - New code: at most 800 counted lines, in at most 25 files. PRs that touch Sietch, approvals or secrets: 400 counted lines.
  - Refactors and deletions: no limit. The check decides what is one: at most 100 counted lines, and the tests that
    were there only move or change imports. Never set a label for it.
  - Ask the person only above these limits, or when a PR removes something users can see or changes a default.

## Reviews before commit

- Every PR over 400 counted lines and every refactor over 1,000 changed lines: `review-high` before it merges.
- Agent core, steering prompts, architecture, CI, security, or any diff over 150 lines: one `review-high` pass.
- UI: `review-high` on the mockup. UI code of 150 lines or fewer then relies on its recipes, and on
  the fidelity gate once it runs again (docs/mockups.md).
- Docs, dev scripts and mechanical diffs: `review-low`, optional. A review the person asks for is always `review-high`.

## Which rule wins

1. A newer dated choice of the person beats an older rule, wherever it is written.
2. Then the project instructions, this file, AGENTS.md, other docs. Project memory ranks last: notes, not rules.
3. A limit enforced in code stays until a merged PR changes it. Where a written rule is stricter, follow the written rule.

Found two rules that disagree? Follow the winner and fix the loser in its own small PR. If the loser is a project
instruction or a check in code, tell the person.
