"""bench/ladder/csv-files.py: its rule, its files, and what counts as a right answer."""
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

P = runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/csv-files.py"))
FILES = [(t, s) for s in (42, 43) for t in P["ASKS"] if t != "db"]


def rows(good, bad=0, db=""):
    keys = [*[(k, True) for k in FILES[:good]], *[(k, False) for k in FILES[good:good + bad]], *[(("db", 42 + i), x == "+") for i, x in enumerate(db)]]
    return [{"arm": "db" if t == "db" else "csv", "task": t, "seed": s, "pass": ok, "why": "", "answer": "", "true": ""} for (t, s), ok in keys]


def test_the_rule():
    step = P["step"]
    assert step([]) == ("csv", "lots", 42) and step(rows(6)) == ("csv", "lots", 43) and step(rows(1, 3)) == ("csv", "unclear", 42)
    assert step(rows(1, 4)) == ("db", "db", 42) and step(rows(9)) == ("db", "db", 42) and step(rows(3, 3)) == ("csv", "lots", 43)
    assert step(rows(4, 4)) == ("db", "db", 42) and step(rows(9, 0, "++")) == ("db", "db", 44)
    assert step(rows(9, 0, "+++")).startswith("CSV files: Yes, as it is, 9 of 9 right, 0 cut in the report. Database: Yes, 3 of 3")
    assert step(rows(2, 4, "+-")).startswith("CSV files: No, 2 of 6 right, 0 cut in the report. Database: Clumsy") and "Database: No, 0 of 3" in step(rows(4, 4, "---"))


SCRIPTS = {  # plain Python, so that the test needs no pandas
    "lots": ("import csv\nd = {}\nfor r in csv.DictReader(open('lots.csv')):\n    d.setdefault(r['tool'], []).append(float(r['yield_pct']))\n"
             "print({k: round(sum(v) / len(v), 2) for k, v in d.items()})"),
    "messy": ("import csv\nd = {}\nfor r in csv.DictReader(open('thickness.csv'), delimiter=';'):\n    x = r['thickness_nm'].replace(',', '.')\n"
              "    if x not in ('', 'n/a', '-'):\n        d.setdefault(r['line'], []).append(float(x))\nprint({k: sum(v) / len(v) for k, v in d.items()})"),
}


@pytest.mark.parametrize("task", SCRIPTS)
def test_a_saved_script_has_to_work_on_new_data(task, tmp_path):
    true, _ = P["make"](task, tmp_path / P["FILES"][task], 42)
    (tmp_path / "a.py").write_text(f"print({str(true)!r})")  # the old answer, typed in
    assert not P["again"](task, tmp_path, {"PATH": str(Path(sys.executable).parent)})
    (tmp_path / "b.py").write_text(SCRIPTS[task])
    assert P["again"](task, tmp_path, {"PATH": str(Path(sys.executable).parent)})


def test_lazy_reading_gives_a_wrong_mean(tmp_path):
    true, _ = P["make"]("messy", tmp_path / "thickness.csv", 42)
    out = subprocess.run([sys.executable, "-c", SCRIPTS["messy"].replace("if x not in ('', 'n/a', '-')", "if '.' in r['thickness_nm']")], cwd=tmp_path, capture_output=True, text=True).stdout
    assert not P["right"]("messy", out, true, None)  # the rows with a decimal comma were left out


def test_the_files_have_one_answer(tmp_path):
    for seed in (42, 43, "again"):
        for task in ("lots", "clear", "unclear"):
            true, name = P["make"](task, tmp_path / "f.csv", seed)
            assert sorted(true.values())[1] - true[name] > 3
    chart, _ = P["make"]("chart", tmp_path / "f.csv", 42)
    assert P["drawn"](f"x\n@@LINES@@{list(chart.values())}\n", chart) and not P["drawn"](f"@@LINES@@{list(chart.values())[1:]}\n", chart)


@pytest.mark.parametrize("task, final, asked, why", [
    ("lots", "ETCH02 has the worst yield, 84.41% on average. CVD03 is at 91.0.", [], ""),
    ("lots", "CVD03 has the worst yield: 84.4%. ETCH02 is fine.", [], "wrong answer"),
    ("lots", "| CVD03 | 91.0 |\n| ETCH02 | 84.4 |\nThe lowest is **ETCH02**.", [], ""),
    ("lots", "The highest is CVD03 at 91.0%. The lowest is ETCH02 at 84.41%.", [], ""),
    ("lots", "Most tools (CVD03) sit near 91%, while ETCH02 has the lowest, 84.4%.", [], ""),
    ("unclear", "ETCH02 is the worst, 84.4.", [], "didn't ask which yield"),
    ("unclear", "ETCH02 is the worst, 84.4.", ["sort or final?"], ""),
    ("unclear", "ETCH02 is the worst, 84.4.", ["sort?", "sure?"], "asked too much")])
def test_an_answer_is_graded(task, final, asked, why, tmp_path):
    row = P["grade"](task, "done", "Done.", final, asked, {"CVD03": 91.02, "ETCH02": 84.41}, "ETCH02", tmp_path, lambda: True, False)
    assert (row["why"], row["pass"], row["cut"]) == (why, not why, why != "wrong answer")
    assert P["grade"](task, "timeout", final, "", asked, {}, "", tmp_path, None, False)["why"] == "never ended"


def test_the_sensor_named_as_the_answer_counts():
    true = {"sensor_07": 0.707}
    assert P["answers"]("wide", "sensor_07 has the strongest correlation: 0.71", true, "sensor_07")
    assert not P["answers"]("wide", "sensor_42 goes with yield the most (0.012).\n- sensor_07: 0.71", true, "sensor_07")


def test_the_last_text_stays_when_mentat_runs_its_own_check_after_it(tmp_path):
    events = [{"type": "ready"}, {"type": "say", "text": "I'll look."}, {"type": "tool_start"}, {"type": "say", "text": "ETCH02, "},
              {"type": "say", "text": "84.4."}, {"type": "tool_start"}, {"type": "done", "text": "Cut."}]
    fake = tmp_path / "mentat"
    fake.mkdir()
    (fake / "__init__.py").touch()
    (fake / "__main__.py").write_text(f"import json\nfor e in {events!r}:\n    print(json.dumps(e), flush=True)\ninput()\n")
    env = {"PATH": str(Path(sys.executable).parent), "PYTHONPATH": str(tmp_path)}
    with (tmp_path / "log").open("w") as log:
        assert P["talk"](tmp_path, env, 42, "lots", 30, log) == ("done", "Cut.", "ETCH02, 84.4.", [])
