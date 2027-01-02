# Self-hosting benchmark

Most scores here are older than Dec 23 2026 and come from gemma4:12b on Ollama. Today's default is qwen3.8:27b-q3 on llama.cpp. Scores from
different engines are never compared.

Goal: mentat can do real work on its own repo, unattended, and we can prove it with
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
  results/        one folder per run (gitignored): summary.json, per-task events.jsonl, steps.jsonl, diff.patch, check.log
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
1. Copy `base` and its history into a new repo in a temp folder (no worktrees, per the person's rule), apply `setup`, commit
   it. No later commit is in there, so its git can't show the merged fix. The person's checkout is never touched.
2. Start the agent headless in that clone:
   - mentat: `python3 -m mentat --json --dir CLONE --model M --auto-edit --incognito --orchestrator`
     (same flags as the VS Code panel's defaults, orchestrator on), using the mentat source of the runner's
     repo (the harness under test), not the frozen commit's.
   - claude: `claude -p PROMPT --output-format stream-json --verbose --permission-mode acceptEdits` with an
     allowlist of local commands.
3. Answer like an absent person: approve edits; approve commands except network, push, sudo, ssh and
   destructive ones (counted as `denied`); answer `ask` with "I'm away, use your best judgment and finish";
   decline reads outside the project; return no diagnostics.
4. Steer probe: 20 s after the first tool call, send a steer message ("quick check: one line on what you're
   doing, then keep going"). Answered = mentat emits `steered` for it before the run ends.
   On a rented card the main checkout, the other tasks' folders, the results and GitHub are closed to the run's commands
   meanwhile, and what they leave in `/tmp` or the home folder is deleted (`outside.py`, issue 1609). `apt-get` fails in a
   run's commands there since then, and so does everything on GitHub. Anywhere else these stay open.
   A run that looked for the finished code, found or not, gets the category `looked_outside` and never counts as a pass.
   Scores from before Dec 30 2026 had neither: a pass there may be a copied fix.
5. Stop at `done`/`error`, or cancel at the time limit (default 15 min), then copy `hidden` tests in and
   run `check` + regression check.

**Engine.** `--engine ollama|llamacpp` picks mentat's model engine (default: `MENTAT_ENGINE` if set, else llama.cpp,
mentat's default engine since PR 754). `summary.json` records it under `engine`: for llama.cpp the
`llama-server` build and each GGUF's size and sha256, for Ollama its version and the model digest. Summaries without the
field are Ollama. Scores on different engines are separate series and are never compared: `--summary` refuses to merge them.

### On a rented GPU (Vast.ai)

`bench/remote/vast.py` runs the same runner on a rented card and always destroys it: `search --tier high|low`
(a single 4090 with 24 GB, or a single 3060 with 8 GB or more; reliability > 0.99, cheapest by price plus
download cost, hosts in China skipped unless `--allow-cn`), `run --tier T --run NAME --cap DOLLARS --hours H
[--only ids] [--interruptible] [-- run.py args]`, `list`, and `kill` (every mentat-bench instance). It rents
an `ubuntu:24.04` box over ssh, sets up mentat's own engine (below), clones mentat at `--commit` (default
origin/main), runs `bench/selfhost/run.py` and
rsyncs `results/<run>` into `~/.cache/mentat-bench/results/<run>-vast-<tier>` every 5 min and at the end,
with `vast.json` (offer, instance, cost). A finally/signal handler, a detached reaper process and the main
loop each destroy the box at the dollar cap or the wall-clock limit. Remote cards need their own baseline:
compare pass/fail with a local run, never timings.

Every box uses mentat's own engine: `mentat engine install` (the pinned llama.cpp build), `mentat engine get` for
each model, `mentat engine models --json` saved as `models.txt` (every file's sha256), `mentat engine start`, then
`bench/remote/engine_probe.py` for tok/s. A `--commit` without those commands is refused before anything is rented.
Ollama boxes and the prebuilt Ollama image (`reshdesu/mentat-bench`) were removed on Dec 24 2026. `guards.PROBE`
counts the engine's model folder, so the slow-download check covers the model files.

Spending needs the person's approval (rule, Dec 18). `plan` (same tier/cap/hours flags plus `--why`, `--what`,
`--boxes`, optional `--ceiling`, default boxes x cap) checks the credit keeps the $1 reserve, prices the cheapest
offer, saves `~/.cache/mentat-bench/plans/<id>.json` and prints the plan for the person. The id is a hash of
what they saw, so editing the file voids it. `run` refuses without `--approve <id>` (or `MENTAT_VAST_PLAN`) and
checks tier, model, bid mode, run-name prefix, cap and hours against the plan, and that the plan has a free box
and room under its ceiling: finished runs count their own cost, running ones their full cap, runs whose
process died without a record their full cap. A run's cost is price x time + download, or the credit drop
when it was the only box (never the account-wide drop with others running: PR 222). `sweep [--dry-run]`
destroys `mentat-bench` boxes older than 10 min that no live `reap` process (any copy of the script) or run
watches. Code: `bench/remote/plan.py`; tests: `tests/test_vast_plan.py`.

Money guards (Dec 18, after caps too tight to finish, 25-minute downloads and boxes lost before saving;
`bench/remote/guards.py`, tests `tests/test_vast_guards.py`):
- `plan --tasks N` reads every past run's `vast.json` + `summary.json` for the tier (setup time at the 75th
  percentile, seconds per finished task) and refuses a cap or hours that can't finish N tasks with a 25%
  margin, saying what would. `--partial-ok` allows it and the plan text says how many fit. With no past runs
  it uses a prior (15 min setup, 10 min per task) and says so.
- Offers are ranked by the whole run's expected cost: price x (run time / card speed + boot + model pull at
  35% of the advertised `inet_down`) + bandwidth, over reliability.
- Setup runs in the background and is watched every 15 s: a model pull under 20 MB/s over 90 s
  (`--min-mbs`), or a box not ready 12 min after ssh came up (`--ready-within`), is destroyed at once.
  `--image` takes another Docker image (default `ubuntu:24.04`); setup skips apt when the image has the tools.
