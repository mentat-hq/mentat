# Data analysis and charts (Erg, `mentat chart`)

Plan, order and rules: https://claude.ai/artifact/7w7u8bAepNAC2qdi1zbkQ3. Branch `claude/project-thread-3zjebl`, no pull request yet:
they are opened one commit at a time when the coordinator calls.

**On the branch, each reviewed by Fable, whole test suite green:** DuckDB (two commits), columns and time zones, the Parquet copy,
the chart description, statistics, `mentat chart FILE '{...}'`.

**Built, not committed, waits for a Fable review** (its limit resets Dec 30, 03:00 UTC): `layout.py` (which date belongs to which
step, what one unit is) and `search.py` (which step, tool or number is behind it), with tests and `bench/erg/search_check.py`.
Patch: `/mnt/project-files/factory-scripts/erg-build/waiting-for-review/`. Two commits: layout, then search with its bench.
Code alone: 50 of 1,000 empty files blamed a step (bar 70), 96 of 100 planted causes found (bar 85).

**Open in the search:**
- Tools used in strict turn (1, 2, 3, 1, 2, 3) are never found, 0 of 10: a shifted calendar looks the same. With slips or a varying
  start it is 10 of 10.
- 5,000 units by 1,000 steps was never timed.
- "Bad since a date": Fable's test found 89% of late faults where the whole period finds 41% (2,000 lots, 30 steps, 1.5 sigma).
  Sums over the last 5, 10, 20 and 40% beside `sums`, own cut-off, then one change point for the date. About 130 lines.
  At 300 lots, or for spells of 5 to 10% of the time, nothing reached 80%.
- Fourier transforms are out (the person, Dec 26). Simulations: `/mnt/project-files/factory-scripts/simulations/`.

**Next:** review, then the chart kind "why" with its sentences (5c), number lines pass unchanged through `facts.py` (5d), drift (5e),
the first Qwen run on the branch. Then the second mockup: a vague question, tablets, red and asterisk with the reason on hover.
