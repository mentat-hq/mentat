# Data analysis and charts (Erg, `mentat chart`)

Plan, order and rules: https://claude.ai/artifact/7w7u8bAepNAC2qdi1zbkQ3. All work stands on the branch `claude/project-thread-9bo7vl`,
tests green. Paused on Dec 26 2026, since the move to the web app goes first.

**Merged:** DuckDB (1337, 1345), statistics (1347), what a column holds (1351), what counts as one point (1354), tall tables (1362).
1364 (reading files) merges by itself. Nothing calls these yet.

**On the branch, reviewed by Fable:** `mentat chart FILE '{...}'` with its charts and page, which step, tool or number is behind it
("why"), and that as a tool Qwen can call (`CHART_TOOL`, off, ends 2027-01-09).
- Search, made-up files (before the clean-up of its sentences): 36 of 1,000 innocent files blamed, 92 of 100 causes found, 0 wrong.
- Search, real sensor data (364ac4ae): 193 of 196 planted causes found, 0 wrong, under 5% of clean files blamed. All four checks pass.
  Bosch stands exactly at its bar (2 of 10 moved copies), so the search stays as it is.
- "It falls over time, on all tools" (`slide.py`): 33 of 1,000 false, 97 of 100 found. Fable's one review is applied, no second look yet.
  Weak where the measurement wanders as well: 44 of 100.

**Next, once there is room again:**
1. Pull requests one after the other, each cut from merged main with `git checkout claude/project-thread-9bo7vl -- FILES`, at most 400 lines:
   spec.py with the tests of data and columns that are left; chart.py in parts with test_erg_tall.py; layout, search, slide, why and benches;
   picture and page; the tool last (agent core).
2. Qwen's first test, `bench/ladder/data-why.py`, through evals.yml (what=decision-test, tier 4060ti, cap 1, code = the branch). Two tries on
   Dec 26 rented nothing: a short commit id, then the day's $10 was used up. Fable reads every reply against the rule in the file.
3. Dashboard screens in ui/src, for the web page only, once its picture check exists.

**Open in the search:** inf or NaN in a number column of a Parquet file gives a clear find that isn't one (p = 0.011). Tools used in strict turn are never found.
"Bad since a date" and drift: `/mnt/project-files/factory-scripts/fable-ideas-dec26.md`. Fourier transforms are out.
