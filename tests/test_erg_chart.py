"""Charts as text (src/mentat/erg/chart.py), on made-up tablets: P3 presses them 6 N softer, and hardness falls with the blend time."""
import json
import random
import re
import sys

import pytest

from mentat import cli
from mentat.erg import chart, data, duck, spec, stats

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
    assert said.startswith("P3 runs 5.32 or more below P1, P2 and P4 in hardness_N") and "(P9 left out, p < 0.001*)" in said.split("\n")[0]
    assert "| P3 | 90 |" in said and "| B |" in said and "Welch's ANOVA: p < 0.001 is below 0.05, so this is significant*." in said
    assert "each p already allows for all 6 pairs" in said and "Only one reading, too few to test: P9." in said


def test_shared_days_are_compared_day_by_day(ask):
    said = ask(chart="compare", y="hardness_N", group="press", x="day")  # P9 with its one reading doesn't stand in the way
    assert said.startswith("P3 runs 5.32 or more below P1, P2 and P4 in hardness_N within the same day (P9 left out, ")
    assert "ANOVA within each day: p < 0.001" in said and "within each of the 30 values of day they share" in said
    said = ask(chart="compare", y="hardness_N", group="press", x="batch", where=[["press", "!=", "P9"], ["batch", "in", [f"B0{d}P{p}{i}" for d in range(3) for p in (1, 3) for i in range(3)]]])
    assert "No batch is shared by the groups" in said


def test_no_difference_is_said_without_a_star(ask):
    said = ask(chart="compare", y="weight_mg", group="blender")
    assert said.startswith("The groups of blender can't be told apart in weight_mg (p = ") and "*" not in said and "| A |" not in said
    assert "That doesn't prove that they are the same: with this data a gap has to be about " in said


def test_one_group_left(ask):
    assert ask(chart="compare", y="hardness_N", group="press", where=[["press", "=", "P1"]]).startswith("This covers only the rows with press = P1. There is nothing to compare: only P1 is left.")


def test_scatter(ask):
    said = ask(chart="scatter", x="blend_min", y="hardness_N")
    assert said.startswith("hardness_N falls by ") and "p < 0.001 is below 0.05, so this is significant*." in said and "That doesn't show that blend_min causes it." in said
    said = ask(chart="scatter", x="day", y="weight_mg")
    assert said.startswith("weight_mg shows no clear trend over day.") and "p =" not in said and "*" not in said
    assert ask(chart="scatter", x="day", y="hardness_N").startswith("hardness_N on average per day: up 0.")
    said = ask(chart="scatter", x="blend_min", y="hardness_N", group="press")
    assert "P1 falls by" in said and "P4 falls by" in said and "It allows for all 4 groups" in said


def test_weeks_as_numbers(tmp_path, duckdb):
    f = tmp_path / "a.csv"
    f.write_text("week,nm\n" + "".join(f"{w},{100 + w + i}\n" for w in range(1, 54) for i in range(3)))

    def ask(**d):
        return chart.answer(f, d, tmp_path / "home").text()
    said = ask(chart="scatter", x="week", y="nm")
    assert said.startswith("nm on average per 1 week: up 1.") and "No p here: neighbours in time" in said and "p <" not in said
    assert "| 1 | 102 |" in ask(chart="line", x="week", y="nm") and "| 53 | 53 |" not in ask(chart="compare", y="nm", group="week")


def test_histogram_bar_and_line(ask):
    said = ask(chart="histogram", y="blend_min")
    assert said.startswith("Half of the blend_min values lie between ") and "Rows without a value of blend_min: 1." in said
    assert ask(chart="bar", x="press").startswith("Rows: highest 90 (P1), lowest 1 (P9).")
    said = ask(chart="line", x="day", y="hardness_N", per="week", group="shift")
    assert "| day, week from | mean of hardness_N, day | night |" in said and "| 2026-11-02 |" in said
    said = ask(chart="line", x="day", y="hardness_N")
    assert "20 of 30 are listed, evenly spread." in said and "| 2026-11-30 |" in said


