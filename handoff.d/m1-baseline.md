# M1 baseline (m1d-r2, gemma4:12b, 5 seeds s42-s46, vast 5090)

M1 gate failed: 22/73 = 30.1% pass, 0 overflows. Plan 09e8512d26 cost $7.61 of $8.00. s44 ran 13 tasks (pr201, pr204 missing), so 73 runs not 75.

Per task across seeds (from `m1d-r2-s4*/s*/summary.json`):

| task | runs | pass | regression | stall | steer_ends_run | timeout | wrong_fix |
| --- | --- | --- | --- | --- | --- | --- | --- |
| pr201 | 4 | 0 | 0 | 0 | 0 | 2 | 2 |
| pr210 | 5 | 0 | 0 | 0 | 0 | 5 | 0 |
| pr230 | 5 | 0 | 1 | 0 | 0 | 0 | 4 |
| pr248 | 5 | 0 | 0 | 0 | 1 | 4 | 0 |
| pr250 | 5 | 0 | 0 | 0 | 0 | 2 | 3 |
| pr255 | 5 | 0 | 0 | 0 | 0 | 1 | 4 |
| pr257 | 5 | 0 | 0 | 0 | 0 | 4 | 1 |
| pr332 | 5 | 0 | 0 | 0 | 0 | 1 | 4 |
| pr410 | 5 | 0 | 0 | 0 | 0 | 4 | 1 |
| pr261 | 5 | 2 | 0 | 1 | 0 | 1 | 1 |
| pr264 | 5 | 3 | 0 | 0 | 0 | 2 | 0 |
| pr204 | 4 | 4 | 0 | 0 | 0 | 0 | 0 |
| pr206 | 5 | 4 | 0 | 0 | 0 | 0 | 1 |
| pr326 | 5 | 4 | 0 | 0 | 0 | 1 | 0 |
| pr342 | 5 | 5 | 0 | 0 | 0 | 0 | 0 |

Localisation is mostly not the problem. `loc_eval.py --replay` shows that in 58 of 73 runs the agent edited every target file. The exceptions are pr248 (0 of 5 runs located, all timeout or steer) and pr326 (partial edits but still 4/5 pass).
- Always-timeout: pr210 (5/5), pr248, pr257, pr410 (4/5 each). Look at loops and budget, not search.
- Mostly wrong_fix: pr230, pr255, pr332 (4/5 each). Right files, wrong edit.
- Turn-1 localiser (offline, 21 reviewed tasks): repomap recall 92.9%, MRR 0.89. locate recall 62.7%, MRR 0.74.

Reproduce: `python3 bench/selfhost/loc_eval.py --replay ~/.cache/mentat-bench/results/m1d-r2-s4*/s*/summary.json`.

Scoring note (#648): M1's 30.1% used the old REGRESSION rule, which ran the reference PR's full test files, including tests for parts the prompt never asked for (pr230 s44 failed only that way). REGRESSION now runs on the agent's own tree. Rescore before comparing new runs with M1.
