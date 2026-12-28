# Testing fails fast: screen an idea once, then delete or confirm

Date: 2026-12-23

**Decision:** An idea is screened once on at most 8 named tasks that fail today. No pass deletes it. Passes are confirmed on two more
seeds, then the solid tasks are guarded. A quoted score is separate: one full round. Every test has early readouts and stops once the
rest can't change the decision. A stopped test is never quoted as a score.

**Why:** The person asked for all testing to be designed around failing fast, and chose one screen over three. Paired runs of 124 a side
(248 runs) showed one difference beyond likely luck, the short tool list with 12 passes fewer (corrected Dec 27:
[case study](../studies/one-16gb-card/README.md)), and on past runs a task that failed its first seed almost never passed later.

**Odds** (simulated by Fable and recomputed, from a guessed 3% lucky pass and 85-90% on solid tasks):

| The idea | Kept | Average runs |
| --- | --- | --- |
| does nothing | 1-2% (about 9% if lucky passes are 8%) | 9 |
| fixes one task, 80% of the time | 71-77% | 16 |
| fixes two tasks, 80% of the time | 92-94% | 18 |

**Price accepted:** about 1 in 4 real one-task fixes is dropped by bad luck. Three screens would drop about 1 in 10, at 24 runs per dead idea.

**Links:** docs/self-hosting-benchmark.md, docs/testing.md. Replaces the paired-run steps of 2026-12-20-switches-default-off.md
