"""Did the shorter edit check cost pr261? Step 6 of docs/self-hosting-benchmark.md: a lost task runs again on seeds 43 and 44.

It ran out of 30 minutes on seed 42 (evals run 52292743003). One pass here: nothing broke, the change goes in. Both lost: main runs the same
three seeds next, and the change is broken only if main passes one of them. $0.40 at most.
"""
MODEL = "qwen3.8:27b-q3"
ARMS = {"fix": {}}
HOURS = 1.5
ARGS = ["--limit", "1800", "--hang", "600"]  # as in the run on seed 42


def check():
    pass


def step(rows):
    if any(r["pass"] for r in rows):
        return "pr261 passed: nothing broke"
    left = [s for s in (43, 44) if s not in {r["seed"] for r in rows}]
    return ("fix", "pr261", left[0]) if left else "pr261 lost on all three seeds: main is next"
