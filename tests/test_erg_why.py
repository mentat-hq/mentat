"""The sentences that answer "why is this going bad?" (src/mentat/erg/why.py), on made-up tablets."""
import random
import sys

import pytest

from mentat.erg import chart, duck

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


@pytest.fixture
def why(tmp_path, duckdb):
    def ask(row, n=240, **d):
        r = random.Random(2)
        rows = [{"batch": f"B{i:04}", **row(i, r)} for i in range(n)]
        f = tmp_path / "t.csv"
        f.write_text("\n".join([",".join(rows[0]), *(",".join(str(round(v, 3) if isinstance(v, float) else v) for v in c.values()) for c in rows)]) + "\n")
        return chart.answer(f, {"chart": "why", **d}, tmp_path / "home")
    return ask


def tablets(i, r, bad=2.0, line=0.0):
    press, coater, blend = r.choice("1234"), r.choice(["C1", "C2"]), round(r.uniform(5, 15), 1)
    return {"press": f"P{press}", "coater": coater, "blend": blend, "hardness": 100 + r.gauss(0, 1) - bad * (press == "3") - line * blend}


def test_the_bad_press_is_the_first_sentence(why):
    said = why(tablets, y="hardness").text()
    assert said.startswith("hardness runs ") and " lower with press P3 than with the others close by in the file (p < 0.01*)." in said.split("\n")[0]
    assert "so this is significant*. It counts all 3 columns searched" in said and "| press | P3 |" in said


def test_of_two_tools_the_lower_one_is_named(why):
    def row(i, r):
        press = "P1" if r.random() < 0.3 else "P2"
        return {"press": press, "coater": r.choice(["C1", "C2"]), "hardness": 100 + r.gauss(0, 1) + 2 * (press == "P1")}
    assert "lower with press P2 than with P1 (p < 0.01*)" in why(row, y="hardness").head


def test_a_number_and_nothing(why):
    said = why(lambda i, r: tablets(i, r, 0, 0.4), y="hardness").text()
    assert said.startswith("hardness falls by 0.") and "for each 1 more of blend (r = -0." in said and "That doesn't show that blend causes it." in said
    said = why(lambda i, r: tablets(i, r, 0), y="hardness")
    assert said.head.startswith("No step, tool or number stands out behind hardness. The strongest was ") and "above 0.05" in said.head and "*" not in said.text().replace("---", "")
    assert "would have been found from a difference of about" in said.text()


def test_what_only_goes_along_is_said_so(why):
    def row(i, r):
        coater = r.choice(["C1", "C2", "C3"])
        return {"coater": coater, "rack": "R1" if r.random() < (0.75 if coater == "C2" else 0.15) else r.choice(["R2", "R3"]), "oven": coater.replace("C", "O"), "hardness": 100 + r.gauss(0, 1) - 2.5 * (coater == "C2"), "hardness_kg": ""}
    said = why(row, y="hardness").text()
    assert "go together almost everywhere, so nobody can tell from this file which of them it is" in said.split("\n")[0]
    assert "rack stands out too, but only because it goes with" in said


def test_what_is_asked_or_missing(why):
    assert why(lambda i, r: {"press": f"P{i % 3}", "a": r.gauss(0, 1), "b": r.gauss(0, 1)}).head == "Ask the user: which measurement do you mean? a, b."
    assert "lower with press P3" in why(lambda i, r: {k: v for k, v in tablets(i, r).items() if k != "blend"}).head
    assert "too few different values of" in why(tablets, n=30, y="hardness").head or "too few rows" in why(tablets, n=30, y="hardness").head
    with pytest.raises(duck.DataError, match='"why" has no "group"'):
        why(tablets, y="hardness", group="press")


def test_nothing_to_search_is_not_called_too_few_rows(why):
    assert why(lambda i, r: {"hardness": r.gauss(0, 1)}, y="hardness").head == "The file has no step, tool or number besides hardness that could be searched for a cause."
    said = why(lambda i, r: {"press": r.choice(["P1", "P2"]), "hardness": 5}, y="hardness")
    assert said.head == "hardness is the same everywhere." and not said.table


