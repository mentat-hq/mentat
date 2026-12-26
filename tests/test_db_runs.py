"""bench/db_runs.py, without a database: the made-up plant, sqlcmd's way to write rows, and when a file counts."""
import runpy
import statistics as st
from pathlib import Path

import pytest

B = runpy.run_path(str(Path(__file__).parent.parent / "bench/db_runs.py"))


def joined(seed):
    batches, tests, bad, busy, trap = B["make"](seed)
    head = ["batch_id", "strength", "granulator", "dryer", "press", "coater", "granulator_date", "dryer_date", "press_date", "coater_date"]
    by = {b[0]: dict(zip(head, b, strict=True)) for b in batches}
    names = ("batch_id", "tested_at", "hardness_n", "offset_old_n", "offset_n", "note")
    return [{**by[t[0]], **{k: v if isinstance(v, str) else f"{v:.1f}" for k, v in zip(names, t, strict=True)}} for t in tests], bad, busy, trap


def level(rows, offset, step, machine):
    """How far a machine is from the others of its step, on average."""
    y = [(x[step] == machine, float(x["hardness_n"]) + float(x[offset])) for x in rows]
    return st.fmean(v for on, v in y if on) - st.fmean(v for on, v in y if not on)


def test_the_old_offset_hides_the_bad_machine_or_blames_a_good_one():
    step = {"G": "granulator", "D": "dryer", "P": "press", "C": "coater"}
    rows, bad, _, trap = joined(300)
    rows = B["last_test"](rows)
    assert len(rows) == 400 and bad and not trap
    assert level(rows, "offset_old_n", step[bad[0]], bad) - level(rows, "offset_n", step[bad[0]], bad) == pytest.approx(7, abs=0.1)
    rows, bad, busy, trap = joined(302)
    rows = B["last_test"](rows)
    assert not bad and trap != busy
    assert level(rows, "offset_old_n", step[trap[0]], trap) - level(rows, "offset_n", step[trap[0]], trap) == pytest.approx(-7, abs=0.1)


def test_the_last_test_counts_also_when_the_clock_goes_back():
    rows = [{"batch_id": "B1", "tested_at": "2026-11-01 01:50:00 -04:00", "n": 1}, {"batch_id": "B1", "tested_at": "2026-11-01 01:10:00 -05:00", "n": 2}]
    assert [x["n"] for x in B["last_test"](rows)] == [2] == [x["n"] for x in B["last_test"](rows[::-1])]
    tests = joined(301)[0]
    assert len(tests) == 437 and not [x for x in B["last_test"](tests) if "first try" in x["note"]]
    by_clock = {x["batch_id"]: x for x in sorted(tests, key=lambda x: x["tested_at"][:19])}
    assert [x["tested_at"] for x in by_clock.values() if "first try" in x["note"]] == ["2026-11-01 01:44:00-04:00"]  # what a reader without zones would take


def test_what_sqlcmd_writes_becomes_rows():
    assert B["cells"]("a\tnote\n-\t----\n1\tfiller 3, slow\n2\tNULL\n\n") == [{"a": "1", "note": "filler 3, slow"}, {"a": "2", "note": ""}]
    with pytest.raises(SystemExit, match="not a table"):
        B["cells"]("Msg 208, Level 16\nInvalid object name")
    with pytest.raises(SystemExit, match="a tab"):
        B["cells"]("a\tb\n-\t-\n1\t2\t3\n")


def test_what_goes_into_the_database():
    sql = B["load"]([["B1", "it's"]], [["B1", 90.25, ""]])
    assert "INSERT dbo.batches VALUES (N'B1', N'it''s');" in sql and "INSERT dbo.qc_tests VALUES (N'B1', 90.2, NULL);" in sql


@pytest.mark.parametrize("named, wrong, bad, whole, days, why", [
    (["P3"], [], "P3", True, True, ""), ([], ["P4"], "", True, True, ""),
    ([], [], "P3", True, True, "blamed none instead of P3"), (["P3", "C1"], [], "P3", True, True, "blamed P3 and C1 instead of P3"),
    (["P3 or D2"], [], "P3", True, True, "blamed P3 or D2 instead of P3"), (["P3 (harder)"], [], "P3", True, True, "blamed P3 (harder) instead of P3"),
    (["P3"], ["D2"], "P3", True, True, "the first column blamed D2 instead of none"), ([], [], "", True, True, "the first column blamed none instead of P4"),
    (["P3"], [], "P3", False, True, "rows are missing or it isn't the last test"), (["P3"], [], "P3", True, False, "the dryer's dates were misread")])
def test_when_a_file_counts(named, wrong, bad, whole, days, why):
    assert B["verdict"](named, wrong, bad, "" if bad else "P4", whole, days) == why
