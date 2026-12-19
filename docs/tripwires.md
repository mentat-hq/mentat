# Reviewer tripwires (#296)

The small reviewer model (nemotron-3-nano:4b) answers fixed yes/no questions about a run; code acts on the
answers. gemma still writes all the code. Switch: `MENTAT_TRIPWIRES=1` (off by default, `run.py --switch
TRIPWIRES` on the bench). Code: `src/mentat/tripwires.py`. Test plan: the "Test plan (reviewed with Fable)"
comment on issue 296.

## How a check works

1. **Code builds a fact packet** from the run (`tripwires.facts`): tool calls so far, saved and failed edits,
   calls since the last saved edit, reads vs searches, repeated calls in the window, the most re-read file, the
   last test and its result, the files the request names, and the last 15 calls as one line each. A few hundred
   tokens. The same function builds packets live and from logs, so offline scores match live behaviour.
2. **Code decides what it can.** If an edit was saved in the window, or fewer than 15 calls passed since the last
   one, the model is not asked at all.
3. **One batched call** asks the remaining questions, packet first (so Ollama's prefix cache hits), numbered,
   answered as JSON `{"1": "yes", ...}`. Same `num_ctx` and keep-alive as the diff reviewer, so the small model
   stays loaded beside gemma and costs no swap.
4. **Code acts.** A model "yes" counts only with code's own evidence (2+ repeated calls in the window, or 30+
   calls with no saved edit). A trip sends gemma a one-line note; a second trip stops the run and asks the person.
   A saved edit resets the count. An unclear answer, a timeout or an error is never a trip (fail open). The
   watchdog keeps its own step log, so compaction can't hide the calls. It stays quiet in plan mode and when a
   loop or search guard already spoke that step. The model never keeps state and never edits.
5. **Shadow mode** (`MENTAT_TRIPWIRES=shadow`): every check is asked and logged, nothing is acted on. Use it to
   collect live trips for hand labels before any stop is turned on.

Every watchdog check is recorded in the run's timeline (`tool: "tripwire"`, status `skipped` / `asked` /
`tripped`, the answers), so trips in real runs can be hand-labelled later.

## Checks

| check | when | who decides | status |
| --- | --- | --- | --- |
| loop watchdog | every 15 tool calls | code skips when an edit was saved; model Q1 "repeating itself?" trips; Q2 "could it edit now?" and Q3 "off-topic?" pick the note | built, behind the switch |
| named file untouched | when done | code | live behind the switch (one note) |
| assertions removed / test without assert / test deleted | when done | code | live behind the switch (one note) |
| debug print left / scratch file | when done | code | live behind the switch (one note) |
| test went red then green | when done | code | logged only (`red_green` in the timeline) |
| plan check, test check, done check, claim check, PR-text check, steer routing | later | model, one batch | not built |

Watchdog note on a first trip: "make the edit now" when the model says the worker could already edit, else "reply
with a 3-line plan (file, change, check), then do step 1", plus the named files when it is off-topic.

## Done-time diff check (code only)

