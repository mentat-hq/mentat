"""Card c of the full score. The rule is in full-score-a.py."""
from full_score import plan

MODEL = "qwen3.8:27b-q3"
ARMS = {"today": {}}
HOURS = 3.75  # no run starts after this
globals().update(plan(MODEL, HOURS, ["pr201", "pr264", "pr342", "pr248", "pr210", "pr109", "pr49"]))
