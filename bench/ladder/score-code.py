"""The code score: how many of 30 sealed tasks mentat solves alone. Twice a month, never for trying out an idea. (rule by Fable, Jan 1 2027, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/score-code.py -f code=COMMIT -f run=code-CARD-SEED -f tier=4060ti -f cap=1

CARD is a to e: five runs at the same time, 6 tasks each, as many as fit into a run's 5 hours if all time out. Add up the five verdicts. COMMIT is the latest release's.
Question: is mentat good at small code changes yet?
Bar: 24 of 30 in two runs in a row, seeds 42 and 43 first. Then the README's line changes for code. Until Jan 15 2027: the same release on two seeds
differs by no more than 3, and gemma4:12b (MODEL below, on a branch) scores at least 4 lower, or the score is dropped.
Baseline: none, never measured.
Code: ffa0cdf4
qwen3.8:27b-q3, 30 minutes a task. 3 void runs over the five cards, or a task that wasn't run or can't be graded, is no score: those go on one more card.
The tasks: merged pull requests of mentat itself, picked by bench/selfhost/sealed.py. In the public log each says "fail", whatever came out: the arm is
called result-hidden for that. A card that was lost says "Count: 3 of 5 finished" and which slots are missing: those
go on a new card, two to six together, lost cards' mixed (-f run=code-t09-t14-42), and the counts add up; never a slot that a count already holds. Only one
left in the whole round (it couldn't be graded): run its card once more, and the new count replaces the old one. Nobody opens the encrypted results. Once somebody did, the 30 are used up: they join the working set (dev-pr) and a new 30 is picked.
"""
import sys
from pathlib import Path

from full_score import sealed

MODEL = "qwen3.8:27b-q3"
ARMS = {"result-hidden": {}}
HOURS = 3.75
globals().update(sealed(MODEL, HOURS, Path(sys.argv[sys.argv.index("--out") + 1]).name if "--out" in sys.argv else ""))
