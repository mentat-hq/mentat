"""bench/ladder/jsl-long.py: its data holds the cases that it is about, and its rule ends where the docstring says."""
import importlib.util
import itertools
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]


@pytest.fixture
def plan(monkeypatch):
    monkeypatch.chdir(ROOT)
    spec = importlib.util.spec_from_file_location("jsl_long", ROOT / "bench/ladder/jsl-long.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_every_data_set_holds_the_hard_cases(plan):
    s = plan.sheet()
    for seed in (*plan.SEEDS, "again"):
        runs = plan.make("folder", seed, s)[1]["all_runs.csv"]
        assert {"", "Unknown"} <= {x["temp_c"] for x in runs} | {x["furnace"] for x in runs}
        report = plan.make("report", seed, s)[1]["report.csv"]
        assert {0, 1} == {x["alarm"] for x in report} and {"no data", "out", "ok"} <= {x["verdict"] for x in report}
        assert plan.make("screen", seed, s)[1]["bad_wafers.csv"]
    first, again = (plan.make("screen", seed, s)[1]["limits.csv"] for seed in (1, "again"))
    assert len(first) != len(again)
    assert len(plan.SCRIPTS["report"]["report.jsl"].splitlines()) > 300 and "a row per month" in plan.SCRIPTS["report"]["report.jsl"].split("New Window")[1]


def test_the_rule_says_yes_only_with_seven_of_nine_and_two_on_each(plan):
    for passes in itertools.product((True, False), repeat=9):
        rows, left = [], iter(passes)
        while isinstance(k := plan.step(rows), tuple):
            rows.append({"arm": k[0], "task": k[1], "seed": k[2], "pass": next(left), "why": "", "claims": [], "wall_s": 1})
        by = {t: [r["pass"] for r in rows if r["task"] == t] for t in plan.TASKS}
        good = sum(map(sum, by.values())) >= 7 and all(sum(v) > 1 for v in by.values())
        assert k.startswith("Yes") == good and len(rows) >= 6


def test_a_missing_number_may_be_written_in_several_ways(plan, tmp_path):
    s, path = plan.sheet(), tmp_path / "a.csv"
    path.write_text(f"a,b{os.linesep}1,NaN{os.linesep}.,3\n")
    assert plan.wrong(path, [{"a": 1, "b": ""}, {"a": "", "b": 3}], s) == "" and "not 4" in plan.wrong(path, [{"a": 1, "b": ""}, {"a": "", "b": 4}], s)
