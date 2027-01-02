# The two scores: after the first runs (Jan 2 2027, Claude)

What they are, their rules and the first runs: docs/self-hosting-benchmark.md, "The two scores". Neither has a valid score, so `bench/milestones.jsonl` has no line.

**Data, version 2** (the maintainer's pick, Jan 1): plan in the project folder, plan/two-scores/data-v2.md. Seeds 42 and 43 are used up. Steady by Jan 15 2027 or dropped.

**Code:** seed 42 is used. The next full round waits for the first fixes and its own yes. By Jan 15 2027: the same release twice within 3, gemma4:12b lower by 4, or the score is dropped.

**Fixes for code, by Fable from the open practice tasks** (each in its own pull request, with its deciding test in plan/two-scores/code-review.md):
1. Dropped Jan 2: no engine setting keeps the prompt cache when old output is masked (docs/switch-graveyard.md).
2. Don't throw away an edit that the big-file gate refuses (`agent.py`).
3. Built Jan 2: parallel tests go by the limit of the container (`system.cpus`). Too many at once made 6 tests fail on time limits (two runs of two); no gain in speed.
4. Dropped Jan 2, not built: a worker met such a test in 2 of 21 practice runs, the bar was 5 (docs/switch-graveyard.md).

**Before the next round:** a card that is lost tells its count from the synced `rows.jsonl` (`bench/remote/public_result.py`), and only missing tasks go to a new card, two or more together.

**Traps:** start rounds on a commit with #1791 and #1793 in it, or slow cards call pr1687 ungradable. `script_jobs.py` needs `--with python-tds`.
pr1478's selftest in a cloud container needs a `bwrap` that only does `exit 1`, first in PATH.