def test_a_column_it_picks_itself_brings_its_note(why):
    row = lambda i, r: {"press": f"P{r.choice('123')}", "hardness": "broken" if i == 7 else r.gauss(100, 1)}
    notes = [[line for line in why(row, **d).text().split("\n") if line.startswith("Note: hardness")] for d in ({}, {"y": "hardness"})]
    assert notes[0] and notes[0] == notes[1]


def test_whose_date_it_is_gets_asked(why):
    row = lambda i, r: {"tool step1": r.choice(["T1", "T2"]), "tool step2": r.choice(["U1", "U2"]), "meas 1": r.gauss(0, 1), "meas 2": r.gauss(0, 1),
                        "date 1": (day := f"2026-0{1 + i // 28 % 9}-{1 + i % 28:02}"), "date 2": day}
    assert 'Then add "dates": "step", "measurement" or "neither".' in why(row, y="meas 1").text()
    assert "Ask the user" not in why(row, y="meas 1", dates="measurement").text()


def test_wild_readings_are_told_as_they_are(why):
    def row(i, r, of=("C1", "C2"), rate=0.12):
        coater = r.choice(["C1", "C2", "C3"])
        return {"coater": coater, "press": r.choice(["P1", "P2"]), "hardness": 100 + r.gauss(0, 1) + 60 * (coater in of and r.random() < rate)}
    said = why(row, y="hardness").text()
    assert "far off with coater C3" not in said and "with coater C3, more than its share" not in said
    said = why(lambda i, r: row(i, r, ["C1"], 0.3), y="hardness").text()
    assert ("values far off with coater C1 than with the others" in said or "are with coater C1, more than its share" in said) and "no tool has clearly more" not in said


def test_one_wild_reading_does_not_turn_a_line_around(why):
    said = why(lambda i, r: {"press": r.choice(["P1", "P2"]), "temp": (temp := round(r.gauss(200, 4), 1)), "hardness": 50 + 0.5 * temp + r.gauss(0, 1) - 5000 * (i == 77)}, y="hardness")
    assert said.head.startswith("hardness rises by 0.")


def test_a_number_that_drifts_with_it(why):
    level = [200.0]

    def row(i, r):
        level[0] += r.gauss(0, 1)
        return {"press": r.choice(["P1", "P2"]), "temp": round(level[0], 2), "hardness": 2 * level[0] + r.gauss(0, 1)}
    assert "for each 1 more of temp" in why(row, y="hardness").head


def test_filters_and_mixed_tables(why):
    row = lambda i, r: {"coater": (c := r.choice(["C1", "C2", "C3"])), "press": r.choice(["P1", "P2"]), "hardness": 100 + r.gauss(0, 1) - 2 * (c == "C2")}
    assert "lower with coater C2 than with C1" in why(row, n=400, y="hardness", where=[["coater", "in", ["C1", "C2"]]]).head
    assert "| coater" not in (part := why(row, n=400, y="hardness", where=[["coater", "=", "C2"]]).text()) and part.startswith("This covers only the rows with coater = C2. ")
    tall = lambda i, r: {"parameter": (p := ("thickness", "leakage")[i % 2]), "press": r.choice(["P1", "P2"]), "value": r.gauss(500, 5) if p == "thickness" else r.gauss(0.1, 0.01)}
    with pytest.raises(duck.DataError, match="can't share a chart"):
        why(tall)


def dated(i, r, slides=0.0, **some):
    day = f"2026-{3 + i // 56:02}-{1 + i % 56 // 2:02}"
    row = tablets(i, r, **some)
    return {"pressed": day, **row, "hardness": row["hardness"] - slides * max(0, i - 120)}


def test_the_chart_shows_the_tool_that_the_first_sentence_names(why):
    found = why(dated, y="hardness", where=[["coater", "in", ["C1", "C2"]]])
    d, said = found.shows
    assert d == {"chart": "compare", "y": "hardness", "group": "press", "x": "pressed", "where": [["coater", "in", ["C1", "C2"]]]}
    assert "lower with press P3" in found.head and said.head.startswith("P3 runs ") and "below every other press in hardness within the same " in said.head
    assert why(tablets, y="hardness").shows[0] == {"chart": "compare", "y": "hardness", "group": "press"}  # no dates