- Every run ends with the plan's report (spent vs the plan's estimate, tasks finished, dollars that bought no
  result, boxes dropped early, lessons), also appended to `~/.cache/mentat-bench/plan-reports.jsonl`;
  `vast.py report [PLAN_ID]` reprints it. The ledger lines now carry setup time, tasks done, waste and the
  measured pull speed.

First test (Dec 18): `reviewer-desc` on a 3060 12 GB in Poland at $0.055/h, PASS. 26 min rented (20 of them
setup, mostly the model download), $0.056 of credit, about twice the price x time estimate (bandwidth and
storage), so the runner adds the download to its estimate and the cap also watches the credit itself.

### A second copy of the results (Dec 24 2026)

The raw results are the only record of a run, and saved runs are replayed to test new ideas. `scripts/bench_backup.sh` keeps an
encrypted copy of `~/.cache/mentat-bench` and the chat tests in a place of your choice, with [restic](https://restic.net):

- **Set up once:** `scripts/bench_backup.sh --to PLACE`. PLACE is a folder, or a bucket of any S3-style service as
  `s3:https://HOST/BUCKET`. The bucket's key goes in `~/.config/mentat/bench-backup.env` (see the script's header).
- **Every day by itself:** `scripts/bench_backup.sh --daily`.
- **Save the password** in `~/.config/mentat/bench-backup.key` in a password manager. If this machine dies, the copy is unreadable
  without it.
- **What a run proves:** a seventh of the copy is read back (all of it each week), and one finished run is restored and compared.
- **Get everything back on a new machine:** `restic -r PLACE -p KEYFILE restore latest --target DIR`, then
  `run.py --summary DIR/.../<run>`.

Files stay the original. DuckDB (`bench/analysis/views.sql`) only reads them.

## Metrics (per task, summed per run)

- `pass`, `wall_s`, `tool_calls`
- `invalid_tool_calls`: tool results starting `error: [fix-arg]` (bad tool name or arguments)
- `stalls`, `max_gap_s`: gaps of more than 90 s with no event from the agent
- `asks`: times it asked the (absent) person; `denied`: commands refused by the policy above
- `steer_answered`, `steer_latency_s`: whether a mid-run message from the person was picked up
- `end`: `done`, `error`, `timeout`, `crash`
- `overreach`: files changed outside `scope`
- transcript (`events.jsonl`; `run_start` holds what each worker was told, the conductor's notes included) and `diff.patch` saved for every task, and the end of the engine's `server.log` for one that fails
- `seed` and `env`: the sampling seed and every `MENTAT_` setting of the run, in `summary.json` next to the commit and
  the model's checksum. Names that look like a key, token, secret or password are left out
- `steps.jsonl`: the files after every tool call that changed them, and every test result (#709). `steps.replay()` walks a
  clean clone through a saved run, so an idea that acts mid-run can be graded without a model. mentat never sees the recorder
- `requests.jsonl`: every request to the engine exactly as it was sent, each message stored once (`src/mentat/requestlog.py`).
  `moment.py FILE` lists them; a decision test can send picked ones again with and without an idea (moment tests, below)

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
`checks.py` or the tool prompts reruns the benchmark on the baseline's kind of card, and the pass rate must not drop by more
than one task. Target: 80% unattended pass on this suite (12 of 15).

## Status

- Dec 17: design, 15 tasks and runner merged (PRs 115, 117). `run.py --selftest` = 15/15 checks proven.
- Smoke run on main 157cbb6 found the orchestrator hang: the worker's approval/diagnostics replies were
  eaten by the main loop, so every run froze after its first edit. Fixed in PR 116.
- Runner additions (PR after 117): `steer_ends_run` category, `--no-steer`, `--summary DIR DIR` merges
  reruns, stops if the `--harness` folder disappears.

## First baseline (Dec 17, local RTX 4060 Ti, gemma4:12b, orchestrator on, harness = PR 116 / main aa3aa9b)

Results on that PC: `~/.cache/mentat-bench/results/` (`mentat-gemma4-hangfix` = first 7 tasks,
`mentat-gemma4-main-rest` = last 8, rerun after the first harness folder was deleted mid-run; `claude`).

| | mentat (gemma4:12b) | Claude (CLI default model) |
| --- | --- | --- |
| passed | **11/15 (73%)** | **15/15 (100%)** |
| median time, passing task | 284 s | 24 s |
| invalid tool calls | 0 | 0 |
| hangs | 0 (after PR 116) | 0 |
| cost | local | $3.78 total |

mentat failures:

| task | category | what happened |
| --- | --- | --- |
| dots-circles, dots-no-shift, plan-checkbox | `steer_ends_run` (3) | The mid-run "quick check, then keep going" message got a one-line answer, and that answer ended the run as `done`, with no edit made. |
| checks-bash | `wrong_fix` + flailing (1) | Used label `bash syntax X` instead of the asked `bash -n X`, broke indentation in `failure_note`, made 99 tool calls, left 5 scratch `test_*.py` files at the repo root, and hit the 900 s cap. |

Other findings:
- About 190 s of each mentat task is the cross-family review step (the qwen3.5:9b load plus the review).
  That's most of the time gap to Claude on small tasks.
- Scratch files: md-fence left `test_fix.py` at the repo root; checks-bash left 5.
- Without the steer probe, mentat probably passes 14/15. The steer failure is real, though: the person
  does send mid-run messages.

Next (in order, each has an issue labeled agy):
1. #121 Steer must not end the run: answer the status question and keep working (fix in the orchestrator/worker
   steer path). Rerun `--only dots-circles,dots-no-shift,plan-checkbox`.
2. #122 Spec adherence and flailing: when the prompt gives exact strings, the plan should quote them. Stop
   after N edits to the same file without passing checks. Delete scratch files before finishing.
3. Rerun the full suite on main. With 80% reached and stable, wire up the release gate.

## Self-fix pilot (Dec 24 2026, #297)

**Verdict: stop.** mentat fixed 1 of 3 of its own small bugs with nobody watching. The rule, written before the runs, asked for 2.
Small bugs go to Claude, and the code only self-fix used is deleted. The trial's own code is in git at e391878.

Each bug ran on its own rented RTX 4060 Ti with qwen3.8:27b-q3, on commit e893a08: up to 3 tries of 15 minutes, each from a fresh
copy with up to three lines on how the one before ended. A try that ran out of time was a failed try. A hidden test decided.

| bug | tries | result | cost |
| --- | --- | --- | --- |
| first bullet under a heading (`markdown.js`) | wrong fix in 8 min, then right in 8.5 min | fixed on try 2 | $0.11 |
| a skipped test hides one with a longer name (`focused.py`) | 3 ran out of time | not fixed | $0.18 |
| gemma's thinking marker in a reply (`agent.py`, #808) | 3 ran out of time | not fixed | $0.16 |

$0.64 in all, with $0.19 for four cards that failed in setup before any try. One model, one kind of
card, one seed and three bugs: enough for the rule, not for a success rate. Whether more time would have fixed the other two is not known.

## A second slot for the conductor (Dec 25 2026, on for 16 GB cards)

The conductor answers in a slot of its own while a worker runs. The worker's context is 26k since then, not 32k, so a score
from a 16 GB card before and after this change differs in that. qwen3.8:27b-q3, one rented 4060 Ti, seed 42.

- Answers during fixed work: 6.7 s at the median with two slots, 15.2 s with one. During a coding task: 8.6 s and 15.1 s.
- Coding (GitHub run 51754288936, commit 24d9d83a): the tasks that passed in the full score of Dec 25 with one slot, quickest
  first. 10 of 12 pass with two slots. pr143 was lost (it hit the 30 minute limit), pr255 failed with one slot too.
- The rule, written before the run: 4 lost tasks delete the slot, fewer keep it. So a big loss is ruled out, a small one isn't.

## Tasks from merged PRs (Dec 18)

`bench/selfhost/from_prs.py` turns merged Claude (`claude/*`) and agy (`agy/*`) PRs into tasks, so the suite grows
with real mentat work and every task has a known solver to compare against.

    python3 bench/selfhost/from_prs.py --limit 100      # scan; writes bench/selfhost/pr_tasks.json
    python3 bench/selfhost/run.py --selftest --prs      # prove each reviewed task
    ~/.cache/mentat/gpu-run.sh bench-prs python3 bench/selfhost/run.py --prs --out ~/.cache/mentat-bench/results/<name>

For each merged PR that changed `tests/test_*.py` and some code (at most 12 code files):

- `base` = the merge commit's parent; `reference_commit` = the merge commit (the author's real fix).
- `hidden` = the PR's test files as merged. `check` = pytest on the **fail-to-pass** tests only: those that
  fail on base (with the new test files copied in) and pass on the merge commit. A PR with none is skipped.
