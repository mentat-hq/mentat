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
    code = f"import runpy; p = runpy.run_path({str(tmp_path / 'ladder-plan.py')!r}); print(len(p['TASKS']), len(p['files']('soft-211', p['demo']())[1]))"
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


def rows(tool, plain=""):
    """A letter per file: r right, w wrong, u unclear."""
    return [{"arm": arm, "task": t, "pass": c == "r", "why": {"r": "", "w": "said x", "u": P["UNCLEAR"]}[c], "true": "x", "used": 1, "wall_s": 9} for arm, s in (("tool", tool), ("plain", plain)) for t, c in zip(P["TASKS"], s, strict=False)]


def test_the_rule():
    step, tasks = P["step"], P["TASKS"]
    assert step([]) == ("tool", tasks[0], 42) and step(rows("wwwr")) == ("tool", tasks[4], 42) and step(rows("r" * 14)) == ("plain", "soft-211", 42)
    assert step(rows("wwww")).startswith("Chart tool: Fail") and step(rows("r" * 11 + "www", "r" * 9)).startswith("Chart tool: Fail")
    assert step(rows("r" * 11 + "www", "w" * 6)).startswith("Chart tool: Pass") and step(rows("r" * 11 + "www", "w" * 5)) == ("plain", "soft-219", 42)
    assert step(rows("r" * 10 + "uuuu", "w" * 14)).startswith("Chart tool: Open")