def test_the_command(ask, capsys):
    f = str(data.folder().parent / "tablets.csv")
    ask()  # makes the file
    assert cli.main(["chart", f, '{"chart":']) == 2 and "isn't valid JSON" in capsys.readouterr().err
    assert cli.main(["chart", f, json.dumps({"chart": "bar", "x": "press"})]) == 0 and "| P1 | 90 |" in capsys.readouterr().out
    assert cli.main(["chart", f]) == 0 and "Next: mentat chart " in (said := capsys.readouterr().out) and spec.PAGE in said
    assert cli.main(["chart", f + "x"]) == 2 and "tablets.csvx" in capsys.readouterr().err


def test_an_agent_reads_what_to_fix(ask):
    with pytest.raises(duck.DataError, match="Did you mean hardness_N?"):
        ask(chart="histogram", y="hardnes_N")
    f = data.folder().parent / "tablets.csv"
    with pytest.raises(duck.DataError, match="isn't valid JSON"):
        chart.answer(f, '{"chart":')
    assert "| P1 | 90 |" in chart.answer(f, json.dumps({"chart": "bar", "x": "press"})).text()
    assert chart.answer(f, {"ask": "Which press?"}).text() == "Ask the user: Which press?"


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


@pytest.fixture
def of(tmp_path, duckdb, monkeypatch):
    def one(rows, **d):
        f = tmp_path / "made.csv"
        f.write_text("\n".join(rows) + "\n")
        return chart.answer(f, {"chart": "compare", "y": "y", "group": "tool"} | d, tmp_path / "home")
    return one


def _lots(per=4, size=12, spread=1.5):
    r, rows = random.Random(5), ["tool,lot,wafer,y"]
    for t in "ABC":
        for k in range(per):
            level = r.gauss(20, spread)
            rows += [f"{t},{t}{k},{i},{level + r.gauss(0, 1):.3f}" for i in range(size)]
    return rows


def test_readings_of_one_lot_count_once(of):
    rows = _lots()
    found, each = of(rows), of(rows, unit="reading")
    assert each.test.p < 0.001 and each.count == "144 readings"
    means = {t: [] for t in "ABC"}
    for t in "ABC":
        for k in range(4):
            means[t].append(sum(float(x.split(",")[3]) for x in rows if f",{t}{k}," in x) / 12)
    assert found.test.p == pytest.approx(stats.pooled({t: (4, sum(m) / 4, sum((v - sum(m) / 4) ** 2 for v in m) / 3) for t, m in means.items()}).p, rel=1e-6) and found.test.p > 0.05
    assert found.count == "144 readings, 12 points" and "144 readings count as 12 points: one mean per lot and tool" in found.text()
    assert of(rows, unit=["lot", "wafer"]).count == "144 readings"


def test_one_lot_per_tool_is_no_comparison(of):
    said = of(_lots(per=1))
    assert said.test is None and said.head == "Each tool has only one lot, so nobody can tell whether the tool or the lot makes a difference in y."
    assert of(_lots(per=1), unit="reading").test


def test_a_material_lot_is_named_but_not_used(of):
    rows = [r.replace("lot", "api_batch") for r in _lots(per=8)]
    found = of(rows)
    assert found.count == "288 readings" and '"unit": "api_batch" counts each api_batch once.' in found.text()


def test_wafer_numbers_that_come_back_in_every_lot_need_the_lot(of):
    r, rows = random.Random(1), ["tool,material_lot,wafer,y"]
    for t, k, w in ((t, k, w) for t in "ABC" for k in range(5) for w in range(1, 6)):
        level = r.gauss(20, 1.5)
        rows += [f"{t},{t}{k},{w},{level + r.gauss(0, .5):.2f}" for _ in range(5)]
    assert "one mean per material_lot, wafer and tool" in of(rows).text()


def test_readings_missing_part_of_the_unit_count_one_by_one(of):
    r = random.Random(1)
    full = [(t, f"{t}{k}", w, f"{20 + r.gauss(0, 0.5):.2f}") for t in "AB" for k in range(5) for w in range(1, 5) for _ in range(4)]
    half = [(t, f"{t}9", "", f"{20 + (t == 'B') * 2 + r.gauss(0, 0.5):.2f}") for t in "AB" for _ in range(20)]
    found = of(_made("tool,material_lot,wafer,y", full + half))
    assert found.count == "200 readings, 80 points" and "40 without material_lot or wafer count one by one." in found.text()
    plain = of(_made("tool,material_lot,wafer,y", full))
    assert plain.count == "160 readings, 40 points" and "count one by one" not in plain.text()


