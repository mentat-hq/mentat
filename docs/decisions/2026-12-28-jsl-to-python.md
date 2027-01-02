# Moving small JMP scripts to Python needs a page of known differences, no code

Date: 2026-12-28

**Decision:** [One page](../jsl-to-python.md) lists where JSL and pandas give different numbers. mentat itself doesn't change, and the test
is deleted.

**Why:** Eight small scripts of our own, each with made-up tables. qwen3.8:27b-q3, mentat 36d088d8, one rented 16 GB card, 10 minutes a run,
rule written first. A run passes when the Python script gives the right tables for its own file and for a second one.

| script | what it holds | alone | with the page as AGENTS.md |
| --- | --- | --- | --- |
| heavy | formula and filter | 1 of 1 | |
| machines | Summary, Distribution window | 1 of 1 | |
| strength | Join | 1 of 1 | |
| sites | Stack, Graph Builder chart | 0 of 1: it kept the four stacked columns, and said so | |
| sensors | If with a missing value | 1 of 1 | |
| labels | counting from 1, names without spaces | 1 of 1 | |
| limits | Col Quantile | 0 of 3 | 2 of 2 |
| runs | seconds since 1904, Bivariate window | 0 of 3 | 2 of 2 |

All failed scripts were read by hand. In `limits` it took the pandas default twice and a wrong formula from memory once. In `runs` it counted from
1970 and from 1900. In the third run it counted from 1904 and the script looks right, but it wasn't done after 10 minutes. The finished answers
of `limits` and the 1900 one still said that the result is what JMP gives. JMP's analysis windows were left in JSL each time.

**What it doesn't show:** That the numbers equal JMP's: nobody here can run it, so the right answers follow JMP's public pages, and those don't
say plainly which columns Stack keeps. Long scripts, and scripts that people really use, weren't tried.

**Tried again on Jan 2 2027:** mentat's own code gave the matching rows by itself and removed claims of a match. The rows passed their mark, the
removing missed 3 of 16, and all of it was deleted: the row `JSLPY` in the [switch graveyard](../switch-graveyard.md).

**What would reopen it:** real scripts together with the tables that JMP saved from them.

**Links:** [the run](https://github.com/mentat-hq/mentat/actions/runs/52214503090), 16 tries, $0.10. The plan is `bench/ladder/jsl-python.py`
in commit 6d49e656, with the scripts in `bench/jsl/`.
