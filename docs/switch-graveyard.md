# Switch graveyard

Harness switches that didn't earn their place and were deleted. Read this before building a similar idea. The code is in git at
the commit named. How a switch earns its place: self-hosting-benchmark.md, "Fail-fast ladder".

| switch | what it did | result | model | last in |
| --- | --- | --- | --- | --- |
| `READ_LEDGER` | a re-read of an unchanged file got a pointer and a summary | 2 of 10, baseline 3 of 10, about 60% more tool calls (Dec 18) | gemma4:12b | b3bd14d |
| `STRATEGY_SWAP` | a stuck worker got one concrete different approach | 3 of 10, same as baseline, about twice the tool calls (Dec 18) | gemma4:12b | b3bd14d |
| `POSITION_FIX` | a two-line "where you are" note every 8 steps | 3 of 10, same as baseline, more tool calls (Dec 18) | gemma4:12b | b3bd14d |
| `CHECKLISTS` | a short checklist before the first edit and before done | 1 of 4 before its box was lost; missed two tasks the baseline passes 2 of 3 times (Dec 18) | gemma4:12b | b3bd14d |
| `AUTO_NOTES` | code-written facts put back after a compaction | never tested alone; part of the all-switches run that passed 6 of 74 against 11 of 67 (Dec 20) | gemma4:12b | b3bd14d |
| `TEST_FIRST` | asked for a check that fails now, run again at done | refusing form: 1 of 10, baseline 3 of 10 (Dec 18). Light form: 71 of 124 with it, 75 without (Dec 22); a check was set in few runs | gemma4:12b | b3bd14d |
| `APPROACH` | the worker stated its approach before the first shell action | 72 of 124 with it, 74 without; it rarely fired (Dec 22) | gemma4:12b | b3bd14d |
| `POKA_YOKE` | refused an edit that breaks syntax; suggested the closest real path | 74 of 124 with it, 72 without (Dec 22). The edit check (`edittx.py`) already undoes broken .py, .js and .json edits; a broken .yml edit is saved with a warning | gemma4:12b | b3bd14d |
| `INTENT` | worker briefs stated goal, done-when and limits | 2 of 10, baseline 3 of 10 (Dec 18). 76 of 124 with it, 70 without (Dec 22); a gap this big is luck 23% of the time. A last test (96 runs, about $5) had only a 45% chance of proving a real effect that size, so it wasn't run | gemma4:12b | b3bd14d |
| `TRIMMED_REREAD` | a read of lines trim() had removed, file unchanged, got a saved note first (shadow only) | in 57 of 64 looping timeouts it tripped, but it covered only 0.37 of their late repeated reads; the test needed 0.5 (Dec 23, 143 saved runs) | gemma4:12b | b13c77c |
| `TRAILS` | notes from earlier attempts at the same task (failed searches, edits, checks) went to the next worker | 3 of 10, same as baseline, about 45% more tool calls (Dec 18). One seed; whether a note was ever shown was not recorded | gemma4:12b | 7ea8ecd |
| `NEW_TEST` | at done, new public code with no test got one note asking for a test | tripped in 6 of 75 runs and none of them passed; 21 other runs added a public name with no test, and mostly stopped before the done gate (Dec 22, #697). Whether the note ever led to a test was not saved. It never had a paired run of its own; the similar `TEST_FIRST` scored below the baseline | gemma4:12b | 7ea8ecd |
| `REPOMAP` | a BM25 and import-graph ranking added likely files to the first message | offline it listed 93% of the right files on 21 tasks against 63% without, but 49% on the 36 dev tasks. In 58 of 73 recorded runs the agent already edited them all. The one live run, one seed and with a nemotron helper on too, passed 4 of 10 against 5 (Dec 21); it was never run alone. The case for it: docs/plans/repomap-agentless.md at that commit | gemma4:12b | 7ea8ecd |
| `EMPTY_DONE` | a reply that claimed a change when nothing had changed was asked once to make it (shadow only) | tripped once in 1,396 recorded agent runs (nearly all bench), in a run that had changed two files and passed; the test needed 5 trips, 4 of 5 right (Dec 23) | gemma4:12b, qwen3.8:27b-q3 | 7ea8ecd |
| `FOCUSED_DONE` | ran the changed files' tests after an edit and said "finish now" when they passed | on saved runs it would have fired in 2 of the 5 that timed out with a right fix, and in 2 of 8 with a wrong one; the test needed at least 3 and none (Dec 23). The done-gate's exemption for tests that failed before the task stays | qwen3.8:27b-q3 | 83c2909 |

One seed on ten tasks (Dec 18) can't separate small effects from luck. These were deleted because nothing showed they help, not
because they were proven harmful.
