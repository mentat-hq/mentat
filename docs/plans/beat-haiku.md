# Plan: beat Haiku

**Next issue:** none yet. It waits for the Dec 22 eval results. First candidates: lessons 1 and 2 below.

**Goal (the person, Dec 22):** pass at least 13 of the 15 PR tasks where Haiku passed 12. Moved here from #432 and #496.

## Where mentat is
- M1, Dec 21: 22 of 73 runs passed (30.1%) on the 15 PR tasks (`handoff.d/m1-baseline.md`). The scoring changed after
  that (#648), so rescore before comparing.
- The older 15 repo tasks can't tell the models apart: Sonnet and Haiku both pass 15 of 15.

## Stages
0. Reliable on the 15 repo tasks: a mean of 14 of 15 over 3 seeds, no hangs, median time within 3x of Haiku.
1. A harder held-out set with Claude baselines, where Sonnet passes about 70-85% and Haiku clearly less.
2. mentat's 3-seed mean at or above Haiku's on that set.
3. Half of the gap from Haiku to Sonnet closed.

## Measuring
- Report the pass rate as a percent of Sonnet's on the same tasks, with the seed range.
- Also report median seconds per passed task, hangs and timeouts, and real issues fixed unattended (k of n).
- One idea: the fail-fast ladder in [self-hosting-benchmark.md](../self-hosting-benchmark.md), not whole-set pass rates.

## Stop rules
- Two weeks with no idea kept by the ladder: stop harness work on that stage.
- If the failures are mostly wrong fixes, not hangs or tooling, the model is the limit: wait for a better local model.
- Revert any change without a measured gain.
- Not in scope: a tiny conductor or helper, more in-loop nudges, a bigger role for the reviewer.

## Ranked harness changes (Fable, Dec 19, from #366)
1. Abort a silent model call and retry once (#429, closed).
2. Finish when focused tests pass (#430, closed; deleted Dec 23, see ../switch-graveyard.md).
3. Find the code before the first turn (#431, closed; its follow-up `REPOMAP` was deleted Dec 23, see ../switch-graveyard.md).
4. Recover from a failed edit in code: return the closest text, map unknown tool names to real ones.
5. Check the diff for changes outside the request.
6. Keep the regression test the model writes.

## Lessons from the installer work (from #496)
Each ships behind a switch that is off, with a before and after score.

1. **Check that the fix ran.** The done check confirms the edited code is what ran, by file hash or version. When the
   same fix fails twice, ask "is the edited code even running?" before a third try.
2. **Never wait on a hidden prompt.** Run commands with stdin closed. Spot `[sudo] password for`, `[Y/n]` and
   `Password:` in live output and show the permission card the SSH module already has. Show the time a command has run.
3. **Judge the real outcome, not the exit code.** A 401 means the site was reachable. Edits keep a file's line endings.
   A failure tells the model the real reason in one line.
4. **Missing means unknown, not zero.** CI covers setups with no GPU, and Windows.
5. **Ask once, then act.** One line per action, keep backups, and never let an optional step block the main task.