def test_an_operator_who_measures_all_lots_does_not_hide_them(of):
    rows = [f"{r},{'operator' if not i else f'O{i % 3}'}" for i, r in enumerate(_lots(per=6))]
    assert "one mean per lot and tool" in of(rows).text()


def test_minutes_are_compared_day_by_day(of):
    r = random.Random(3)
    rows = ["tool,at,y", *(f"T{r.randrange(4)},2026-03-{r.randrange(1, 15):02} {r.randrange(24):02}:{r.randrange(60):02},{r.gauss(20, 1):.2f}" for _ in range(300)), "T1,2026-03-20 10:00,21", "T2,2026-03-21 10:00,21", "T1,2026-03-04 10:00,", ",2026-03-04 10:00,20"]
    said = of(rows, x="at").text()
    used = int(re.search(r"within each of the \d+ days they share, with (\d+) of 302 readings", said)[1])
    assert used == 300 and "Rows without y left out: 1." in said and "Rows without tool left out: 1." in said
    assert "weeks they share" in of(rows, x="at", per="week").text()
    apart = of([rows[0], *(f"T{i % 2},2026-0{1 + 3 * (i % 2)}-{i % 20 + 1:02} 10:00,{i % 7}" for i in range(60))], x="at").text()
    assert "The groups don't share values of at, so all readings were compared at once: if all of them drift" in apart


def test_shifts_keep_their_readings_and_lead_when_the_gaps_change(of):
    r = random.Random(2)
    cells = [(t, s, r.gauss(20 + (t == "A") * (s == "day") * 4 - (t == "A") * (s == "night") * 4, 1)) for t in "ABC" for s in ("day", "night") for _ in range(8)]
    found = of(["tool,shift,y", *(f"{t},{s},{y}" for t, s, y in cells)], x="shift")
    assert found.head.startswith("The gaps in y between the groups of tool change with shift, on average none stands out (p = ") and found.test.df == (2, 42)
    found = of(["tool,day,y", *(f"{t},{s},{y}" for t, s, y in cells)], x="day")  # a day has a level of its own: one mean each
    assert found.test.df == (2, 2)


def _made(head, rows):
    return [head, *(",".join(map(str, r)) for r in rows)]


def test_the_outermost_holder_counts(of):
    r, rows = random.Random(4), []
    for t, b in ((t, b) for t in "ABC" for b in range(4)):
        batch = r.gauss(20, 1)
        for k in range(3):
            lot = batch + r.gauss(0, 1)
            rows += [(t, f"{t}{b}", f"{t}{b}{k}", f"O{i % 3}", round(lot + r.gauss(0, .5), 2)) for i in range(9)]
    assert "one mean per batch and tool" in of(_made("tool,batch,LOTID,operator,y", rows)).text()
    assert "one mean per LOTID and tool" in of(_made("tool,b,LOTID,o,y", rows)).text()


def test_a_wafer_measured_at_center_and_edge_is_one_point(of):
    r, rows = random.Random(4), []
    for t, w in ((t, w) for t in "ABC" for w in range(6)):
        level = r.gauss(20, 1)
        rows += [(t, f"{t}{w}", z, round(level + (z == "edge") + r.gauss(0, .3), 2)) for z in ("center", "edge") for _ in range(5)]
    found = of(_made("tool,wafer,zone,y", rows), x="zone")
    assert found.test.df[0] == 2 and found.test.df[1] <= 15 and "What counts as one point has several values of zone" in found.text()


def test_lots_as_x_that_ran_on_one_tool_each(of):
    rows = _lots()
    found = of(rows, x="lot")
    assert found.test.p == pytest.approx(of(rows).test.p) and "No lot is shared by the groups" in found.text() and found.count == "144 readings, 12 points"


