# The two scores: first runs (Jan 1 2027, Claude)

What they are, and their rules: docs/self-hosting-benchmark.md, "The two scores".

**State:** built and proven for free, nothing run on a rented card yet. Scripts on seeds 1 and 7: 17 of 20. Missed: two that join tables, one with `Date Increment`. They stay as they are.
pr1478's selftest in a cloud container needs a `bwrap` that only does `exit 1`, first in PATH.

**Runs, on the commit of the first release that holds these files** (evals.yml with `what=decision-test tier=4060ti cap=1`, no `pr`: those share $20 a day):
1. Free: `script_jobs.py` on seeds 42 and 43, SQL Server in Docker as in `.github/workflows/sqlserver.yml`.
2. Do the plans work on a card: `plan=bench/ladder/score-data.py run=data-7`, then `plan=bench/ladder/score-code.py run=code-a-42`.
3. `data-42`, `data-43`, `code-b-42` to `code-e-42`, `code-a-43` to `code-e-43`.
4. Known to be worse, on a branch: gemma4:12b as `MODEL` in both plans, and for data a mentat without its chart tool.

About $6 in all (a guess), in two plans of $5 or less. Tell the spend afterwards.

**Then:** add up the cards (over 3 void runs, or a task that wasn't run, is no score), one line per score in `bench/milestones.jsonl`, both halves for data. Nobody opens the results of seeds 42 and up.
By Jan 15 2027: the same release twice within 3 (code) and 2 (data), the worse mentat lower by 4 and 3, or the score is dropped.
The README's line changes at 24 of 30 and 36 of 40, twice in a row. The maintainer sees its text first (`needs-review`).
