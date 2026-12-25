"""How does today's mentat do on the 21 tasks, and why does it fail? (rule written Dec 24 2026, before any run)

    gh workflow run evals.yml -f what=decision-test -f plan=bench/ladder/full-score-a.py -f run=full-score-a -f code=BRANCH -f tier=4060ti -f cap=1
    (the same for b and c, side by side)

qwen3.8:27b-q3, seed 42, once per task, 30 minutes each, nothing switched on. Three cards with 7 tasks each, $3 of caps.
What the codes in the verdict mean: bench/selfhost/full_score.py. Failures: "time" is late, slow or stuck, "wrong" is wrong, "nothing" is empty.

Before anything is read from it: 19 of the 21 tasks need a result. A card without a verdict is started once more ($1). A card whose speed is
under 80% of the middle one's: its runs that ran out of time go again on a new card, once.

A. What limits mentat, over all failed tasks:
- "wrong" is 60% or more: the model is the limit. No harness step below starts, only plain bugs, and the person hears that.
- otherwise harness work goes on, with the steps below.
B. Which steps, each only if its mark shows in at least 3 failed tasks. The one in most failed tasks goes first; a tie keeps this order:
1. Keep a long thought: T or C. Its own test and rule exist (close-thinking.py, ends Dec 28), and these tasks replace the ones it guessed.
2. No plan and no split for a small change in a huge file: S or N.
3. Files being edited stay in view: E and R together at 4 or more.
A step under 3 is dropped, not kept for later. A mark says that a step would have acted, never that it would have helped: the step's own
fail-fast ladder shows that, on at most 8 of the tasks that carry its mark, against a run without it on the same commit.
C. The number passed is the new score, quoted alone. Six tasks passed nearly always before (pr201, pr204, pr206, pr261, pr264, pr326). Two or
more of them failing means that something broke since Dec 23: that is found first, before any step.
"""
from full_score import plan

MODEL = "qwen3.8:27b-q3"
ARMS = {"today": {}}
HOURS = 3.75  # no run starts after this
globals().update(plan(MODEL, ["pr204", "pr261", "pr230", "pr143", "pr250", "pr255", "pr107"]))
