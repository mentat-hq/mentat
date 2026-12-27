"""Does mentat with the kept add-on fix its own two bugs? The confirming run that bench/ladder/addon.py asks for.

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/addon-confirm.py -f run=NAME-BUG -f tier=4060ti -f cap=0.45

Rule, tries, note and grading are those of bench/ladder/self-fix-check.py: BUG is deselect or marker, one card each, up to 2 tries of 30
minutes, and mentat has to end by itself with every test passing. The worker doesn't think and has the add-on, as in addon.py's third side,
whose gate runs first here too. The add-on was kept on Dec 26 2026 (8 of 10 right, today's mentat 4).
- Both fixed: the trial on three fresh bugs starts (self-fix-check.py).
- Otherwise the add-on stays kept, since ten tasks decided that and not these two, and the trial waits for the next improvement.
"""
import runpy

MODEL = "qwen3.8:27b-q3"
HOURS = 2.25
DOWNLOAD_GB = 0.4
ADDON = runpy.run_path("bench/ladder/addon.py")
RULE = runpy.run_path("bench/ladder/self-fix-check.py")
ARMS = {"addon": ADDON["ARMS"]["addon"]}
run = RULE["run"]


def check():
    RULE["check"]()
    ADDON["check"].__globals__["CARD"] = "marker"  # which card it is matters only to addon.py's own order of runs
    ADDON["check"]()
    if missed := ADDON["GATE"]["missed"]:
        raise ValueError(f"the add-on missed its gate: {missed}, {ADDON['GATE']['said']}")


def step(rows):
    said = RULE["step"](rows)
    return said if isinstance(said, str) else ("addon", *said[1:])