def test_columns_that_say_no_more_than_the_group(of):
    r = random.Random(4)
    wafers = [(f"W{w}", f"L{w // 3}", round(20 + r.gauss(0, 1), 2)) for w in range(9) for _ in range(12)]
    assert of(_made("wafer_id,lot,y", wafers), group="wafer_id").count == "108 readings"
    people = [(o, f"n{o}", round(20 + r.gauss(0, 1), 2)) for o in range(4) for _ in range(12)]
    assert of(_made("operator_id,operator_name,y", people), group="operator_id").test


def test_samples_measured_on_every_tool_are_compared_within_each(of):
    r = random.Random(4)
    rows = [(t, f"S{s}", round(20 + 5 * s + (t == "B") + r.gauss(0, .3), 2)) for t in "AB" for s in range(6) for _ in range(3)] + [("A", "", 30), ("B", "", 31)]
    found = of(_made("tool,sample,y", rows))
    assert found.test.p < 0.01 and "within the same sample" in found.head and "36 of 38 readings" in found.text() and 'add "unit": "sample".' in found.text()
    assert of(_made("tool,sample,y", rows), unit="sample").test.p > 0.5


def test_batches_numbered_from_one_in_every_group_are_no_batches(of):
    r = random.Random(4)
    rows = [(p, o, b, round(20 + (o == 4) + r.gauss(0, 1), 2)) for p in "WXYZ" for o in range(1, 5) for b in range(1, 4) for _ in range(4)]
    rows = [(*row[:3], i % 4 + 1, row[3]) for i, row in enumerate(rows)]
    found = of(_made("plant,operator,batch,shift,y", rows), group="operator", x="plant")
    assert found.count == "192 readings" and found.test.df == (3, 176) and "within each of the 4 values of plant" in found.text()


    rows = [(o, p, b, round(level + r.gauss(0, .5), 2)) for o in range(1, 5) for p in "WXY" for b in range(1, 4) for level in [r.gauss(20, 1)] for _ in range(4)]
    found = of(_made("operator,plant,batch,y", rows), group="operator", x="plant")
    assert found.count == "144 readings, 36 points" and "one mean per plant, batch and operator" in found.text()
    assert "within the same batch" in of(_made("operator,plant,batch,y", rows), group="operator").head


def test_most_readings_without_an_operator(of):
    r = random.Random(4)
    rows = [(t, f"O{i % 5}" if i % 5 < 2 else "", round(20 + r.gauss(0, 1), 2)) for t in "ABC" for i in range(50)]
    assert "all readings were compared" not in of(_made("tool,operator,y", rows)).text()


def test_a_setting_called_time_is_no_day(of):
    r = random.Random(4)
    rows = [(m, t, round(20 + (m == 1) * (t - 150) / 25 + r.gauss(0, .5), 2)) for m in (1, 2) for t in (100, 150, 200) for _ in range(5)]
    assert of(_made("tool,sinter_time,y", rows), x="sinter_time").head.startswith("The gaps in y between the groups of tool change with sinter_time")


def test_a_tool_with_one_batch_does_not_stop_the_others(of):
    rows = [(t, f"B{b}", 10 * b + 3 * (t == "B") + i / 5) for t in "AB" for b in range(1, 10) for i in range(2)] + [("C", "B1", 11), ("C", "B1", 11.2)]
    said = of(["tool,batch,y", *(",".join(map(str, r)) for r in rows)], x="batch").text()
    assert said.startswith("B runs 3 above A in y within the same batch") and "left out of the test: C." in said


def test_one_value_per_lot_copied_to_every_wafer(of):
    rows = [(t, f"L{t}{i}", f"C{t}{i}{j}", f"M{t}{i}", 10 + 3 * i + 4.5 * (t == "B")) for t in "AB" for i in range(3) for j in range(3) for _ in range(2)]
    said = of(["tool,lot,cassette,api_batch,y", *(",".join(map(str, r)) for r in rows)]).text()
    assert "one mean per lot and tool" in said and "p = 0.14" in said
    assert "it explains 100% of the spread" in of(["tool,api_batch,y", *(f"{r[0]},{r[3]},{r[4]}" for r in rows)]).text()


