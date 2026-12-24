# Plan: mentat watches the pull requests it opens

**Next issue:** #357, slice 1: `mentat pr watch N`, in plain code.

**Goal:** after mentat opens a pull request, it says what happened to it, and later repairs it. No model runs while it waits.
The person agreed on Dec 24 2026: the watch is useful, no second small model, no general scheduling. That replaces nemotron in #357.

**On main:** `loops.py` (jobs that finish later), `donegate.py` (is it merged?), and for this repo's own CI `src/mentat/ci_classify.py` and
`scripts/pr_watch.py` ([why a PR went red](../pr-watch.md)). Nothing in mentat starts a watch.

## Slices
1. S/M, agent core. `mentat pr watch N` asks `gh` once a minute, more slowly over time, up to a total limit. It ends with one line: merged, ready,
   conflict, or red with the failing job, the first error line and its kind. `ci_classify.py` moves into `src/mentat/`, and
   `scripts/pr_watch.py` uses it there. Read only: it starts, fixes and merges nothing. Offline or without `gh` it says so and ends.
2. S, agent core: a pull request opened by a worker is watched by itself, as a `ci` loop. One line in the chat when its state changes, once per
   commit and state. Polls never count as worker activity, or they would hide a hung worker. A ghost chat keeps it in memory only.
3. M, extension UI, picture first: rows in the Overview with a state and a coloured dot. A click opens the pull request. A quiet notice when it passes,
   merges or needs the person. Merged rows leave after a set time, 10 minutes by default.
4. M, agent core, security review: mentat's main model repairs a red one, under the limits below.

## Limits for slice 4, in code
- **Same failure in several pull requests:** one repair.
- **Flakes:** only an infrastructure failure is run again, once per commit. A red main is reported, not repaired.
- **Reproduce first:** a repair that doesn't turn the failure green locally isn't pushed.
- **Never touched:** tests, CI files, check settings, approved pictures. Those go to the person.
- **Stop:** after 3 tries, at the same error twice, or at the time limit.
- **Never merged by mentat:** its own self-fix pull requests (`needs-review`).
