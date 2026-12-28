# A compiler in .mentat/checks helps Qwen with PLC code, so it gets a page and no code

Date: 2026-12-28

**Decision:** [A page](../checks.md) explains `.mentat/checks`, with RuSTy as the example. mentat itself doesn't change, and the test is deleted.

**Why:** Eight PLC blocks of our own in Structured Text, each with a hidden test that runs the compiled block. qwen3.8:27b-q3, one rented 16 GB
card, 10 minutes a run, seeds 42 and 43, rule written first: 4 more right with the check than without.

| block | alone | with the compiler as a check |
| --- | --- | --- |
| debounce | 1 of 2 | 1 of 2 |
| tank | 1 of 2 | 1 of 1 |
| pulses | 0 of 2 | 1 of 1 |
| analog | 1 of 2 | 2 of 2 |
| average | 0 of 2 | 2 of 2 |
| conveyor | 0 of 2 | 1 of 2 |
| pid | 2 of 2 | 1 of 1 |
| recipe | 1 of 2 | 1 of 1 |
| all | 6 of 16 | 10 of 12, then the rule was met |

**How much of that is the compiler:** less than the table looks like. In 8 of the 12 runs with the check, the first try compiled and the check had
nothing to say, so those are luck of the draw. In the other 4 it sent errors back once. All 4 compiled afterwards and 3 were right. One of those 3
also looked up RuSTy's library on the web, against the message. Without it the rule would be one short, with four runs not done.

Over both rounds 18 of 42 first tries didn't compile. 9 of them went on with a compiler's errors, and 7 of those ended up right. That
would be about 5 more of 16, an estimate and not a measured score.

**The first round had no answer:** the message named RuSTy, and in 12 of the 16 runs that should have had no compiler, Qwen fetched or found one,
or read the hidden test. `plc --check` also missed half of the errors. The second round's message said not to get one, and compiled with `plc -c`.

**What it doesn't show:** Large PLC projects, makers' own dialects, or other languages. Each block was one short file.

**Links:** [round 1](https://github.com/mentat-hq/mentat/actions/runs/52228920988) ($0.24),
[round 2](https://github.com/mentat-hq/mentat/actions/runs/52256621499) ($0.19). The plan is `bench/ladder/plc-check.py` in commit 759a601f, with
the blocks in `bench/plc/`.
