"""How does today's mentat do on the 21 tasks, and why does it fail? (rule written Dec 24 2026, before any run)

    python3 bench/remote/vast.py run --approve PLAN --run full-score-a --ladder bench/ladder/full-score-a.py ...    (b and c side by side)

qwen3.8:27b-q3, seed 42, once per task, 30 minutes each, nothing switched on. Three cards with 7 tasks each, $1 a card, $5 at most with
repeats. What the codes in the verdict mean: bench/selfhost/full_score.py.

Before anything is read from it: 18 of the 21 tasks need a result, and 3 void runs (errors, crashes, hangs) over the three cards mean broken,
no score. Tasks a card didn't get to go on one more card. A card whose median probe speed is under 80% of the middle card's: its runs
that ran out of time go again on a new card, once, and the second result counts.

A. What limits mentat, over all failed tasks. "time" is late, slow or stuck; "harness" is halt or empty; the rest is wrong.
- Fewer than 5 failed: neither is said, the 21 tasks have become too easy.
- wrong is 60% or more: the wrong tasks run once more on seed 43 ($1, its own plan). Still 60% wrong: the model is the limit. No
  harness step below starts, only plain bugs, and the person hears that.
- otherwise harness work goes on, with B.
B. Which step first. A mark counts only if it shows in at least 3 failed tasks and in a larger share of the failed than of the passed ones.
The step in most failed tasks goes first; a tie keeps this order:
1. Keep a long thought: T or C. Its test and rule exist (close-thinking.py, ends Dec 28); these tasks replace the ones it guessed.
2. No plan and no split for a small change in a huge file: S or N.
3. Files being edited stay in view: E and R together at 4 or more.
A step whose mark doesn't count is dropped, not kept for later; for 1 that deletes close-thinking.py and its patch too. If none counts, no
step starts: the failed runs that ran out of time are read by hand first, once, for one new idea.
A mark says that a step would have acted, never that it would have helped: the step's own fail-fast ladder shows that, on at most 8 of the
tasks that carry its mark, against a run without it on the same commit.
C. The number passed is the new score, quoted alone. Six tasks passed nearly always before (pr201, pr204, pr206, pr261, pr264, pr326). Two or
more of them failing means that something may have broken since Dec 23: they run on seed 43 too, and a real break is found before any step.
"""
from full_score import plan

MODEL = "qwen3.8:27b-q3"
ARMS = {"today": {}}
HOURS = 3.75  # no run starts after this
globals().update(plan(MODEL, HOURS, ["pr204", "pr261", "pr230", "pr143", "pr250", "pr255", "pr107"]))