When the worker says it is done and its checks pass, `tripwires.at_done` runs the code-only diff checks
(`diff_flags`) on what **this task** changed (the undo list from the task's checkpoint, no length cut). No model is
asked. Only three flags send a note: **debug-left** (names the file and line), **assert-weakened**, and
**scratch-file** (only files this run created and the request doesn't name). The worker gets one note per task
saying what was found and what to do, or "if it is on purpose, keep it and say why in one line"; the trace counts
`tripwire_diff`, and the next "done" goes through. named-file-untouched, test-deleted and test-without-assert are
logged only: on merged PRs named-file-untouched made 5 of the 6 false flags (and reads "do not touch X" as "change
X"), and the test flags fire on a renamed test. The first-edit scope note (`churn.ScopeGuard`) already covers a
wrong file.

Timeline: `check: "diff"` with `passed` / `tripped` and all flags, then `after` (the flags at the next done, to
count fixed vs ignored), `worker_red_green` (did one of the worker's own test commands fail then pass; the
harness's checks aren't in it), and `error` (the check fails open). Shadow mode logs and never sends. In
step-by-step plans it runs after the last step only. It runs before the reviewer model. Edge it can't see: files
made by `run_command` (`mkdir tmp/`) aren't in the undo list.

## Dataset (`bench/selfhost/tripwire_data.py`)

Stays on the machine (`~/.cache/mentat-bench/tripwires/`): run logs can hold tool output.

- `watch` windows: every 15 calls of real runs (self-fix and session logs; bench runs, i.e. anything under
  `mentat-bench/results` or beside a `summary.json`, kept out unless `--include-bench`). Events logs don't carry
  the request: it comes from a brief file beside the log, else the issue the path names (`gh`, cached). Weak labels from what the run did next: **circling** = no saved edit in the window, the next
  15 calls or the rest of the run; **progressing** = an edit in the window or within 15 calls (reading before the
  first edit is normal: these are the hard goods); **unsure** = an edit came late. Hand labels (`"hand"`) win and
  survive rebuilds.
- `diffs`: merged PRs (good; hard goods tagged: test edits, logging, big), closed self-fix PRs (broken), and code
  mutations of good diffs: wrong file, half the change dropped, debug print left, assertions removed. The 36 bench
  PR tasks and the 15 selfhost tasks are kept out. About 60% broken.
- Split by issue, about 40% of rows held out: each new issue goes (in hash order) to whichever side is short;
  `split.json` freezes it, so adding rows never moves an issue across. (A plain hash split put 84% of the watch
  windows on one side: a single self-fix issue can hold 60 windows.)

## Scoring (`bench/selfhost/tripwire_score.py`)

Catch rate and false-flag rate with 95% Wilson intervals, per failure class, parse failures, flip rate over
`--repeat`, answer time p50/p95. Arms: code-only, then each model (`--model`, repeatable), `--single` (Q1 alone vs
the batch), `--shuffle` (question order). Diffs: code-only, the existing diff review per model (gemma4:12b
self-review is the no-swap baseline), and code + review. `--final` scores the held-out side once and records it
in `heldout-scored.json`; a second time needs `--force`, which is recorded too.

Model arms run on a rented box (project rule: odin's GPU is for self-fix work). Ship rule: a check goes on by
default only if its false flags stay low on held-out (false trips cost a gemma retry), then the A/B in the test
plan (off vs on vs off-vs-off noise arm, 15 tasks x 3) shows net >= +2 with no stable task regressing.

## First code-only numbers

Watchdog, odin logs (Dec 19, bench runs kept out): 38 runs, 240 windows, 23 issues. Dev 151 (30 circling, 65
progressing, 56 unsure; code would ask the model on 106), held-out 89 (7 circling, 60 progressing). The code-only
baseline caught 10/30 circling windows and falsely flagged 5/65 (8%; group bootstrap 0-13%). Only 7 held-out
circling rows: that interval will be wide until more runs (or hand labels) come in. 28 session windows still have
no request text.

Diffs (dev side, 265 diffs from PRs 1-375):

| check | broken caught | good flagged |
| --- | --- | --- |
| all code checks | 92/159 (58%) | 6/106 (6%) |
| assertions removed / test without assert | 28/29 assert-weakened | 0 |
| debug print left | 51/59 debug-left | 1 |
| named file untouched | 7/7 wrong-file | 5 |
| half the change dropped | 6/63 | - |

Read the catches with care: the mutations and the code checks were written together, so most catches are by
construction. The honest numbers are the false flags on real merged PRs (6/106, group-bootstrap 2-11%) and real
failures, of which there is only 1 so far (closed self-fix PRs): failed self-fix diffs in odin's logs and
hand-labelled trips are the next rows to add. "Half dropped" is what code can't see: that is the first question for
the model's diff batch. The debug rule was narrowed on the dev side (scripts, bench, tests and the CLI print on
purpose); the held-out side is unscored.

Known gaps (Fable review, Dec 19): offline packets have no PLAN line; edits made through `run_command` (sed, git
apply) don't count as edits; the diff-review arm sends no touched-function `code`; live harm per run ("a good run
stopped") is not scored yet, only per window.
