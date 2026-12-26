"""Does mentat lose bugs because a person describes them vaguely, with the model it ships today? (rule by Fable, Dec 24 2026, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/human-requests.py -f run=human-requests-a -f tier=4060ti -f cap=0.60

The same bug twice, same code, model and seed: "own" is the words a person typed, "precise" names the place and what should happen. A case is
lost when precise passes at least 2 of 3 and own passes 0 of 3. Cheapest first, seed 42 unless said otherwise:
1. One case both ways. If the first two precise runs both fail, the set is too hard: end.
2. The other precise runs. As soon as three passes are out of reach, the set is too hard: end, nothing said about vagueness.
3. Own words, only where precise passed. A pass means that this case is not lost. Fewer than two that can still be lost: vagueness is not the
   problem, end.
4. Where own words failed, seeds 43 and 44: a pass clears the case. Then precise on 43, and on 44 if that failed.
Two cases lost: vagueness costs bugs, and work on it may start. It stops at the second one. Before that is told to anyone, Claude reads the
failed diffs of both by hand, and the passing ones of 70c88c, whose test any printed help satisfies. One that fixes the bug in a way that our tests don't see takes its case out, and the rest decides.

A timeout (30 minutes) is a fail. No pass rate is quoted: the fixes are public. 5 to 16 runs are likely, 30 the most that the rule can ask for.
A card starts none after 3.75 hours. What is left goes on another card: the finished rows go into BEFORE, on the same mentat code. After the
third card, $1.80 in all, or on Dec 31 it ends without a verdict.
"""
import sys
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"precise": {}, "own": {}}
HOURS = 3.75
# hq-cd4662 stood third and goes last: its pair was void twice (speeds over 15% apart), and the other two may settle the rule without it.
CASES = ["hq-70c88c", "hq-726de6", "hq-33e050", "hq-b3d2dd", "hq-cd4662"]
BEFORE = [  # rows of earlier cards, evals runs 51845895930 (went offline) and 51877146298 (the void pair; precise passed both times)
    {"arm": arm, "task": f"hq-{case}", "seed": 42, "pass": True}
    for arm, cases in (("precise", ("70c88c", "726de6", "33e050", "b3d2dd", "cd4662")), ("own", ("70c88c", "726de6"))) for case in cases
]
sys.path.insert(0, str(Path.cwd() / "bench/selfhost"))


def check():
    import human
    if not human.rented():
        raise ValueError("this runs an outside project's code: only on a rented card")
    human.install_go()


def run(arm, task, seed, env, folder):
    import human
    return human.bench(MODEL, task, arm, seed, env, folder)


def step(new, cases=None):
    cases, rows = cases or CASES, [*BEFORE, *new]
    got = {(r["arm"], r["task"], r["seed"]): r["pass"] for r in rows}
    told = " Runs: " + ", ".join(f"{r['task']} {r['arm']} {r['seed']} {'pass' if r['pass'] else r.get('category', 'fail')}" for r in rows)

    def runs(arm, case):
        return [got[arm, case, s] for s in (42, 43, 44) if (arm, case, s) in got]

    solved = [c for c in cases if runs("precise", c)[:1] == [True]]
    failed = [c for c in cases if runs("precise", c)[:1] == [False]]
    left = [c for c in cases if c not in solved + failed]
    if failed[:2] == cases[:2] or len(solved) + len(left) < 3:
        return f"Too hard: the precise version fails on {' '.join(failed)}. Nothing is said about vagueness.{told}"
    if solved and not any(a == "own" for a, _, _ in got):
        return "own", solved[0], 42
    if left:
        return "precise", left[0], 42
    lost, open_ = [], []
    for c in solved:
        own, precise = runs("own", c), runs("precise", c)
        if any(own) or precise.count(False) == 2:
            continue
        (lost if len(own) == 3 and precise.count(True) == 2 else open_).append(c)
    if len(lost) == 2:
        return f"Vagueness costs bugs: {' '.join(lost)} are solved when described precisely, never in the person's words. Read their diffs first.{told}"
    if len(lost) + len(open_) < 2:
        return f"Vagueness is not the problem: at most {len(lost) + len(open_)} of {len(solved)} solved cases is lost to it.{told}"
    if first := [c for c in open_ if not runs("own", c)]:
        return "own", first[0], 42
    c = open_[0]
    arm = "own" if len(runs("own", c)) < 3 else "precise"
    return arm, c, 42 + len(runs(arm, c))
