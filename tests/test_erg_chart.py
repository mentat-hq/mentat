"""Charts as text (src/mentat/erg/chart.py), on made-up tablets: P3 presses them 6 N softer, and hardness falls with the blend time."""
import json
import random
import sys

import pytest

from mentat import cli
from mentat.erg import chart, data, duck, stats

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


@pytest.fixture
def ask(tmp_path_factory, duckdb, monkeypatch):
    home = tmp_path_factory.getbasetemp() / "tablets"
    f = home / "tablets.csv"
    monkeypatch.setattr(data, "folder", lambda: home / "copies")
    if not f.exists():
        home.mkdir()
        r = random.Random(4)
        rows = ["batch,press,blender,day,hardness_N,weight_mg,blend_min,shift"]
        for d in range(30):
            for p in ("P1", "P2", "P3", "P4"):
                for i in range(3):
                    blend = r.uniform(8, 15)
                    rows.append(f"B{d:02}{p}{i},{p},{r.choice('XYZ')},2026-11-{d + 1:02},{110 + d * .1 - 6 * (p == 'P3') + r.gauss(0, 3) - blend:.1f},{r.gauss(250, 2):.1f},{blend:.1f},{'night' if i else 'day'}")
        rows.append("late,P9,X,2026-11-30,90,250,,night")
        f.write_text("\n".join(rows) + "\n")
    return lambda **d: chart.answer(f, d or None).text()


def test_without_a_description_it_lists_the_columns(ask):
    said = ask()
    assert said.startswith("tablets.csv: 361 rows, 8 columns\n  batch: text, about 357 different\n  press: category: P1, P2, P3, P4, P9\n")


def test_the_group_that_stands_apart_is_the_headline(ask):
    said = ask(chart="compare", y="hardness_N", group="press")
    assert said.startswith("P3 runs 5.32 or more below every other press in hardness_N") and "(p < 0.001*)" in said.split("\n")[0]
    assert "| P3 | 90 |" in said and "| B |" in said and "Welch's ANOVA: p < 0.001 is below 0.05, so this is significant*." in said
    assert "each p already allows for all 6 pairs" in said and "Only one reading, too few to test: P9." in said


def test_shared_days_are_compared_day_by_day(ask):
    said = ask(chart="compare", y="hardness_N", group="press", x="day")  # P9 with its one reading doesn't stand in the way
    assert said.startswith("P3 runs 5.32 or more below every other press in hardness_N within the same day (")
    assert "ANOVA within each day: p < 0.001" in said and "within each of the 30 values of day they share" in said
    said = ask(chart="compare", y="hardness_N", group="press", x="batch", where=[["press", "!=", "P9"], ["batch", "in", [f"B0{d}P{p}{i}" for d in range(3) for p in (1, 3) for i in range(3)]]])
    assert "don't share values of batch, so all readings were compared at once" in said


def test_no_difference_is_said_without_a_star(ask):
    said = ask(chart="compare", y="weight_mg", group="blender")
    assert said.startswith("The groups of blender can't be told apart in weight_mg (p = ") and "*" not in said and "| A |" not in said
    assert "That doesn't prove that they are the same." in said


def test_one_group_left(ask):
    assert ask(chart="compare", y="hardness_N", group="press", where=[["press", "=", "P1"]]).startswith("There is nothing to compare: only P1 is left.")


def test_scatter(ask):
    said = ask(chart="scatter", x="blend_min", y="hardness_N")
    assert said.startswith("hardness_N falls by ") and "p < 0.001 is below 0.05, so this is significant*." in said and "That doesn't show that blend_min causes it." in said
    said = ask(chart="scatter", x="day", y="weight_mg")
    assert said.startswith("weight_mg shows no clear trend over day.") and "p =" not in said and "*" not in said
    assert ask(chart="scatter", x="day", y="hardness_N").startswith("hardness_N on average per day: up 0.")
    said = ask(chart="scatter", x="blend_min", y="hardness_N", group="press")
    assert "P1 falls by" in said and "P4 falls by" in said and "It allows for all 4 groups" in said


