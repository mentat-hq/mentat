"""Card b of the full score. The rule is in full-score-a.py."""
from full_score import plan

MODEL = "qwen3.8:27b-q3"
ARMS = {"today": {}}
HOURS = 3.75  # no run starts after this
globals().update(plan(MODEL, HOURS, ["pr206", "pr326", "pr257", "pr146", "pr332", "pr410", "pr150"]))
