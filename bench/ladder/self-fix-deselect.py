"""The self-fix pilot (issue 297), one of its three bugs. The rule for all three: bench/selfhost/self_fix_pilot.py."""
import sys

sys.path.insert(0, "bench/selfhost")
from self_fix_pilot import plan

MODEL = "qwen3.8:27b-q3"
HOURS = 1.75  # 3 tries of 15 minutes, each with up to 9 of grading, and half an hour of checks before them
globals().update(plan("self-deselect", MODEL))
