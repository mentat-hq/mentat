# Issue triage bot (dev tooling, not a mentat feature)

Every open issue needs a Type, Priority, Effort and Agent (native GitHub issue fields, see HANDOFF.md).
`.github/workflows/issue-triage.yml` flags issues missing one with `needs-triage`. `scripts/dev/triage.py` fills the
gaps on a maintainer's PC with the local model, so nobody has to.

- **What it does:** for each open issue missing a field it asks the model (the one mentat runs on this machine, `TRIAGE_MODEL` or
  `--model` to change) for the four values plus a one-line reason, sets only the missing ones, comments with the
  reason and removes `needs-triage`. It never overwrites a field a person set.
- **Through mentat's own CLI:** by default each question goes through the headless `mentat --json` (PLAN mode, an
  empty temp folder, `--incognito`, checks off), so every triage run also tests the CLI. The answer is
  read from the last `done` event and checked against the allowed values (one retry if it is malformed). A CLI
  failure is logged in `runs.jsonl`: file it as a bug. `--via direct` asks mentat's engine directly (JSON mode).
  Known CLI gaps: issues 375 (piped `--once` output mixes thinking into the answer) and 376 (no temperature
  option, so answers vary between runs).
- **Agent** is `claude` or `agy`, never `mentat`: small fixes go to Claude since the self-fix trial ended with stop
  (docs/self-hosting-benchmark.md, Dec 24).
- **Large issues:** for Effort L it also comments a one-line suggested split (steps in order).
- **Why it is not a user feature:** it talks to GitHub through the maintainer's `gh` login. As a user feature it would be an
  explicit `mentat triage` command, off in offline mode, like Try PR. Decide that after measuring accuracy.
- **Timer:** `scripts/dev/install-triage-timer.sh` installs `mentat-triage.timer` (every 30 min). Each tick first runs
  `triage.py --check` (no model, one `gh` call) and only joins the GPU queue (`gpu-run.sh`, so it waits for an idle
  Ollama and 6 GB free RAM, and is stopped by the RAM watcher) when there is work. `flock -n` stops ticks piling up.
- **Install on a new PC:** `scripts/gpu-wait.sh --install && scripts/dev/install-triage-timer.sh`
  (needs `gh auth login` with the `user` scope for issue fields). `--remove` uninstalls.
- **Run by hand:** `scripts/dev/triage.py --dry-run` (prints, sets nothing), `--check`, `--eval` (asks the model about
  issues that are already fully set and prints its accuracy per field), `--limit N`, `--dry-run --all --out FILE` (picks for every open issue, as JSON lines, for spot checks).
- **Logs** in `~/.local/share/mentat/triage/`: `runs.jsonl` (what it set and why), `overrides.jsonl` (a person later
  changed a value it set: accuracy = 1 - overrides / values set), `service.log`, `state.json`.
- **Other agents:** you can rely on it, but set all four fields yourself when you file an issue; the bot is the
  fallback. Change a wrong value in the issue sidebar and it is logged as an override.

## Model choice
mentat's own model since Dec 24, so no second model is needed (docs/decisions/2026-12-24-no-reviewer.md). `qwen3.8:27b-q3` hasn't
been scored on this yet; the baseline below is `nemotron-3-nano:4b`'s. A first `--eval` of `gemma4:12b` against the 41 issues the person had triaged by hand
matched Type 33, Priority 12, Effort 22 and Agent 27 (of 41): Priority is a judgement call, so expect overrides.
Comparing models properly is a rental eval that needs its own approved plan (issue 334).

