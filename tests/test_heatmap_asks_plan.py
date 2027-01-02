"""bench/ladder/heatmap-asks.py: every request has a valid answer, the old page is the one without the heatmap, and the rule ends as written."""
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
was = os.getcwd()
os.chdir(ROOT)
P = runpy.run_path(str(ROOT / "bench/ladder/heatmap-asks.py"))
os.chdir(was)
SPEC = P["spec"]


@pytest.mark.parametrize("task", [*P["NEW"], *P["NEAR"]])
def test_every_request_has_a_valid_answer(task):
    file, _, answers = P["ASKS"][task]
    for a in answers:
        d = {k: v[0] if isinstance(v, tuple) else v for k, v in a.items() if k != "where" or v}
        assert SPEC.problem(d, P["FILES"][file]) == "" and P["OLD"]["right"](d, answers, P["FILES"][file])
        assert (d["chart"] == "heatmap") == (task in P["NEW"])


def test_the_old_page_has_no_heatmap():
    pages = P["pages"]()
    assert "heatmap" not in pages["before"] and "heatmap" in pages["now"] and "  bar  " in pages["before"]


def play(wrong=()):
    rows = []
    while isinstance(got := P["step"](rows), tuple):
        arm, task, seed = got
        rows.append({"arm": arm, "task": task, "seed": seed, "pass": (arm, task) not in wrong and (arm, task, seed) not in wrong, "tries": [{"text": "{}", "error": ""}]})
    return got, len(rows)


def test_the_rule():
    said, n = play()
    assert said.startswith("Heatmap on Qwen's page: Yes.") and 96 < n <= 96 + 40
    assert play(wrong=[("now", "matrix")])[0].split(".")[0].endswith("Yes") and play(wrong=[("now", "matrix"), ("now", "weeks")]) [0].split(".")[0].endswith("No")
    assert ": No." in play(wrong=[("now", "why")])[0] and ": No." in play(wrong=[("now", "spread")])[0]
    assert ": Yes." in play(wrong=[("before", "spread"), ("now", "spread")])[0]  # the old page missed it too


def test_the_shaky_request_is_counted_over_twenty_seeds():
    def shaky(before, now):
        return play(wrong=[*(("before", "why-low", 61 - i) for i in range(20 - before)), *(("now", "why-low", 42 + i) for i in range(20 - now))])[0]
    assert ": Yes." in shaky(10, 6) and ": No." in shaky(10, 5) and ": Yes." in shaky(20, 16) and ": No." in shaky(20, 15) and ": Yes." in shaky(4, 0)


def test_a_talk_reads_the_new_files():
    P["OLD"]["talk"].__globals__["PAGE"] = P["pages"]()["now"]
    row = P["OLD"]["talk"](lambda said: '{"chart": "heatmap", "x": "predicted", "group": "actual"}', "matrix")
    assert row["pass"] and row["first"]


def test_the_runner_takes_it():
    plan = ROOT / "bench/ladder/heatmap-asks.py"
    assert runpy.run_path(str(ROOT / "bench/selfhost/ladder.py"))["lacks"](plan) == ""