- `prompt` is drafted from the linked issue (the problem, written before the fix), with code blocks, file
  pointers and "how to fix" sentences dropped, else from the PR title. `new_names` lists names the tests call
  that don't exist on base (the interface): the prompt must state them, or the task tests guessing, not skill.
- Drafts have `"reviewed": false` and don't run. A reviewer rewrites the prompt in the person's words (the
  problem and the interface, never the fix) and sets `"reviewed": true`; later scans keep reviewed entries.

`run.py --prs` runs the reviewed PR tasks; they stay out of the 15-task suite so its numbers compare across runs.

## Rules from the gap (Dec 18)

`bench/selfhost/gap_rules.py RESULTS [--claude CLAUDE_RESULTS] [--writer claude|ollama:MODEL] [--apply]` takes
each task mentat failed that Claude or agy solved (the Claude run's passing diff, or the merged PR of a PR task)
and puts the two attempts side by side: category, tool steps, files read more than once, files touched, final
words, the failing check. A writer model proposes one general rule per gap, or NONE with the existing rule that
already covers it. Output: `RESULTS/proposed-rules.md`. `--apply` appends the rules to `.mentat/rules.md` only
while it stays under 3000 characters and lists the rest as over budget. Rules are reviewed in the PR before merge.


### First run on the PR tasks (Dec 18, local RTX 4060 Ti, gemma4:12b, harness 6c9cfec, review on)

**0/6 passed.** Claude or agy solved each one in the merged PR. `~/.cache/mentat-bench/results/20261218-0041-prs-baseline`.

| task | category | s | tools | gap (gap_rules.py, Claude as writer) |
| --- | --- | --- | --- | --- |
| pr150 | wrong_fix | 316 | 25 | an edit indented line 1 of agent.py; never imported it, so every test module failed to load |
| pr146 | no_change | 512 | 36 | read orchestrator.py 23 times, tried a whole-file write, reverted, no diff |
| pr143 | timeout | 900 | 47 | left an IndentationError in agent.py, spent the time on a scratch script |
| pr109 | wrong_fix | 486 | 58 | top-level `import yaml` (not a dependency) broke every test import |
| pr107 | timeout | 900 | 80 | broad new try/except broke 23 tests, then 38 re-reads instead of undoing |
| pr49 | timeout | 900 | 105 | deleted a working function, added `import ssh_mod`, 48 re-reads, tests only at the end |

Four of six left agent.py unimportable. Rules 17 and 18 in `.mentat/rules.md` come from these gaps; the
edit check (below) covers the syntax half in the harness. Feature-sized PR tasks are much harder than the 15-task
suite (73%): use them to see where the harness breaks, not as the release gate.

## The smoke set (Dec 18)

Smoke set (`run.py --smoke`): reviewer-family, env-local, checks-bash (the Dec 17 failures) and
always-allow, a replay of the Dec 17 evening dogfood task (base eaee84a; its reference is the real fix,
357b162). always-allow is outside the 15-task suite so the suite stays comparable; use `--only` or `--smoke`.

## Harness switches (Dec 18)

Experiments in `src/mentat/switches.py`, each off by default, each one env var (`MENTAT_<NAME>=1`, inherited by
workers) or `run.py --switch NAME[,NAME]` (the others are forced off). None depends on the model.

**Every experiment ends** (the person, Dec 22): before it is built, write down its deciding test, the result that ends it and
a date at most two weeks out. The date goes in `switches.ENDS`; past it, `scripts/ci_guards.py` and the tests fail. Stop as soon as the result can't change. It ends on for good (the switch itself goes), or deleted, with a line in
[switch-graveyard.md](switch-graveyard.md).

| switch | what it does | aimed at |
| --- | --- | --- |
| `SLIM_TOOLS` | trims worker Turn-0 tool schemas to core coding tools (`read_file`, `outline`, `search`, `replace_in_file`, `replace_lines`, `write_file`, `append_file`, `run_command`, `ask_user`, `submit_plan`), loading SSH and `gpu_status` tools only when the task mentions them. On by default: `--switch NO_SLIM_TOOLS` turns it off for an A/B | Turn-0 prompt bloat on 8k–16k contexts and diluted 12B attention (#483) |

**Did it fire?** Every switch above counts itself in the trace's `guards`
(names: docs/trace-schema.md). A switch that never fired in a run gets no credit or blame for that run.

### The search and the charts as a tool: on for good since Dec 30 2026

A worker gets the tool `chart` when the person names a csv, tsv or parquet file or the project has one in its first two levels, and DuckDB is there or can be fetched. It was the switch
`CHART_TOOL`. Both tests ran fourteen made-up files with the tool and without it, on a rented 4060 Ti with qwen3.8:27b-q3. The plan was
`bench/ladder/chart-tool.py` (last on main at d0bd5b61; the second test's version is commit a0cf35b0, on the branch of its pull request).

| test | right with it | right without | median time with it | without | bar |
| --- | --- | --- | --- | --- | --- |
| Dec 28, Actions run 52347331748 | 11 of 14 | 9 of 14 | 130 s | 259 s | 3 more right: failed |
| Dec 29, new files, Actions run 52674212429, $0.29 | 14 of 14 | 6 of 14 | 182 s | 280 s | 11 right, no fewer than without, at most 70% of the time: passed |

The second bar was written after the first test had shown the halved time, and before the second ran. The files were ones that the search alone gets right,
so this says nothing about files where it is wrong. What the tool's place in the prompt costs a coding task in a project with a data file wasn't measured.

### `NETGATE`: the sandbox without a network of its own (ends Jan 9 2027)

With `MENTAT_NETGATE=1`, commands in the sandbox reach the trusted sites, the package servers in `src/mentat/packagehosts.json`
and this computer's own servers, except known proxies. A server here that fetches pages for others stays a way out. It is not a switch for the model, so no bench run decides it, and it has no
count in the trace. The deciding test replays about 60 made-up commands with the switch off and on, against a fake server here:

- **Dropped** when the median command takes over 50 ms longer, any command asks that didn't ask before, more than 5% of the
  commands without network use end differently, or more than 10% of the package installs fail.
- **On for good** otherwise, after one real read-only install per package manager on CI.
- A computer where the shared sandbox can't start gives no verdict.

Run it with `uv run --group dev python scripts/dev/netgate_replay.py`. mentat runs each command itself in Hands-off, twice off and twice
on, in turns. A command that fails or changes its answer with the switch off means no verdict.

First result, Dec 26 2026, Linux, the same in two runs of 74 commands:

- All 48 commands without network use ended the same, with no extra question and 13 to 21 ms more per command (median).
- 2 of 24 installs and downloads failed: one that starts with an empty environment, and a program that doesn't look at the proxy
  variables. Such programs lose the network under this switch.
- With `--real`, uv, pip, npm, cargo, a git clone and a Hugging Face file each installed from the real servers, off and on.
- With `--more`, Maven (3 and 4), Gradle, Go and `git lfs` each installed from the real servers. None of the real installs may fail.
- A command that sets `MAVEN_OPTS` or `GRADLE_OPTS` itself loses the network. The project's own values stay in front of the gate's.
- Not working under this switch: ssh, `dig`, databases on another computer, `fetch()` in Node before version 24, and Java programs
  other than Maven and Gradle. A note says so.
- On GitHub (Dec 26 2026) the rules hold too: Linux and a new WSL Ubuntu each lost the same 2 of 24, and all 12 real installs
  worked. On GitHub's Linux 2 of the 48 other commands failed as well: the computer's own name came from a name server there.
  Since then the sandbox gets a hosts file in which that name leads to the computer itself.
- Not tried: `git lfs` files on GitHub itself.

### `OUTSIDE`: no network after text from outside (ends Jan 10 2027)

With `MENTAT_OUTSIDE=1`, a chat that has read a web page, a ticket, a database's answer or a file from outside the project runs its
later commands in the sandbox without the network. Package servers and this computer's own servers still work. It stays so when the
chat is opened again. A set of made-up commands decides: **dropped** when text from outside gets something sent out without a card,
more than 10% of the commands without network use end differently, or more than 6 of 100 real runs show a card. Else on for good.

The 10% depends on which installs are in the list, so the list stays as it is until the end date. A script that brings its own
account can still send to GitHub, npm, Hugging Face or the Gradle plugin portal. A limit on bytes there was built and dropped: any password fits under it, and
a long session could use it up.

### Edit checks and factual reports (on by default, Dec 18 review items 1 and 3)

Not switches: they move checks out of the model into the harness, which is what helped so far.

- Done-gate exemption (#430, `src/mentat/focused.py`): a pytest failure that fails the same way on HEAD, is outside the changed
  files' tests and isn't named in the task is deselected, and the final reply names it. `pass_on_disk` is always recorded too:
  compare it with `pass` to see right fixes that ran out of time.
- **Edit check** (`src/mentat/edittx.py`): each saved edit is compiled (Python, `node --check`, JSON), imported when
  it is a package module, and its nearest test file (`tests/test_<stem>.py`) runs before and after. An edit that
  breaks something that worked is undone and the model gets `REVERTED: ...` with the error. A new failing test in a
  test file is allowed (red step). About 3 s per edit of `agent.py`. A/B: `run.py --edit-check off`.
- **Push to a first edit** (`src/mentat/editpush.py`, Dec 26): after 40,000 characters of thinking without an edit, a worker thinks no
  further and gets only the reading, planning and editing tools, until its first edit, an answer in text or 5 replies. Not over SSH and
  not in plan mode; a message from the person ends it. 16 runs with qwen3.8:27b-q3 on 4060 Ti cards, 30 minutes each, rule written
  first (`bench/ladder/edit-push.py` in commit 597f4108; evals runs 51862937467, 51866331577, 51898183924, 51898212316; $0.89):
  10 were pushed, 9 of them edited within 5 minutes and 2 ended with the right fix; the rule asked for two thirds and for 1. The
  other 8 ran out of time. What that leaves open:
  - It cures the missing first edit; it isn't shown to raise the score. Both right fixes were pr107, one after 1,785 s, and pr107 also
    passed once without a push. The figure to compare with, 14 of 48 edited within 5 minutes, comes from timed-out runs only.
  - Only bug fixes were tested. The ways out for SSH, tasks without an edit and messages from the person came after the test.
  - Harm to a task that passes after long thought wasn't tested: none of the 4 runs of pr201 was pushed (all passed).
  - The tool list changes twice, so the prompt is read again twice; what that costs without a graphics card is unmeasured. A model
    that sends no separate thinking (gemma4:12b) is never pushed.
- **Factual reports** (`src/mentat/facts.py`): the worker report the person reads lists files changed (+/- on
  disk), edits undone, checks and their real results, commits and push state from git, the PR link from `gh`'s
  output. The model's text stands above them, tables and code included. Only a sentence claiming a push, commit,
  PR, merge or passing tests that nothing backs is removed and named. PR text (`prtext.compose`) lists the diff's files with the model's
  bullets as notes under them.

### Fail-fast ladder: how an idea earns "on" (Dec 23)

The person's choice, Dec 23 ([why and the odds](decisions/2026-12-23-fail-fast-testing.md)). A **decision** run (keep or delete) climbs
these steps and stops at the first one that ends it. It is never quoted as a score. This is for new ideas. A bug fix for one
named failure uses the after-score below. Every model run here and in the score uses `--limit 1800`.

**Every test starts from the latest main** (the person, Dec 23). Both arms run on that one commit; older runs are never the baseline.

1. **Rule.** Name at most 8 target tasks that failed in the last score, and an end date. An idea that "helps a bit
   everywhere" isn't benchmarked: this bench can't see it.
2. **Replay** on saved runs, no GPU: does it act where it should and stay quiet in passes? Set the threshold first. A miss deletes it.
3. **Check every box:** `run.py --selftest --only <its tasks>` (no model: can it grade?), then a model run of the easiest task,
   `MENTAT_SEED=42 run.py --only pr204`. If either doesn't pass, replace the box once. A second failure is "broken, no score",
   never failed tasks.
4. **Screen:** the targets once, seed 42. No target passes: delete.
5. **Confirm:** seeds 43 and 44 on each target that passed, and all 3 seeds without the idea. Won = 2 of 3 with it and 0 of 3
   without it. No task won: delete.
6. **Guard:** the solid tasks (Qwen: pr201, pr204, pr206, pr264, pr326, pr261), seed 42. A lost one runs again on 43 and 44. Broken =
   lost all 3, while main without the idea passes at least one. Keep if won minus broken is at least 1, else delete.

- An idea that only saves time or context skips steps 4 and 5. Keep it if step 6's runs show the saving written down first and
  no solid task is broken, else delete.
- **Moment tests** (`bench/selfhost/moment.py`) take the place of steps 3 to 5, never of the guard, for an idea that changes one kind of
  reply: about 20 saved requests from right before that reply, each sent again with and without the idea, 3 seeds. The proof (Dec 28, plan
  and rule in `bench/ladder/moment-proof.py`): a push known to work got 14 hits of 60 against 3, with other seeds 13, on four cards
  at once in 25 minutes for $0.27. Two thirds of its hits came from one of the five tries, so 60 replies aren't 60 separate proofs.
  - The plan writes down first what counts as a hit, which must include being right.
  - Pick from at least 5 tries of at least 3 tasks, at most 4 requests a try. They stand in `bench/moments/`, as plain text; never pick from
    the human-request runs.
  - Passed with 8 more hits of 60 when today's side has at most 6, else 12; and ahead in at least 2 tries; and still 4 ahead with the best
    try left out. A useless idea passes at most 2%, simulated with hits bunched by try. One that adds 20 points passes 40 to 90%,
    less often the more today's side hits; 30 points, 80 to 99%.
  - A pass counts as one task won in step 6. It can't tell whether a task gets solved, so a whole-task run on a few pairs confirms it.
- One plan per idea, at most $2.50. Seeds are set with `MENTAT_SEED`. On a shared PC every run goes through `~/.cache/mentat/gpu-run.sh <name> <cmd>`.
- A new detector that stops runs early needs a replay with no stop in any saved pass. Two have failed that.

**Early readout** (the person, Dec 23: "in general this should be the normal way of logic"). Every model test, comparisons included:
- Before the first run the plan names the decision as a rule on counts, the readout points and the stop rule. Without them it doesn't start.
- Finished runs are graded as they come in, by a script, never only at the end. Readouts come at least after the box check, after
  each step, and each time a third of the planned runs is done.
- Stop a task, a step or the test once its remaining runs can't change the decision, in the best and the worst case for the idea.
  "Looks lost" stops only at a readout, on a number written in the plan before the first run, and decides delete. "Looks won"
  never stops a test.
- A single run stops early only when no result it could still give changes the decision, such as the second arm of a time
  comparison once its total passes the bound. A run that decides solved-or-not goes to its `--limit`: pr257 passed at 18.1 min
  against 5.7. A stopped run is logged "stopped, verdict fixed": never a fail, a time or a hang.
- Run first what can decide soonest. Pair runs by task and seed.
- Report a stopped test as "decided after k of n runs" with the decision. Its pass rate is never quoted as a score.

**Nobody watches a test** (the person, Dec 24). `bench/selfhost/ladder.py PLAN.py --out DIR` picks each run, stops when the rule is
settled and writes `verdict.md`. On a rented box: `vast.py run ... --ladder PLAN.py`. Claude writes the plan and reads the verdict once. A new
idea or an earlier answer is a new plan, not a change to a running one. "No verdict" is a result too: it is never argued into a yes.

**Four lines first** (the person, Dec 28). A plan's docstring has a line each for `Question:`, `Bar:` (pass and fail in numbers), `Baseline:` and
`Code:` (the commit). `ladder.py` and the evals workflow refuse a plan without them. Fable checks them first when it reads the result.
Fable also reviews the plan before the first run, unless the whole test, all its cards together, costs under $1. Under $1 it still does when:
- the result alone decides whether something in the agent core or the prompts stays or goes;
- the scoring or the tasks are new;
- it is the first of a series, or part of a batch over $5;
- a person scores the answers.

If 2 of 10 tests turn out unable to answer their question, Fable reviews every plan again.

**A new model** gets one fixed test, `bench/ladder/model-trial.py`: one line in its list, one run, and a second one only if the verdict says
"Go on". Speed, one known task, six easy tasks, six hard ones, and it stops at the first that fails. No plan of its own per model.

**A score to quote** is a full round, read out along the way like any test:
- It stops early only when it is certainly broken (below), or when the decision it was run for is settled. Then it is not a score.
- All 21 `--prs` tasks on seed 42, quoted alone. Seeds 43 and 44 run only on tasks that passed, to find the solid ones, and never
  count in the pass rate.
- 3 of the 21 runs ending in an error, crash or hang: broken, no score, stop.
- Score again only after a new model, engine or task set, or 3 newly won tasks.
- `--heldout` tasks are not part of this: they are for a milestone claim against Haiku (plans/beat-haiku.md), never for picking ideas.

### After-score for a bug fix (Dec 23, #696)

A fix aimed at one named failure gets a small after-score. Write the rule down before the run. "No task may drop" on
5 runs per task is not a rule: with nothing changed it fails about 7 times in 10, because a task at 5/5 can only stay
or drop (#696: 16/20 against 17/20 meant nothing).

1. **Baseline:** the fix's parent commit (the latest main), same box type, `--limit` and seeds as the fix run. Never an older run on
   another commit. Both arms together cost about $3 for 5 tasks x 5 seeds.
2. **Target:** the named failure appears in 0 of the 5 runs of the task it hit.
3. **Total guard:** the other tasks together may fall by at most 3 of 20. Luck gives a fall of 4 or more about 1
   time in 15.
4. **Mechanism guard:** for each lost run, read its events and check whether the changed code ran before the bug
   appeared. Two such losses delete the fix.
5. **Total falls 4 or more, mechanism clean:** keep the fix and file an issue against the other commits.

Report it as what it is: a fix that stops a false ending is not a score gain unless passes rise.

### Screening, round 1 (Dec 18, rented RTX 4090s, gemma4:12b, mentat b659c1a, review off)

10 tasks: reviewer-family, env-local, checks-bash, always-allow and the 6 PR tasks. P = pass.

| task | base1 | base2 | base3 | READ_LEDGER | TEST_FIRST | STRATEGY_SWAP | INTENT | POSITION_FIX |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| reviewer-family | P | . | P | P | . | P | . | P |
| env-local | P | P | . | . | P | P | P | P |
| checks-bash | P | P | P | P | . | P | P | P |
| always-allow, pr150, pr146, pr143, pr109, pr107 | . | . | . | . | . | . | . | . |
| pr49 | . | (not run) | P | . | . | . | . | . |
| **passed** | **3/10** | 2/9 | 3/10 | 2/10 | 1/10 | 3/10 | 2/10 | 3/10 |
| tool calls (sum) | 822 | 1056 | 791 | 1329 | 1190 | 1700 | 885 | 1117 |

- Noise: the three baselines differ on 3 of the 4 tasks that ever pass, so a one-task difference means nothing.
- No switch reaches net +2. READ_LEDGER and TEST_FIRST look worse (2/10 and 1/10, 45-60% more tool calls);
  STRATEGY_SWAP and POSITION_FIX equal the baseline with more tool calls. None goes on.
- The screen set barely discriminates: 6 tasks never pass in any configuration (feature-sized PR tasks), so
  only 4 tasks can move. A better screen set needs more tasks of the env-local/checks-bash size.
- POKA_YOKE, TRAILS and CHECKLISTS weren't measured: their boxes crashed before setup (a transient empty ssh
  URL in vast.py). Spend for the round: about $5.30 including the failed boxes.

### Screening, round 2 (Dec 18 afternoon, same tasks, commit and settings)

| task | TRAILS | POKA_YOKE | CHECKLISTS |
| --- | --- | --- | --- |
| reviewer-family | P | P | . |
| env-local | P | . | . |
| checks-bash | P | P | P |
| always-allow | . | . | . |
| pr150, pr146 | . | . | (not run) |
| pr143, pr109, pr107, pr49 | . | (not run) | (not run) |
| **passed** | 3/10 | 2/6 | 1/4 |
| tool calls (sum) | 1225 | 793 | 673 |

- TRAILS equals the baseline (3/10) with about 45% more tool calls than base1/base3. Not on.
- POKA_YOKE and CHECKLISTS: both boxes (same host) vanished at 64 min, so they ran 6 and 4 tasks. The missing
  tasks never pass in any configuration, so POKA_YOKE is about baseline; CHECKLISTS missed reviewer-family and
  env-local, which baselines pass 2 of 3 times. Neither reaches net +2. Not on.
- All 8 switches screened: none goes on, and there is nothing to confirm on the 15-task suite. Round 2 spend
  about $1.80.

### Auto-compaction point (Dec 18, rented RTX 5090s, mentat 01b6611, same 10 tasks, review off)

`run.py --compact-at` (MENTAT_COMPACT_AT). 85% is the default.

| task | 60% | 75% | 85% |
| --- | --- | --- | --- |
| reviewer-family | P | P | . |
| env-local | P | . | P |
| checks-bash | P | P | P |
| always-allow, pr150, pr146, pr143, pr109 | . | . | . |
| pr107 | . | (not run) | . |
| pr49 | . | (not run) | P |
| **passed** | 3/10 | 2/8 | 3/10 |
| tool calls (sum) | 727 | 957 | 573 |
| compactions (tasks with one) | 8 | 7 | 2 |

- No difference beyond noise: every setting passes the same 2-3 small tasks, as the baselines do. 85% stays.
- Compacting earlier did happen far more often (8 tasks vs 2) without helping or hurting passes.
- The 75% box was stopped 2 tasks early by a wrong cap reading (Vast's late billing of other boxes; fixed in
  PR 262). Spend about $1.45.


## Hardware tiers and the reviewer (Dec 18, rented, mentat 1c4bfa7, #123)

Same 6 tasks on every box: dots-amber, retry-tooltip, reviewer-star-bullets, env-local, plan-checkbox and
test-env-file. Review is off unless the row says otherwise. Tiers are simulated with `run.py --hardware`, which
sets `MENTAT_HW`, `MENTAT_VRAM_GB` and `MENTAT_NUM_GPU=0` for the CPU tier. Results are in
`~/.cache/mentat-bench/results/<run>-vast-<tier>`.

| run | card | model | passed | median s (passing) | cost |
| --- | --- | --- | --- | --- | --- |
| tier8-a (small, 8 GB) | RTX 3070 | qwen3.5:4b | 3/6 | 46 | $0.05 |
| tier10-a (small, 10 GB) | RTX 3080 | qwen3.5:9b | 5/6 | 50 | $0.05 |
| tier12-a (full) | RTX 3060 12 GB | gemma4:12b | 5/6 | 96 | $0.07 |
| tiercpu-b (cpu) | 3060, `num_gpu 0` | qwen3.5:4b | 0/6 | - (all hang) | $0.11 |
| 3090-12b-a | RTX 3090 | gemma4:12b | 5/6 | 66 | $0.08 |
| 3090-31b-a | RTX 3090 | gemma4:31b | 5/6 | 61 | $0.06 |
| big31-a | RTX 5090 | gemma4:31b | 5/6 | 38 | $0.18 |

- **Pass rate does not move with model size on this set.** gemma4:31b and gemma4:12b both pass 5/6, and
  plan-checkbox fails everywhere (wrong_fix). A bigger card buys speed: the 5090 is about 2.5x and the 3090 about
  1.5x a 3060 12 GB. There is no comparable local (4060 Ti) run of this exact set and harness.
- **Tier cut-offs hold.** 10 GB with qwen3.5:9b matches the full tier at 5/6. 8 GB with qwen3.5:4b drops to 3/6,
  so it stays usable but weak.
- **CPU tier:** every task failed with `error talking to Ollama: timed out` at 180 s. That was the orchestrator's
  first call, still reading the prompt. On the CPU tier, `hardware.apply_env` now sets `MENTAT_SLOW=6`, which
  stretches the Ollama waits: 180 s to 18 min for the orchestrator, and 15 min to 90 min for the worker stream.
  Not re-measured yet.
- **Reviewer:** revab-qwen3b (RTX 4090, gemma4:12b, `--reviewer qwen3:4b`) ran 15 tasks and passed 14. The
  reviewer answered PASS on all 15 in about 0.3 s, including plan-checkbox, which failed. Its review-off pair
  failed setup, so there is no same-box baseline. Offline (a benchmark deleted since, 15 good and 22 bad
  diffs), qwen3:4b caught 10/22 and flagged 1/15 good ones. qwen3.5:4b caught 20/22 but flagged 11/15, which is
  too noisy. **Removed on Dec 24** (the person's choice): in 258 saved runs nemotron-3-nano:4b caught 1 of 37 wrong
  changes, and no run edited anything after its notes. docs/decisions/2026-12-24-no-reviewer.md


## Baseline tier: a normal laptop (8 GB RAM, no GPU) (Dec 18 retries, rented, mentat 6969ea4, #271)

mentat's baseline hardware is a normal laptop with 8 GB RAM and no GPU. Two retries aimed at it, same 6 tasks,
review off. Results are in `~/.cache/mentat-bench/results/<run>-vast-low`.

| run | plan | box | model | passed | what happened | cost |
| --- | --- | --- | --- | --- | --- | --- |
| nano-cpu | 5293a1273c | 3060 box, `num_gpu 0`, Xeon E5-2620 v3 | nemotron-3-nano:4b | 0/6 | all hang: no output for 300 s, 0 tool calls | $0.09 |
| nano-8gb | 5293a1273c | 3060, 8 GB VRAM tier (GPU on) | nemotron-3-nano:4b | 0/6 | all no_change in 11-49 s | $0.06 |
| cpuq-a | 9a0d805fb4 | 3060 box | qwen3.5:4b | not run | aborted at install, 12 min with 0 GB of the model | $0.04 |

- **No CPU result yet.** The bench ends a task after 300 silent seconds (`run.py --hang`, default 300). That cut
  every CPU task during the first call, before `MENTAT_SLOW=6` (18 min orchestrator wait) could matter. The CPU
  fix is still not measured. A re-run needs `--hang 1800`.
- **Speed on a laptop:** a 6-core 2014 Xeon could not answer the first prompt in 5 minutes. A normal laptop's CPU
  is in the same range, so expect 5+ minutes per model call at today's prompt size. That is too slow for the
  agent loop until the prompt shrinks.
- **nemotron-3-nano:4b edits nothing** even with a GPU. In reviewer-star-bullets its final answer was a raw
  `<tool_call><function=search>` block that mentat did not run, so its tool-call format is not parsed.
- **RAM was not measured.** The rented boxes are GPU hosts with far more than 8 GB of RAM, and the bench records
  no peak RAM. Ollama reported nemotron-3-nano:4b at 3.2 GB loaded with a 32k context. That plausibly fits in
  8 GB beside VS Code, but it is not proven. RAM sampling is in draft PR 317.
- Spent $0.19 on the three boxes. Next run (needs approval): plan a39b703bd5, CPU tier with `--hang 1800`, one box
  each for nemotron-3-nano:4b and qwen3.5:4b, ~$0.22 likely, $1.50 ceiling.

The same tasks run through OpenCode, Dec 2026: [studies/opencode-comparison](studies/opencode-comparison/README.md).

## The two scores (Jan 1 2027)

One number says how good mentat is at code, one how good it is at data analysis. They decide when the README's "It isn't very good yet" changes, and they replaced the goal
of beating Haiku (the maintainer, Jan 1 2027; rules by Fable).

| | Code | Data |
|---|---|---|
| Made of | 30 small merged pull requests of mentat, 30 minutes each, mentat alone | 20 questions about data files in the chat, 20 JMP scripts converted and run, half of them on a SQL Server |
| Graded by | the pull request's own tests, which mentat never sees, and the tests of the modules it is about | answers worked out by SciPy and statsmodels, to 4 significant digits. In 5 questions nothing is wrong, and naming a cause is a miss |
| README changes at | 24 of 30, twice in a row | 36 of 40, twice in a row |
| Run it | `bench/ladder/score-code.py`, five cards | `bench/ladder/score-data.py`, one card, and `bench/script_jobs.py SEED --server localhost,14333`, free, wherever Docker runs |

- **Twice a month** on the latest release, around the 1st and the 15th, started by hand, seed 42, then 43 and so on. Never to try out an idea: for that there are the 21 `dev-pr`
  tasks (`run.py --prs`) and data seeds below 42.
- **Sealed:** only the count is told. The results of each task are stored encrypted, and nobody opens them. Once somebody did, the code tasks are used up and a new 30 is picked.
  They are replaced every two months anyway. Data files are made from the run's seed, so each run has new ones.
- **How the 30 were picked** (`bench/selfhost/sealed.py`): merged since Dec 24 2026, one or two Python files of `src/`, at most 40 added lines there, one to three tests that fail before and
  pass after it, three times in a row, where bubblewrap can't start, as on a rented card. Then by the hash of the number, never by choice. 37 of 734 fit, 3 of them fell out (two need
  bubblewrap, one is a single number that the request has to name), and the first 30 are the set. Six with many rules were each solved once by Sonnet from the request (for pr1018 it had seen the code of
  pr1047, which holds a part of it). At first 80 lines were allowed: that let in security work with dozens of hidden cases.
- **Ends:** by Jan 15 2027 the same release measured twice differs by no more than 3 (code) and 2 (data), and a mentat known to be worse scores clearly lower. A score that
  fails this is dropped. The scripts need no model, so for data this tests the chat half. On Mar 1 2027 a score that no change has moved by more than that is run only for a new model.
- **First runs** (Jan 1 2027, mentat 0.2.1512, about $5 with the practice runs): no score yet.
  - Code, seed 42: 6 of the 18 tasks counted, so 24 was out of reach. Two cards went offline without telling their count, so it is no score.
  - Data: the chat half got 18 of 20 on seed 42 and 15 on 43, the scripts 15 on both, 17 with the checker repaired (#1791). The seeds differ by 3 and the rule allows 2, so this version
    ends. By chance alone two such runs differ by 3 or more in 26 to 32% of pairs. The maintainer picked a version 2 with 30 questions on 5 data sets each, mark 90 of 100.
  - Practice: 12 of the 21 `dev-pr` tasks (14 on Dec 25). 8 of the 9 misses ran out of time.
- **A lost card** costs no round (since Jan 2 2027). Another card takes over by itself, at most twice. If that fails too, the run's log ends with the count of the finished tasks and
  the run name for the missing ones, such as `code-t19-t24-t29-42`. Slots of several cards may share one run, two to six together, because the count of a single task would be its
  result. For the same reason a card that misses only one holds back its last finished task, which then runs again. A slot that a count already holds is never named again. Is one left
  in the whole round because its card couldn't grade it, that card runs once more and the new count replaces the old one.
- **Working out which pull request a slot (t01 to t30) is** counts as opening a result: the public log's times show which slots ran out of time.
- **What they don't say:** the code score is about mentat's own Python only. The data score is checked against SciPy, not JMP.

## Held-out tasks (Dec 19 to 31 2026)

The 15 repo tasks are at ceiling: Sonnet and Haiku both pass 15/15 (#366). `pr_tasks.json` entries with `"heldout": true`
are harder tasks from real merged PRs (Dec 18-19 bugs mentat hit on itself): several files, hidden fail-to-pass tests, and a
prompt written from the problem, naming only the interface the tests call and the exact strings they assert.
`run.py --heldout` ran just those. The last 30 of them were taken out on Jan 1 2027, never run: features of Dec 17 to 19 over 3 to 12 files, many graded by screens of the VS Code
extension, which is gone. Now `"heldout": true` marks the sealed tasks above.

Rules: never tune a prompt, rule or switch against these tasks (screen on the 15 repo tasks, confirm here). A prompt may be
fixed only when a Claude run shows the spec was missing something the tests need, and the fix goes in the same PR as a note.
Proof: `run.py --selftest --only <ids>` (fails on base, passes on the PR's merge commit). The full-suite regression check also
runs; `tests/test_hang_regressions.py::test_silent_command_times_out_and_kills_children` fails in some sandboxes (cloud
containers), not because of a task.

Dec 19: the repo task `plan-checkbox` now says `_split` also gets a list and bare `[ ] step` items count (#269); its hidden
test always checked that, so every model failed it. Scores on that task before this change are not comparable.

## Offline localisation bench (Dec 21, #622)

`bench/selfhost/loc_eval.py` costs $0 and needs no model. It checks out each PR task's base commit and runs the harness's
pre-Turn-1 localisers on the bench prompt. Then it scores the files they list against the task's `scope`: recall, hit@1,
full recall and precision, split dev vs heldout. The default set (21 reviewed tasks) takes about 17 s; `--all` (51) about
36 s. Screen localise and prompt ideas here before renting a GPU. Held-out tasks print aggregate scores only.

Dec 21 on main 9fca99a (`--all`): RepoMap (deleted Dec 23) recall 90% on heldout but 49% on the 36 dev tasks. On the M1 heldout runs the
agent touched every scope file in nearly all failing runs, so heldout misses are wrong logic and timeouts, not file finding.