## Triage gym: the scorer for every triage change (#403)
`scripts/dev/triage_gym.py` triages a frozen set through the headless CLI (temperature 0, seed 1, 3 runs) and
reports, per field, accuracy with a 95% Wilson interval (counted over items), the majority-class baseline,
off-by-one accuracy for ordinal fields, a confusion matrix, unanswered items (counted as misses), the spread
between runs, and accuracy and coverage where all runs agreed. A triage change is kept only if the gym's
real-issue score goes up. No timer and no ticket generation yet (see #403 for the gates).

- **Sets**, frozen once in `~/.cache/mentat/triage-gym/` (outside the repo and the prompts; `--freeze` rebuilds):
  `ado` = the 36 Jotter work items in Azure DevOps `reshdesu/mentat-triage-test`, scored against
  `~/.cache/mentat/ado-seed/answer-key.json` (area, priority, kind; only title and description are sent).
  `github` = mentat's issues with all four fields set by hand (49 on Dec 19), minus any the bot set.
- **Run:** `scripts/dev/triage_gym.py` (both sets), `--set ado --runs 1`, `--limit 3` for a smoke test,
  `--mentat "uv run python -m mentat"` to test a branch. Under the GPU queue: `~/.cache/mentat/gpu-run.sh triage-gym ...`.
  Results go to `~/.local/share/mentat/triage/gym/<time>.json`.

**Baseline, Dec 19** (`nemotron-3-nano:4b`, 3 runs, 0 unanswered):

| Set | Field | Accuracy [95% CI] | Majority | Off-by-one | Run spread | All-agree coverage / right |
|---|---|---|---|---|---|---|
| ado | area | 84% [68-93] | 33% | | 3 pts | 91% / 90% |
| ado | priority | 48% [32-65] | 36% | 96% | 6 pts | 91% / 50% |
| ado | kind | 88% [72-95] | 44% | | 0 pts | 94% / 90% |
| github | Type | 67% [53-79] | 45% | | 6 pts | 88% / 72% |
| github | Priority | 41% [28-55] | 43% | 93% | 0 pts | 94% / 41% |
| github | Effort | 56% [42-69] | 53% | 92% | 4 pts | 82% / 60% |
| github | Agent | 12% [6-24] | 57% | | 0 pts | 96% / 13% |

Runs differed by up to 6 points at temperature 0 with a fixed seed. The cause: each run used a new temp folder,
and the folder's path is part of mentat's system prompt. The gym and `triage.py` now use one fixed empty folder;
re-measured with the fixed folder: 0 points between 3 runs on every field (GitHub Type, ADO area, priority, kind),
so the "under 2 points" gate is met. `triage.py` now passes `--temperature 0 --seed 1`, so it
needs a mentat with PR 406 (`mentat update`). Agent is far below the majority baseline, so it should be decided by rules, not the model.

**Prompt v2, Dec 19** (`--prompt v2`: one question per field, definitions, made-up examples that are never gym
items, and an "unsure" answer): GitHub Type 71% [57-82] (v1 67%), Priority 52% [39-66] (v1 41%), Effort 54%
[40-67] (v1 56%). Agent has no v2 prompt: a keyword rule only reaches the majority baseline, because the labels
look like routing history, so it needs redefining first. The model never answered "unsure".
Type is 71% on the all-runs-agree subset, under the 80% gate, so nothing is written automatically. Bug is
over-predicted (16 Features and 12 Tasks were called Bugs). Note that at temperature 0 with a fixed folder all
runs agree, so "3 of 3 agree" says nothing; a real agreement gate needs different seeds or prompt wordings.

## Filing

These rules keep the open list to this week's work. Goal (the person, Dec 22): 0 open issues each Sunday.

- **Fits one PR, done this week** (Effort S or M). Whoever files it checks.
- **Bigger work is a plan:** `docs/plans/<topic>.md`. The top names its next issue, or what it waits for. File only
  that slice.
- **Bugs are always filed and stay open until fixed.** A bigger one takes several `Refs #N` PRs.
- **One problem per issue**, quote the log line, and set Type, Priority, Effort and Agent as issue fields, never as
  labels or body text: `gh api -X PATCH repos/mentat-hq/mentat/issues/N -f type=Bug` (Bug, Feature, Task; Eval only for
  a rental with an `eval` spec block, docs/rental-evals.md), then `gh api -X POST repos/mentat-hq/mentat/issues/N/issue-field-values --input -` with
  `{"issue_field_values":[{"field_id":51634423,"value":"P2"},{"field_id":51634426,"value":"S"},{"field_id":51642352,"value":"claude"}]}`
  (Priority, Effort, Agent). `issue-triage.yml` deletes labels named like a type, priority, effort or agent.
- **Search open and closed issues first** (`gh api repos/mentat-hq/mentat/issues?state=all`); comment on a match instead of filing.
- **Not this week, blocked or undecided:** label `parked`, say why in one line, close as not planned.
  `is:issue label:parked` is the list; reopening one schedules it. Something the person asked for needs their yes.
- **Eval ideas** are a line in the plan they serve (`docs/plans/`). Once one has an `eval` spec block, file it as a
  Type Eval issue (docs/rental-evals.md). The old list, #366, is closed.
- **Scripts never file issues.** They comment on a fixed issue number (the rental ledger is #345, `MENTAT_SPEND_ISSUE`,
  closed on purpose).
- **The PR that finishes an issue says `Closes #N`.** A `Refs #N` PR adds a `Left on #N:` line saying what remains
  (checked by `pr-issue-link.yml`).
- **Issues left open after their last PR merged** get a comment from `merged-issue-flag.yml`
  (`scripts/merged_issue_flag.py`, daily): every PR that mentions the issue has merged and the last one is 3 days old,
  what is left? One comment until another PR merges, at most 10 a run. It never closes or files issues; answer it by
  closing the issue or saying what remains.
- **Sunday count,** by the thread that keeps the issue queue: issues open, issues parked that week, and plans with no
  next issue. Never close real work to lower it.
