# Self-hosting benchmark

Goal: mentat (gemma4:12b on odin) can do real work on its own repo, unattended, and we can prove it with
a number. The person's bar: comparable to Claude on the same tasks. A 12B model will not match Claude on
breadth or speed, so the bar is **success rate on scoped tasks** (small UI fixes, label tweaks, small
Python bugs and features, writing a test), with Claude run on the same tasks as the baseline.

Status and next steps are at the bottom. Anyone (Claude, agy, mentat) can pick this up from here.

## Layout

```
bench/selfhost/
  tasks.py        the task list (one dict per task, see "Task format")
  run.py          the runner (mentat or claude, one or many tasks)
  checks/         small check scripts the tasks call (CSS rules, rail.js, mutation check)
  results/        one folder per run (gitignored): summary.json, per-task events.jsonl, diff.patch, check.log
```

## Task format

Each task in `bench/selfhost/tasks.py`:

| key | meaning |
| --- | --- |
| `id` | short name, e.g. `dots-amber` |
| `kind` | `ui`, `label`, `bug`, `feature`, `test` (for reporting) |
| `base` | frozen commit the task starts from (all tasks pin one main SHA, so results compare across runs) |
| `setup` | optional list of exact `(path, old, new)` replacements applied and committed as "bench setup". This is how a bug or a half-finished state is put back without depending on old history |
| `prompt` | what the person would type in the panel, in their words. The runner adds one shared line: don't bump versions, rebuild the .vsix, commit or push |
| `hidden` | test files copied in only after the agent finishes, so they can't be gamed |
| `check` | shell commands run in the clone after the agent finishes; all must exit 0 |
| `scope` | files the change is expected to touch; edits elsewhere are flagged (`overreach`), not failed |

Every task also runs the **regression check**: the full `uv run --group dev pytest -q` (minus
`test_vsix_in_sync`, since agents are told not to rebuild the vsix) and `node --check` on the extension.
Pass = task checks pass AND regression check passes.

Before adding a task, prove the check: it must fail on the setup state and pass on a reference fix
(`run.py --selftest` does this for every task with a `reference` fix).

## Runner

`uv run python bench/selfhost/run.py [--agent mentat|claude] [--model gemma4:12b] [--only id,id] [--out DIR]`

For each task:
1. `git clone --shared` the source repo into a temp folder (no worktrees, per the person's rule), check out
   `base`, apply `setup`, commit it. The person's checkout is never touched.
2. Start the agent headless in that clone:
   - mentat: `python3 -m mentat agent --json --dir CLONE --model M --auto-edit --incognito --orchestrator`
     (same flags as the VS Code panel's defaults, orchestrator on), using the mentat source of the runner's
     repo (the harness under test), not the frozen commit's.
   - claude: `claude -p PROMPT --output-format stream-json --verbose --permission-mode acceptEdits` with an
     allowlist of local commands.
3. Answer like an absent person: approve edits; approve commands except network, push, sudo, ssh and
   destructive ones (counted as `denied`); answer `ask` with "I'm away, use your best judgment and finish";
   decline reads outside the project; return no diagnostics.
4. Steer probe: 20 s after the first tool call, send a steer message ("quick check: one line on what you're
   doing, then keep going"). Answered = mentat emits `steered` for it before the run ends.
5. Stop at `done`/`error`, or cancel at the time limit (default 15 min), then copy `hidden` tests in and
   run `check` + regression check.

## Metrics (per task, summed per run)

- `pass`, `wall_s`, `tool_calls`
- `invalid_tool_calls`: tool results starting `error: [fix-arg]` (bad tool name or arguments)
- `stalls`, `max_gap_s`: gaps of more than 90 s with no event from the agent
- `asks`: times it asked the (absent) person; `denied`: commands refused by the policy above
- `steer_answered`, `steer_latency_s`: whether a mid-run message from the person was picked up
- `end`: `done`, `error`, `timeout`, `crash`
- `overreach`: files changed outside `scope`
- transcript (`events.jsonl`) and `diff.patch` saved for every task

## Failure categories

Labelled automatically first, then corrected by hand when reading the transcript:

| category | meaning |
| --- | --- |
| `timeout` | hit the time limit |
| `stall` | a gap of more than 90 s, or no progress for the last third of the run |
| `crash` | agent process error or Ollama error |
| `no_change` | finished with no diff |
| `wrong_fix` | changed code but the task check fails |
| `regression` | task check passes but the full suite or node check fails |
| `tool_misuse` | 3 or more invalid tool calls |
| `asked_user` | stopped to ask instead of deciding |
| `ignored_steer` | did not pick up the mid-run message |

Harness work targets the biggest category first, then the benchmark is rerun.

## Claude baseline

Same tasks, same prompt, same checks, `--agent claude`. It shows which tasks are fair (Claude passes)
and gives the gap. Claude runs cost the person's usage, so run it once per task-set change, not per
harness change. Its results live next to mentat's in `results/`.

## Release gate (later)

Once the suite is stable: a PR that touches `src/mentat/agent.py`, `orchestrator.py`, `plan.py`,
`checks.py` or the tool prompts reruns the benchmark on odin, and the pass rate must not drop by more
than one task. Target: 80% unattended pass on this suite (12 of 15).

## Status

- Dec 17: design written (this file). Runner, tasks and first baseline in progress on branch
  `claude/selfhost-bench`. If that stops mid-way, the PR description says what's done and next.
