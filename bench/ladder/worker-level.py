"""Does a lower thinking level for the worker save time on coding, without losing tasks? (rule by Fable, Dec 23 2026, before the first run)

    python3 bench/remote/vast.py run ... --ladder bench/ladder/worker-level.py

The conductor stays as today: medium lost 4 of 80 chat answers on Dec 23, and the conductor answers the chats. The worker does nearly all
the thinking on a coding task. "today" sends nothing, so Qwen's chat template says xhigh.
A first try on odin was stopped on request before it had a result, and none of its runs count here.

Rule, on the five tasks that today's setting solves, seed 42, the three levels one after another on each task:
1. Time: a failed or timed-out run counts as 30 minutes. Medium wins at 70% of today's time or less. Low wins over a winning medium at 90%
   of medium's time or less, and over today's setting at 70%.
2. A missing test is never a fail. A task both passed, but where only one of the two wrote a test, is left out of both times. Fewer than
   three tasks left: that level doesn't win. Two or more tasks where today's run wrote a test and the level's didn't: neither.
3. The winner must not break a task: one that it fails on seeds 42, 43 and 44, and that today's setting passes on at least two of them.
   A broken winner is out for good, and the next best is checked the same way.
A level whose loss is certain gets no more runs. One seed can't prove a small saving, and the pull request says so. No level wins: the
setting is deleted. (pr109 was in the first rule. Today's setting never solved it, so it can't show a broken level.)
"""
import itertools
import os
import re
import sys
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARGS = ["--prs", "--limit", "1800", "--hang", "600", "--reviewer", "off"]
ARMS = {"today": {}, "medium": {"MENTAT_WORKER_EFFORT": "medium"}, "low": {"MENTAT_WORKER_EFFORT": "low"}}
HOURS = 3.75  # a job ends after 5 hours: 30 minutes of setup, a last run of 30, grading and copying
TASKS = ("pr201", "pr206", "pr326", "pr264", "pr261")
SEEDS = (42, 43, 44)
TEST = re.compile(r"^\+\+\+ b/(tests?/|(.*/)?test_[^/]+$)", re.M)
ENDS = [(True, True, 0), (True, True, 1800), (True, False, 0), (True, False, 1800), (False, False, 1800)]  # pass, test, seconds


def wrote_test(r):
    out = Path(sys.argv[sys.argv.index("--out") + 1])
    diff = out / f"{r['n']:03}-{r['arm']}-{r['task']}-{r['seed']}" / r["task"] / "diff.patch"
    return bool(TEST.search(diff.read_text(errors="replace")))


def faster(got, arm, base, limit):
    a = b = left = missed = 0
    for task in TASKS:
        (p1, t1, s1), (p2, t2, s2), now = got[arm, task, 42], got[base, task, 42], got["today", task, 42]
        missed += p1 and now[0] and now[1] and not t1
        if p1 and p2 and t1 != t2:
            continue
        left += 1
        a, b = a + (s1 if p1 else 1800), b + (s2 if p2 else 1800)
    return left >= 3 and missed < 2 and a <= limit * b


def lost(got, arm):
    """True once no end of the open runs lets the level win over today's setting any more."""
    need = [(x, t, 42) for t in TASKS for x in (arm, "today")]
    todo = [r for r in need if r not in got]
    if len(todo) > 6:  # nothing is certain yet, and it would be slow to try
        return False
    return not any(faster({**got, **dict(zip(todo, ends, strict=True))}, arm, "today", 0.7 if arm == "medium" else 0.9)
                   for ends in itertools.product(ENDS, repeat=len(todo)))


def broken(got, arm):
    """True, False, or the run that is needed to know."""
    for task in (t for t in TASKS if not got[arm, t, 42][0]):
        for who, enough in (("today", 2), (arm, 1)):  # today's setting first: without two passes there is nothing to break
            passed = 0
            for i, seed in enumerate(SEEDS):
                if passed >= enough or passed + len(SEEDS) - i < enough:
                    break
                if (who, task, seed) not in got:
                    return who, task, seed
                passed += got[who, task, seed][0]
            if (who == "today") != (passed >= enough):
                break  # nothing to break, or solved once
        else:
            return True
    return False


def step(rows):
    got = {(r["arm"], r["task"], r["seed"]): (r["pass"], wrote_test(r), r["wall_s"]) for r in rows}
    out = {arm for arm in ("medium", "low") if lost(got, arm)}
    if len(out) == 2:
        return verdict(got, "today", out)
    for i, task in enumerate(TASKS):
        for arm in (*list(ARMS)[i % 3:], *list(ARMS)[:i % 3]):
            if arm not in out and (arm, task, 42) not in got:
                return arm, task, 42
    while True:
        medium = "medium" not in out and faster(got, "medium", "today", 0.7)
        low = "low" not in out and faster(got, "low", *(("medium", 0.9) if medium else ("today", 0.7)))
        best = "low" if low else "medium" if medium else "today"
        state = best != "today" and broken(got, best)
        if state is False:
            return verdict(got, best, out)
        if state is not True:
            return state
        out.add(best)


def verdict(got, best, out):
    parts = []
    for arm in ARMS:
        runs = [got[arm, t, 42] for t in TASKS if (arm, t, 42) in got]
        parts.append(f"{arm} {sum(r[0] for r in runs)} of {len(runs)} passed, {sum(r[1] for r in runs)} with a test, "
                     f"{sum(r[2] if r[0] else 1800 for r in runs) / 60:.0f} minutes" + (", out" if arm in out else ""))
    return f"The worker's level: {best}. Seed 42: {'. '.join(parts)}"


def check():
    root = next(p for p in (Path.cwd(), *Path.cwd().parents, Path("/root/mentat")) if (p / "src/mentat/llamacpp.py").is_file())
    sys.path.insert(0, str(root / "src"))
    from mentat import llamacpp, llm, toolfmt
    ask = [{"role": "user", "content": "hi"}]
    for arm, env in ARMS.items():
        os.environ.pop("MENTAT_WORKER_EFFORT", None)
        os.environ.update(env)
        worker = llamacpp.request(llm.body(MODEL, ask, 8192, **toolfmt.worker_extra()[1])).get("chat_template_kwargs", {})
        conductor = llamacpp.request(llm.body(MODEL, ask, 8192)).get("chat_template_kwargs", {})
        assert worker.get("reasoning_effort") == env.get("MENTAT_WORKER_EFFORT"), (arm, worker)
        assert "reasoning_effort" not in conductor, conductor
    os.environ.pop("MENTAT_WORKER_EFFORT", None)