def test_operators_too_few_to_compare_leave_it_to_their_lots(of):
    rows = [(t, "O2" if t == "B" and i > 2 else "O1", f"L{t}{i}", 10 + 20 * (t == "B") + i / 5 + j / 10) for t in "AB" for i in range(6) for j in range(2)]
    said = of(["tool,operator,lot,y", *(",".join(map(str, r)) for r in rows)]).text()
    assert said.startswith("B runs 20 above A") and "one mean per lot and tool" in said and "No tool" not in said and "operator alone" in said


def _crews(operators=2, habit=0.0, gap=5.0, one=False, few=4):
    """Every operator works on both tools and has 4 lots on each, on tool B `few`."""
    r = random.Random(8)
    return [(t, f"O{o}", f"L{t}{o}{k}", round(20 + 3 * o + habit * (o == 1) * (t == "B") + gap * (t == "B") + (k - 1.5) + r.gauss(0, .2), 2))
            for t in "AB" for o in range(operators) for k in range(few if t == "B" else 4) for _ in range(1 if one else 4)]


@pytest.mark.parametrize("one", [False, True])
def test_lots_of_the_same_operators_count_once_each(of, one):
    said = of(_made("tool,operator,lot,y", _crews(one=one))).text()
    assert said.startswith("B runs ") and "within the same operator" in said and "p < 0.001*" in said and f"so every {'reading' if one else 'point'} counts" in said
    assert ("one mean per lot and tool" in said) != one


def test_gaps_that_change_with_the_operator_or_uneven_lots_leave_one_mean_per_operator(of):
    said = of(_made("tool,operator,lot,y", _crews(habit=2.0))).text()
    assert "each operator counts once. If every operator works the same in each tool: B runs" in said and "can't be told apart" in said
    assert "aren't the same at every operator" in of(_made("tool,operator,lot,y", _crews(habit=9.0))).text()
    assert "far fewer points" in of(_made("tool,operator,lot,y", [(*r[:3], r[3]) for r in _crews(few=1)] + _crews(few=1))).text()
    numbered = [(t, o[1:].replace("0", "2"), lot, y) for t, o, lot, y in _crews()]
    assert "operator 1 may be someone else" in of(_made("tool,operator,lot,y", numbered)).text()


def test_a_tool_with_one_operator_is_compared_by_its_lots_with_a_word_on_it(of):
    rows = [(t, o, f"L{t}{k}", 10 + 15 * (t == "C") + k / 5 + i / 10) for t, who in (("A", "PQ"), ("B", "R"), ("C", "S")) for k in range(6) for o in who[k % len(who)] for i in range(2)]
    said = of(_made("tool,operator,lot,y", rows)).text()
    assert said.startswith("C runs 15 or more above") and "Only one tool had more than one operator, so a difference can come from the operator alone." in said


def test_with_the_operator_as_x_the_lots_still_count_once(of):
    for gap in (5, 0):
        r, rows = random.Random(4), []
        for t, o, k in ((t, o, k) for t in "AB" for o in ("Ann", "Bo") for k in range(5)):
            level = r.gauss(20 + gap * (t == "B") + (o == "Bo"), 1.5)
            rows += [(t, o, f"L{t}{o}{k}", k + 1, w, round(level + r.gauss(0, .5), 2)) for w in range(8)]
        head = "tool,operator,lot,number,wafer,y"
        said, plain = of(_made(head, rows), x="operator"), of(_made(head, rows))
        assert said.test.df == plain.test.df == (1, 16) and said.test.p == pytest.approx(plain.test.p) and (said.test.p < 0.001) == (gap > 0)
        assert "aren't the same at every operator" not in said.text() and "one mean per lot and tool" in said.text()
        again = of(_made("tool,operator,lot,y", [(t, o, n, y) for t, o, _, n, _, y in rows]), x="operator")  # lots 1 to 5 of every operator
        assert again.test.p == pytest.approx(said.test.p) and "one mean per operator, lot and tool" in again.text()


