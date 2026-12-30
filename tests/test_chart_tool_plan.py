"""bench/ladder/chart-tool.py: its files, how it reads an answer, and its rule."""
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
P = runpy.run_path(str(ROOT / "bench/ladder/chart-tool.py"))


def test_a_copy_outside_the_repo_loads(tmp_path):
    (tmp_path / "ladder-plan.py").write_bytes((ROOT / "bench/ladder/chart-tool.py").read_bytes())  # as bench/remote/vast.py puts it on a card
    code = f"import runpy; p = runpy.run_path({str(tmp_path / 'ladder-plan.py')!r}); print(len(p['TASKS']), len(p['files']('soft-311', p['demo']())[1]))"
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True).stdout == "14 401\n"


@pytest.mark.parametrize(("text", "is_"), [("step9 T6", ("9", "6")), ("**tool step9 T6**", ("9", "6")), ("Step 9, tool T6.", ("9", "6")), ("tool step9 = T6", ("9", "6")), ("None", None),
                                           ("no single tool", None), ("step9 T6 or step2 T1", "?"), ("the oven", "?")])
def test_how_an_answer_is_read(text, is_):
    assert P["picked"](text) == is_


def test_what_counts():
    grade, read = P["grade"], P["picked"]
    assert grade("done", ["because", "step9 T6"], ["", ""], ("9", "6"), read)["pass"] and grade("done", ["x", "none"], ["", ""], None, read)["pass"]
    assert grade("done", ["x", "step1 T1"], ["", ""], ("9", "6"), read)["why"] == "said ('1', '1')" and grade("done", ["x", "hm"], ["", ""], None, read)["why"] == P["UNCLEAR"]
    assert not grade("timeout", ["x"], [""], None, read)["pass"] and grade("gave up", ["x"], [""], None, read)["end"] == "done"


def rows(tool, plain, seconds=(60, 100)):
    """A letter per file: r right, w wrong, u unclear."""
    return [{"arm": arm, "task": t, "pass": c == "r", "why": {"r": "", "w": "said x", "u": P["UNCLEAR"]}[c], "true": "x", "used": 1, "wall_s": s}
            for arm, said, s in (("tool", tool, seconds[0]), ("plain", plain, seconds[1])) for t, c in zip(P["TASKS"], said, strict=False)]


def test_both_arms_take_turns():
    order, step, done = P["ORDER"], P["step"], []
    first = {t: a for a, t in reversed(order)}  # which arm a file runs with first
    assert len(order) == 28 and all(order[i][1] == order[i + 1][1] for i in range(0, 28, 2))
    assert [[first[t] for t in kind].count("tool") for kind in (P["BIG"], P["SMALL"])] == [4, 3]
    for arm, task in order:
        assert step(done) == (arm, task, 42)
        done += [r for r in rows("r" * 14, "r" * 14) if (r["arm"], r["task"]) == (arm, task)]
    assert step(done).startswith("Chart tool: Pass") and step(done[1:]) == (*order[0], 42)  # a run that didn't count comes again


@pytest.mark.parametrize(("tool", "plain", "seconds", "is_"), [
    ("r" * 11 + "www", "r" * 11 + "www", (70, 100), "Pass"), ("r" * 11 + "www", "r" * 11 + "www", (71, 100), "Fail"),
    ("r" * 11 + "www", "r" * 12 + "ww", (60, 100), "Fail"), ("wwww", "", (60, 100), "Fail"), ("www", "r" * 12, (60, 100), "Fail"),
    ("r" * 10 + "wwwu", "w" * 14, (60, 100), "Open"), ("r" * 12 + "ww", "r" * 12 + "wu", (60, 100), "Open"), ("r" * 13 + "u", "w" * 14, (60, 100), "Pass"),
    ("r" * 14, "r" * 14, (126, 180), "Pass"), ("r" * 13 + "u", "w" * 14, (80, 100), "Fail")])
def test_the_rule(tool, plain, seconds, is_):
    assert P["step"](rows(tool, plain, seconds)).startswith(f"Chart tool: {is_}")


def test_a_few_runs_at_the_limit_do_not_decide_the_time():
    done = rows("r" * 14, "r" * 14)
    for r in done[:3]:
        r["wall_s"] = 1200
    assert P["step"](done).startswith("Chart tool: Pass")


def test_the_runner_takes_the_plan():
    assert runpy.run_path(str(ROOT / "bench/selfhost/ladder.py"))["lacks"](ROOT / "bench/ladder/chart-tool.py") == ""