def test_histogram_bar_and_line(ask):
    said = ask(chart="histogram", y="blend_min")
    assert said.startswith("Half of the blend_min values lie between ") and "Rows without a value of blend_min: 1." in said
    assert ask(chart="bar", x="press").startswith("Rows: highest 90 (P1), lowest 1 (P9).")
    said = ask(chart="line", x="day", y="hardness_N", per="week", group="shift")
    assert "| day, week from | mean of hardness_N, day | night |" in said and "| 2026-11-02 |" in said
    said = ask(chart="line", x="day", y="hardness_N")
    assert "20 of 30 are listed, evenly spread." in said and "| 2026-11-30 |" in said


def test_an_agent_reads_what_to_fix(ask, capsys):
    with pytest.raises(duck.DataError, match="Did you mean hardness_N?"):
        ask(chart="histogram", y="hardnes_N")
    f = str(data.folder().parent / "tablets.csv")
    assert cli.main(["chart", f, '{"chart":']) == 2 and "isn't valid JSON" in capsys.readouterr().err
    assert cli.main(["chart", f, json.dumps({"chart": "bar", "x": "press"})]) == 0 and "| P1 | 90 |" in capsys.readouterr().out
    assert cli.main(["chart", f]) == 0 and "Next: mentat chart " in capsys.readouterr().out


@pytest.mark.parametrize("x, want", [(0, "0"), (6.0718, "6.072"), (1234567.8, "1,234,568"), (0.00012346, "0.0001235"), (-250.0, "-250"), (1.5e-12, "1.5e-12"), (99.96, "99.96")])
def test_numbers(x, want):
    assert chart.num(x) == want


def test_columns_named_like_ours_and_empty_groups(tmp_path, duckdb):
    f = tmp_path / "odd.csv"
    f.write_text("x,y,g,n,v\n" + "".join(f"7,{i % 5},{'' if i % 4 == 0 else 'a|b' if i % 2 else 'c'},{i},{'' if i % 7 == 0 else i % 3 + 1}\n" for i in range(84)))
    ask = lambda **d: chart.answer(f, d, tmp_path / "home").text()  # noqa: E731
    assert ask(chart="scatter", x="x", y="v").startswith("There are too few different values to say whether v moves with x.")
    assert "| (empty) | 21 |" in ask(chart="scatter", x="n", y="y", group="g") and "| a/b | 42 | " in ask(chart="histogram", y="y", group="g")
    said = ask(chart="bar", x="g", y="v")
    assert "| 36 |" in said
    assert "(empty)" not in ask(chart="compare", y="v", group="g")


def test_no_split_is_claimed_where_there_is_none():
    r = random.Random(5)
    chain = stats.welch({f"T{i}": (30, i * 1.5 + r.gauss(0, 0.1), 9.0) for i in range(8)})  # each overlaps with the next
    assert chain.p < 0.001 and chain.split() == []
    alone = stats.welch({f"T{i}": (30, i * 10.0, 9.0) for i in range(5)})  # each stands alone, so none is news
    assert alone.split() == []


def test_small_groups_carry_no_claim():
    d = {"y": "hardness", "group": "tool"}

    def told(**groups):
        test = stats.welch(groups)
        test.counts = {g: n for g, (n, _, _) in groups.items()}
        return chart.news(d, test)
    few = told(A=(30, 10, 1), B=(30, 10.3, 1), C=(30, 20, 1), E=(30, 20.2, 1), D=(3, 16, 1e-4), F=(3, 14.5, 1.5))
    assert few == "C and E run 9.7 or more above the rest in hardness (groups with under 5 readings left out)"  # D and F differ from the other side, not from each other
    assert told(A=(50, 10, 0.01), B=(50, 11, 0.01), C=(5, 12, 400)) == "B runs 1 above A in hardness"  # the highest isn't clear
    assert told(A=(30, 10, 1), B=(3, 10.1, 1), C=(3, 20, 1)).endswith(" in hardness (some have under 5 readings)")


def test_both_ends_are_named():
    def news(groups):
        return chart.news({"y": "hardness", "group": "tool"}, stats.welch(groups))
    middle = {f"M{i}": (40, 50 + i * 0.2, 4.0) for i in range(6)}
    assert news(middle | {"H": (40, 90, 4.0), "L1": (40, 30, 4.0), "L2": (40, 31, 4.0)}) == "H runs 39 or more above every other tool in hardness, L1 and L2 run 19 or more below"
    loose = middle | {"H": (40, 90, 4.0), "M9": (6, 49, 60.0), "L": (40, 45, 4.0)}  # M9 is too uncertain to be clear of L
    assert news(loose) == "H runs 39 or more above every other tool in hardness, L is clearly below most others"