def test_a_tool_that_only_one_operator_ran_is_compared_too(of):
    def rows(tools, habit=0):
        r = random.Random(6)
        return _made("tool,operator,lot,y", [(t, o, f"L{t}{k}", round(level + r.gauss(0, .3), 2)) for t in tools for k in range(6) for o in ["Cy" if t == "C" else ("Ann", "Bo", "Di")[k % 3]]
                                             for level in [r.gauss(20 + 6 * (t == "C") + habit * (o == "Bo"), 1)] for _ in range(3)])
    said = of(rows("ABC")).text()
    assert said.startswith("C runs ") and "p < 0.001" in said.split("\n")[0] and "Not every tool had more than one operator, so a difference can come from the operator alone." in said
    said = of(rows("ABC", habit=5)).text()  # operators matter: C can't be told from Cy
    assert "(C left out" in said.split("\n")[0] and '"unit": "lot" also tests each tool that had only one operator' in said


def test_a_tool_that_ran_on_one_day_does_not_stop_the_others(of):
    r = random.Random(3)
    rows = [(t, f"2026-03-{d:02} {h}", round(20 + 4 * d + 6 * (t == "C") + r.gauss(0, 1), 2)) for t in "ABC" for d in range(1, 11) for h in ("08:15", "14:15")]
    said = of(_made("tool,at,y", rows + [("D", f"2026-03-01 {h}:20", 24 + h / 9) for h in (7, 9, 12, 16)]), x="at").text()
    assert said.startswith("C runs ") and "Too few times of at, so left out of the test: D." in said and "within each of the" in said
    said = of(_made("tool,at,y", [(t, f"2026-03-01 {7 + i}:{k + 1}0", i + k / 9 + (t == "B")) for k, t in enumerate("AB") for i in range(2)]), x="at", per="month").text()
    assert "Only 4 of 4" not in said


def test_bars_stand_in_the_order_of_their_words(of):
    days = ["Mon", "Tue", "Wed", "Thu", "Fri"]
    rows = _made("tool,weekday,y", [(t, day, 5 - i + k / 9) for t in "AB" for i, day in enumerate(days) for k in range(3)])
    assert [r[0] for r in of(rows, chart="bar", x="weekday", group=None).table[1:]] == days


def test_the_headline_names_what_was_left_out(of):
    rows = [(t, b, i, 50 + 10 * (t == "C") + b + i / 5) for t in "ABC" for b in range(6) for i in range(2)] + [("D", 1, i, 75 + i / 5) for i in range(5)]
    assert of(_made("tool,batch,n,y", rows), x="batch").head.startswith("C runs 10 or more above A and B in y within the same batch (D left out, p")
    days = [(t, f"2026-01-0{b + 1}", f"L{t}{b}", 50 + 10 * (t == "C") + b + i / 5 + (t == "A") * b % 2 / 9) for t in "ABC" for b in range(5) for i in range(2)] + [("D", f"2026-01-0{b + 1}", "LD", 75 + b + i / 5) for b in range(5) for i in range(2)]
    said = of(_made("tool,day,lot,y", days), x="day").text()
    assert "(D left out, p" in said.split("\n")[0] and "Only one lot, too few to test: D." in said


def test_a_lot_that_runs_for_days_is_no_new_lot_each_day(of):
    r = random.Random(1)
    level = {f"{t}{k}": r.gauss(20, 1) for t in "AB" for k in range(2)}
    rows = _made("tool,lot,day,y", [(lot[0], lot, f"2026-03-{int(lot[1]) * 10 + day + 1:02}", round(at + r.gauss(0, .3), 3)) for lot, at in level.items() for day in range(10) for _ in range(5)])
    said = of(rows, x="day")
    assert said.test.p == pytest.approx(of(rows).test.p) and said.test.p > 0.05 and "200 readings count as 4 points" in said.text() and "has several times of day" in said.text()
    short = _made("tool,lot,at,y", [(t, f"{t}{d}", f"2026-03-{d + 1:02} {h:02}:00", round(d + 3 * (t == "B") + r.gauss(0, .3), 3)) for t in "AB" for d in range(12) for h in (8, 9, 10)])
    said = of(short, x="at")  # lots of three hours: not by hour, but by day
    assert said.head.startswith("B runs ") and "within each of the 12 days" in said.text()


