# Data analysis and charts (Erg, `mentat chart`), paused Dec 26 2026, Claude

The move to the web app goes first. Plan: https://claude.ai/artifact/7w7u8bAepNAC2qdi1zbkQ3. All work stands on `claude/project-thread-9bo7vl`.

**Merged:** 1337, 1345, 1347, 1351, 1354, 1362. 1364 (reading files) merges by itself. Nothing calls these yet.

**On the branch, reviewed by Fable:** `mentat chart FILE '{...}'`, its page, "why", and that as a tool for Qwen (`CHART_TOOL`, off, ends 2027-01-09).
- Search: 36 of 1,000 innocent made-up files blamed, 92 of 100 causes found. Real sensor data (364ac4ae): 193 of 196 found, 0 wrong. Bosch is
  exactly at its bar, so the search stays as it is.
- "It falls over time, on all tools" (`slide.py`): 33 of 1,000 false, 97 of 100 found, 44 of 100 where it also wanders. One Fable review, applied.

**Next, when there is room again:**
1. Pull requests in turn, cut from main with `git checkout claude/project-thread-9bo7vl -- FILES`, at most 400 lines: spec.py with the tests of data
   and columns that are left; chart.py with test_erg_tall.py; layout, search, slide, why, benches; picture and page; the tool last (agent core).
2. Qwen's first test, `bench/ladder/data-why.py`, by evals.yml (decision-test, 4060ti, cap 1, the branch). It never ran: the day's $10 was used up.
   Fable reads every reply against the rule in the file.
3. Dashboard screens in ui/src, for the web page only, once its picture check exists.

**Open in the search:** inf or NaN in a number column of a Parquet file gives a false find. Tools used in strict turn are never found.