def test_a_number_gets_its_scatter_and_a_slide_its_line(why):
    assert why(lambda i, r: tablets(i, r, 0, 0.4), y="hardness").shows[0] == {"chart": "scatter", "x": "blend", "y": "hardness"}
    assert why(lambda i, r: dated(i, r, slides=0.05, bad=0), y="hardness").shows[0] == {"chart": "line", "x": "pressed", "y": "hardness", "per": "week"}
    assert why(lambda i, r: dated(i, r, bad=0), y="hardness").shows is None  # nothing was found, so there is nothing to show


def test_a_chart_that_says_something_else_is_left_out(why, monkeypatch):
    compare = chart.KINDS["compare"]
    monkeypatch.setitem(chart.KINDS, "compare", lambda d, table, ask: compare(d | {"where": [["press", "!=", "P3"]]}, table, ask))
    found = why(dated, y="hardness")
    assert "lower with press P3" in found.head and found.shows is None


@pytest.mark.parametrize("some, filtered", [(30, False), (80, False), (60, True)])
@pytest.mark.parametrize("seed", range(2))
def test_a_measurement_of_few_rows_gives_what_those_rows_give_as_a_file(tmp_path, duckdb, some, filtered, seed):
    """640 wafers once, and some of them at four sites more: in the whole file wafers hardly repeat, so each site passed for a wafer of its own."""
    r, head = random.Random(seed), ["wafer", "tool", "kind", "thickness", "doping"]
    rows = [[f"W{i}", f"T{r.randrange(4)}", "a", f"{r.gauss(400, 5):.3f}", f"{r.gauss(0, 1):.3f}" if filtered else ""] for i in range(640)]
    mine = []
    for i in sorted(r.sample(range(640), some)):
        tool, level = f"T{r.randrange(4)}", r.gauss(50, 1)
        mine += [[f"W{i}", tool, "b", "", f"{level + r.gauss(0, 0.2):.3f}"] for _ in range(4)]
    said = []
    for name, lines in (("wide", rows + mine), ("alone", mine)):
        (tmp_path / f"{name}.csv").write_text("\n".join(map(",".join, [head, *lines])) + "\n")
        said.append(chart.answer(tmp_path / f"{name}.csv", {"chart": "why", "y": "doping"} | ({"where": [["kind", "=", "b"]]} if filtered else {}), tmp_path / "home"))
    wide, alone = said
    assert (wide.head, wide.count, wide.rows, wide.more) == (alone.head, alone.count, alone.rows, alone.more)
    assert "too few different values of wafer" in wide.head if some == 30 else wide.count == f"{some} values of wafer"


@pytest.mark.parametrize("seed", range(2))
def test_a_run_number_of_its_own_on_each_reading_does_not_hide_the_wafer(tmp_path, duckdb, seed):
    """Found by Fable: a run has five thickness readings but one of doping, so four doping readings of a wafer passed for independent."""
    r, run, head = random.Random(seed), 0, "run,wafer,tool,thickness,doping"
    rows, mine = [], []
    for i in range(300):
        run, tool = run + 1, r.randrange(4)
        rows += [f"{run},W{i},T{tool},{r.gauss(400, 5):.3f}," for _ in range(5)]
    for i in range(100):
        tool, level = r.randrange(4), r.gauss(50, 1)
        mine += [f"{run + 4 * i + site},W{i},T{tool},,{level + r.gauss(0, 0.2):.3f}" for site in range(1, 5)]
    if seed:
        rows[0] += "50.1"  # one reading elsewhere changes nothing
        mine.append(rows.pop(0))
    said = []
    for name, lines in (("wide", rows + mine), ("alone", mine)):
        (tmp_path / f"{name}.csv").write_text("\n".join([head, *lines]) + "\n")
        said.append(chart.answer(tmp_path / f"{name}.csv", {"chart": "why", "y": "doping"}, tmp_path / "home"))
    wide, alone = said
    assert (wide.head, wide.count, wide.rows, wide.more) == (alone.head, alone.count, alone.rows, alone.more) and wide.count == "100 values of wafer"