def test_numbers_no_float_can_square_are_named_with_the_way_out(tmp_path, duckdb):
    f = tmp_path / "huge.parquet"
    duck.query(f"COPY (SELECT 'P' || (i % 2) tool, i + .5 x, CASE i WHEN 7 THEN 1e308 WHEN 9 THEN -1e200 ELSE i % 5 + .5 END y FROM range(40) t(i)) TO {duck.text(f)} (FORMAT parquet)", write=f)
    for d in ({"chart": "compare", "group": "tool"}, {"chart": "scatter", "x": "x"}, {"chart": "histogram"}):
        with pytest.raises(duck.DataError, match=r'y goes from -1e\+200 to 1e\+308, .*\["y", "<", 1e\+60\], \["y", ">", -1e\+60\]') as said:
            chart.answer(f, d | {"y": "y"}, tmp_path / "home")
        where = json.loads(f"[{str(said.value).split(': ')[-1].rstrip('.')}]")
        assert chart.answer(f, d | {"y": "y", "where": where}, tmp_path / "home").table
        for part in ([["y", "!=", 3]], where[:1], where[1:]):  # a filter that leaves them in doesn't help
            with pytest.raises(duck.DataError, match="far from 0"):
                chart.answer(f, d | {"y": "y", "where": part}, tmp_path / "home")


def test_groups_of_two_readings_hide_no_difference(of):
    r = random.Random(1)
    rows = [(t, round(10 + 1.5 * (t == "B") + r.gauss(0, 2), 2)) for t in "AB" for _ in range(40)]
    small = [(f"Z{i}", 10.75) for i in range(5) for _ in range(2)]
    alone, beside = of(_made("tool,y", rows)), of(_made("tool,y", rows + small))
    assert beside.test.p == pytest.approx(alone.test.p) and beside.test.p < 0.05 and beside.head.startswith("B runs ") and "(5 groups left out, " in beside.head
    assert "Under 5 readings, too few to test beside the others: Z0, Z1, Z2, Z3 and Z4." in beside.text() and "| Z0 | 2 | 10.75 |" in beside.text()
    assert of(_made("tool,y", rows + [("Z", 10 + i) for i in range(3)])).test.p == pytest.approx(alone.test.p)
    assert of(_made("tool,y", [(t, i + k) for k, (t, n) in enumerate([("A", 5), ("B", 6), ("C", 4)]) for i in range(n)])).out == []
    assert of(_made("tool,y", small + [("Y", 12), ("Y", 12.5)])).test  # with nothing better they are compared


def test_operators_who_work_every_day_are_still_compared_within_each(of):
    r = random.Random(2)
    who = [r.gauss(0, 1) for _ in range(4)]
    rows = _made("tool,operator,day,y", [(t, f"O{o}", f"2026-03-{day + 1:02}", round(20 + who[o] + .5 * (t == "B") + r.gauss(0, .5), 3)) for t in "AB" for o in range(4) for day in range(20)])
    said = of(rows, x="day")
    assert said.head.startswith("B runs ") and "within the same operator" in said.head and said.test.p == pytest.approx(of(rows).test.p) and "has several times of day" in said.text()


def test_two_months_do_not_stand_for_thirty_lots(of):
    r = random.Random(2)
    rows = [(t, f"{t}{k}", f"2026-{3 + (2 * k + n) // 30:02}-{(2 * k + n) % 30 + 1:02}", round(level + r.gauss(0, .3), 3)) for t in "ABC" for k in range(30) for level in [r.gauss(20 + (t == "C"), 1)] for n in (0, 0, 1, 1)]
    said = of(_made("tool,lot,at,y", rows), x="at")
    assert said.head.startswith("C runs ") and said.count.endswith("90 points") and "within" not in said.test.test


def test_the_rows_kept_in_one_line():
    told = spec.told([["day", "<", "2026-02-01"], ["a\nb", "in", list(range(9))], ["ok", "=", True], ["name", "!=", "x" * 90]])
    assert told == f"day < 2026-02-01 and a b = 0 or 1 or 2 or 3 or 4 or 5 or 3 more and ok = true and name != {'x' * 60}"
