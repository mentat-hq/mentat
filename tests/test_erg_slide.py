"""Everything slides together (src/mentat/erg/slide.py), said by the answer to "why". How often it is wrong: bench/erg/slide_check.py."""
import random
import sys

import pytest

from mentat.erg import chart, slide

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


@pytest.fixture
def slides(tmp_path, duckdb):
    """What is said about a slide in a file of `n` batches, two a day from January 1st on. `row` gives the columns, with hardness before noise."""
    def ask(row, n=300, dates=True, said=" to the end", gaps=0.0, **d):
        r, lines = random.Random(3), []
        for i in range(n):
            cells = {"press": f"P{r.randint(1, 4)}", **row(i, r)}
            cells["hardness"] = round(cells["hardness"] + r.gauss(100, 1), 3)
            lines.append(cells | ({"test_date": f"2026-{1 + i // 56:02}-{1 + i // 2 % 28:02}"} if dates and r.random() >= gaps else {"test_date": ""} if dates else {}))
        f = tmp_path / "t.csv"
        f.write_text("\n".join([",".join(lines[0]), *(",".join(map(str, c.values())) for c in lines)]) + "\n")
        return " ".join(line for line in chart.answer(f, {"chart": "why", "y": "hardness", **d}, tmp_path / "home").more if said in line)
    return ask


def late(i, start=150, n=300):
    return max(0, i - start) / (n - start)


def test_a_slide_on_all_presses_is_told_with_its_size_and_day(slides):
    said = slides(lambda i, r: {"hardness": -3 * late(i)})
    assert said.startswith("hardness falls over time: by about ") and "from around 2026-0" in said and 2.5 < float(said.split()[6]) < 3.5
    assert "on all 4 tools that ran before and after, so no single tool explains it. This file doesn't show why." in said


def test_a_slide_does_not_clear_the_press_that_stands_out(slides):
    def row(i, r):
        press = r.choice(["P1", "P2", "P3", "P4"])
        return {"press": press, "hardness": -3 * late(i) - 2.5 * (press == "P2")}
    said = slides(row)
    assert said.startswith("Apart from that, hardness also falls over time: by about ") and "no single tool" not in said
    assert "on all 4 tools that ran before and after. This file doesn't show why. That is a separate finding: hardness is still lower with press P2 than with the others." in said


def test_the_second_finding_names_the_same_as_the_first(slides):
    coater = lambda i, r: (lambda c: {"coater": f"C{c}", "hardness": -3 * late(i) - 2.5 * (c == 2)})(1 if r.random() < 0.4 else 2)
    assert "separate finding: hardness is still lower with coater C2 than with C1." in slides(coater)
    oven = lambda i, r: (lambda x: {"oven": round(x, 2), "hardness": -3 * late(i) - 1.5 * (x - 60)})(r.gauss(60, 1))
    assert "separate finding: hardness still moves with oven." in slides(oven)


def test_it_rises_and_the_file_has_no_date(slides):
    said = slides(lambda i, r: {"hardness": 3 * late(i)}, dates=False)
    assert "hardness rises along the file: by about" in said and "from around place 1" in said


def test_wandering_jumps_and_one_bad_tool_are_no_slide(slides):
    assert not slides(lambda i, r: {"hardness": 0})
    assert not slides(lambda i, r: {"hardness": -3 * (i >= 150)})
    assert not slides(lambda i, r: {"hardness": -3 * late(i)}, n=slide.LEAST - 20)

    def one(i, r):  # P1 alone slides, and makes most of the batches
        press = r.choice(["P1", "P1", "P1", "P1", "P1", "P2"])
        return {"press": press, "hardness": -4 * late(i) * (press == "P1")}
    assert not slides(one)


def test_what_ran_only_then_cannot_be_ruled_out(slides):
    said = slides(lambda i, r: {"powder": "lot A" if i < 150 else "lot B", "hardness": -3 * late(i)})
    assert "powder changed over the same time, so this file can't tell whether that is the reason." in said and "no single tool" not in said


def test_a_number_that_moves_along_is_worth_a_look(slides):
    said = slides(lambda i, r: {"oven": round(60 + 5 * late(i) + r.gauss(0, 0.5), 2), "blend": round(r.uniform(5, 15), 1), "hardness": -3 * late(i)})
    assert "oven moved over the same time, which is worth a look but proves nothing." in said and "blend" not in said


def test_wild_readings_change_little(slides):
    said = slides(lambda i, r: {"hardness": -3 * late(i) + 60 * (r.random() < 0.03)})
    assert "hardness falls over time" in said


def test_lots_used_one_after_another_are_no_slide_of_the_tools(slides):
    said = slides(lambda i, r: {"powder": f"lot {'ABCDEF'[i // 50]}", "hardness": -0.6 * (i // 50)})
    assert not said or "powder changed over the same time" in said and "no single tool" not in said


def test_the_press_that_stays_as_it_was_is_named(slides):
    def row(i, r):
        press = r.choice(["P1", "P2", "P3", "P4"])
        return {"press": press, "hardness": -3 * late(i, 90) * (press != "P1")}
    said = slides(row)
    assert not said or "clearly on 3 of the 4 tools that ran before and after, not clearly on press P1" in said


def test_what_the_search_found_is_taken_off_first(slides):
    def row(i, r):
        oven = 60 + 5 * late(i) + r.gauss(0, 1.5)
        return {"oven": round(oven, 3), "hardness": -0.6 * (oven - 60)}
    assert not slides(row)
    said = slides(lambda i, r: (lambda c: {"coater": f"C{c}", "hardness": -3 * late(i) - 2 * (c == 2)})(r.randint(1, 3)))
    assert said.startswith("Apart from that, hardness also falls over time") and "on all 7 tools" in said


def test_a_filter_on_the_only_step_leaves_no_tool_to_speak_of(slides):
    said = slides(lambda i, r: {"blend": round(r.uniform(5, 15), 1), "hardness": -3 * late(i)}, n=1000, where=[["press", "=", "P1"]])
    assert "to the end. This file doesn't show why." in said


def test_some_dates_are_missing(slides):
    said = slides(lambda i, r: {"hardness": -3 * late(i)}, gaps=0.05)
    assert "from around 2026-0" in said
