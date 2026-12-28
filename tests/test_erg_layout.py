"""Which date belongs to which step (src/mentat/erg/layout.py). The name styles are standing cases the person asked for."""
import sys

import pytest

from mentat.erg import data, duck, layout


def pairs(columns, answered=""):
    """Steps, numbers and dates by a mark in front of each name: s, n, d."""
    of = {k: [c[2:] for c in columns if c[0] == k] for k in "snd"}
    return layout.pair([c[2:] for c in columns], of["s"], of["n"], of["d"], answered)


@pytest.mark.parametrize("step, date", [
    ("step1", "date step1"), ("tool_step1", "step1_date"), ("tool step1", "date step 1"), ("STEP_01_TOOL", "Step1 Time"), ("press", "press date"), ("press", "press_time_in"),
    ("PressTool", "pressTimestamp"), ("coater_id", "coater_out"), ("tool step1", "step1_in"), ("Tablet press", "tablet press end time"), ("eqp1", "date1"), ("tool3", "ts_3")])
def test_names_pair(step, date):
    assert pairs([f"s {step}", "s other", f"d {date}", "d shipped"]) == ({step: date}, None, "")


def test_what_was_done_goes_with_the_tool_that_did_it():
    assert pairs(["s MIXER", "d MIXED_AT", "s COATER", "d COATED_AT", "s RACK", "d FORMED_AT"])[0] == {"MIXER": "MIXED_AT", "COATER": "COATED_AT", "RACK": "FORMED_AT"}
    assert pairs(["s dryer", "s granulator", "d dried", "d granulation time"])[0] == {"dryer": "dried", "granulator": "granulation time"}
    assert pairs(["s MIXER", "d MIXED_AT", "d COATED_AT", "s COATER", "s RACK", "d FORMED_AT"])[0] == {"MIXER": "MIXED_AT", "COATER": "COATED_AT"}  # they don't stand alike
    assert pairs(["s press", "d press date", "s coater", "d coater date", "s site", "d test date"])[1] == "test date"
    assert pairs(["s press", "d press date", "s coater", "d coater date", "s site", "d shipped_at"])[0] == {"press": "press date", "coater": "coater date"}
    assert pairs(["s press", "d press date", "s tester", "d tested at"])[1] == "tested at" and pairs(["s filter", "s order", "d filtered at", "d ordered"])[0] == {"filter": "filtered at", "order": "ordered"}


def test_the_end_of_a_step_goes_before_its_start():
    assert pairs(["s press", "d press_in", "d press_out", "s coater", "d coater_in"])[0] == {"press": "press_out", "coater": "coater_in"}


def test_tool_chamber_and_recipe_share_the_date_of_their_step():
    assert pairs(["s step1_tool", "s step1_recipe", "s step2_tool", "d step1_date", "d step2_date"])[0] == {"step1_tool": "step1_date", "step1_recipe": "step1_date", "step2_tool": "step2_date"}


WIDE = ["s tool step1", "s tool step2", "n meas 1", "n meas 2", "d date 1", "d date 2"]


def test_a_tie_is_one_question():
    found, row, question = pairs(WIDE)
    assert found == {} and row is None and question == 'Is "date 1" the time of "tool step1" or of "meas 1"? The answer is used for date 2 too.'
    assert pairs(WIDE, "step") == ({"tool step1": "date 1", "tool step2": "date 2"}, None, "")
    assert pairs(WIDE, "measurement") == ({"meas 1": "date 1", "meas 2": "date 2"}, None, "")
    assert pairs(WIDE, "neither") == ({}, None, "")


def test_the_neighbour_in_the_file_settles_a_tie():
    assert pairs(["s step1", "d date1", "s step2", "d date2", "s step3", "n meas1", "n meas2"]) == ({"step1": "date1", "step2": "date2"}, None, "")


def test_a_date_of_the_same_name_belongs_to_all_of_it():
    assert pairs(["s blend tool", "n blend time", "d blend date"])[0] == {"blend tool": "blend date", "blend time": "blend date"}
    assert pairs(["s press 1", "d date 1", "d press 1 date"])[0] == {"press 1": "press 1 date"}


def test_the_date_of_the_row():
    assert pairs(["s press", "s coater", "d date"]) == ({}, "date", "")
    assert pairs(["s press", "d press date", "d test_date", "n hardness"]) == ({"press": "press date"}, "test_date", "")
    assert pairs(["s press", "n hardness", "d hardness_time", "d press_time"])[0] == {"press": "press_time", "hardness": "hardness_time"}
    assert pairs(["s step1", "s step2", "d packed"])[1] == "packed"  # the only one


@pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
def test_a_wide_file(tmp_path, duckdb):
    f = tmp_path / "wide.csv"
    rows = ["batch,tablet,tool step1,date step1,tool step2,date step2,tool step3,tool step4,site,hardness,test date"]
    for b in range(40):  # step 2 is dated before step 1 in some batches; step 3 has no date; step 4's tool differs between the tablets of a batch
        for t in range(5):
            rows.append(f"B{b:02},{t},T{b % 3},2026-11-{b % 28 + 1:02},U{b % 2},2026-11-{(b * 7) % 28 + 1:02},V{b % 4},W{t % 2},{'north' if b % 2 else 'south'},{90 + b % 7 + t},2026-12-{b % 28 + 1:02}")
    f.write_text("\n".join(rows) + "\n")
    t = data.table(f, tmp_path / "home")
    seen = layout.read(t, lambda sql: duck.query(sql, t.files))
    assert (seen.unit, seen.units, seen.split, seen.row_date, seen.question) == ("batch", 40, ["tool step4"], "test date", "")
    assert seen.dates == {"tool step1": "date step1", "tool step2": "date step2"} and seen.numbers == ["tablet", "hardness"]
    assert seen.says() == ("40 units, one per batch\nsteps with their date: tool step1 (date step1), tool step2 (date step2)\n"
                           "steps without a date of their own, they go by test date: tool step3, site\nnumbers: tablet, hardness\n"
                           "not searched, they differ inside one batch: tool step4") and seen.coded == []


@pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
def test_a_date_that_is_mostly_missing_is_no_pair(tmp_path, duckdb):
    f = tmp_path / "gaps.csv"
    f.write_text("lot,press,press date\n" + "".join(f"L{i},P{i % 3},{'2026-11-01' if i % 9 == 0 else '2026-11-02' if i % 9 == 1 else ''}\n" for i in range(90)))
    t = data.table(f, tmp_path / "home")
    seen = layout.read(t, lambda sql: duck.query(sql, t.files))
    assert seen.dates == {} and seen.unit is None and seen.units == 90


def test_settings_with_a_unit_are_steps(tmp_path, duckdb):
    f = tmp_path / "a.csv"
    f.write_text("supply,nm\n" + "".join(f"{(3.3, 5, 12)[i % 3]} V,{i * 1.7:.1f}\n" for i in range(90)))
    t = data.table(f, tmp_path / "home")
    assert layout.read(t, lambda sql: duck.query(sql, t.files)).coded == ["supply"] and t.columns["supply"].says() == "number, 3.3 to 12 V"