def test_a_measurement_of_few_whole_lots_is_not_searched_by_wafer(tmp_path, duckdb):
    """Found by Fable: the tools are the lot's, so 90 wafers of 15 lots are no 90 pieces of evidence."""
    r, lines = random.Random(1), ["lot,wafer_id,etch,cvd,thickness,rs"]
    for i in range(100):
        etch, cvd, level = r.randrange(3), r.randrange(3), r.gauss(50, 1)
        lines += [f"L{i},L{i}-{w},E{etch},C{cvd},{r.gauss(400, 5):.2f},{f'{level + r.gauss(0, 0.3):.3f}' if i < 15 else ''}" for w in range(6) for _ in range(5)]
    (tmp_path / "t.csv").write_text("\n".join(lines) + "\n")
    assert "too few different values of lot" in chart.answer(tmp_path / "t.csv", {"chart": "why", "y": "rs"}, tmp_path / "home").head


def test_tools_on_other_rows_than_the_measurement_are_still_found(tmp_path, duckdb):
    """One row per step, and the measurement only on the last: the batch brings them together."""
    r, lines = random.Random(1), ["batch,press,coater,hardness"]
    for i in range(200):
        press = f"P{r.randint(1, 4)}"
        lines += [f"B{i},{press},,", f"B{i},,C{r.randint(1, 3)},", f"B{i},,,{r.gauss(100, 1) - 2 * (press == 'P3'):.3f}"]
    (tmp_path / "t.csv").write_text("\n".join(lines) + "\n")
    assert "lower with press P3" in chart.answer(tmp_path / "t.csv", {"chart": "why", "y": "hardness"}, tmp_path / "home").head


def test_a_sensor_or_a_lot_of_several_chambers_is_no_unit_for_some_of_the_rows(tmp_path, duckdb):
    """Both found by Fable: a whole-number pressure, which stays the same while the recipe does, and the wafers of one chamber."""
    r = random.Random(4)
    runs = ["mode,recipe,pressure_mbar,visc"]
    for i in range(1200):
        recipe = r.randrange(8)
        mbar = 100 * recipe + 500 + r.randint(-4, 4)
        runs.append(f"{'run' if i % 2 else 'hold'},R{recipe},{mbar},{f'{50 - 0.01 * mbar + r.gauss(0, 0.5):.3f}' if i % 2 else ''}")
    (tmp_path / "runs.csv").write_text("\n".join(runs) + "\n")
    lots = ["lot,etcher,chamber,rf_power,depth"]
    for i in range(600):
        power = round(r.uniform(90, 110), 1)
        lots.append(f"L{i // 12},E{i // 12 % 3},{'ABC'[i % 3]},{power},{200 + 0.3 * power + r.gauss(0, 1):.3f}")
    (tmp_path / "lots.csv").write_text("\n".join(lots) + "\n")
    found = chart.answer(tmp_path / "runs.csv", {"chart": "why", "y": "visc"}, tmp_path / "home")
    assert found.count == "600 rows" and "pressure_mbar" in found.head
    found = chart.answer(tmp_path / "lots.csv", {"chart": "why", "y": "depth", "where": [["chamber", "=", "A"]]}, tmp_path / "home")
    assert found.count == "200 rows" and "rf_power" in found.head


def test_a_long_table_counts_the_sites_of_a_wafer_once(tmp_path, duckdb):
    """Each parameter has a gauge and a tool of its own, so in the whole file a wafer isn't one thing."""
    r, lines = random.Random(5), ["wafer,tool,parameter,value"]
    for i in range(200):
        for parameter, tools, sites in (("thickness", "AB", 3), ("doping", "CDE", 4 if i < 70 else 0)):
            tool, level = r.choice(tools), r.gauss(50, 1)
            lines += [f"W{i},{tool},{parameter},{level + r.gauss(0, 0.2):.3f}" for _ in range(sites)]
    (tmp_path / "t.csv").write_text("\n".join(lines) + "\n")
    assert chart.answer(tmp_path / "t.csv", {"chart": "why", "y": "value", "where": [["parameter", "=", "doping"]]}, tmp_path / "home").count == "70 values of wafer"
