"""What counts as one point (src/mentat/erg/points.py): wafers of one lot, or readings by one operator, are no evidence of their own."""
import random
import sys

import pytest

from mentat.erg import chart, columns, data, duck, points


@pytest.mark.parametrize("name, holds, level", [("lot_id", True, True), ("LOTID", True, True), ("WaferNo", True, True), ("operators", True, True), ("api_batch", False, False), ("day", False, True), ("shift", False, False)])
def test_names_that_hold_readings_together(name, holds, level):
    assert (points.holds(name), points.level(name)) == (holds, level)


@pytest.fixture
def find(tmp_path, duckdb):
    def one(head, rows, **d):
        f = tmp_path / "t.csv"
        f.write_text("\n".join([head, *(",".join(map(str, r)) for r in rows)]) + "\n")
        about = {c: columns.Column("category", False, len({r[i] for r in rows}), 0, "", "", None) for i, c in enumerate(head.split(",")[:-1])}
        source = f"read_csv({duck.file(f)}, types={{'y': 'DOUBLE'}})"
        return points.find({"y": "y", "group": "tool", **d}, about, len(rows), lambda h: f"(SELECT CAST(tool AS VARCHAR) g, y, {duck.name(d['x']) if d.get('x') else 0} x, {h} h FROM {source})",
                           lambda sql: duck.query(sql, [f]))
    return one


def made(*, operator, lot, per=4):
    r = random.Random(3)
    level = {}
    return [(t, operator(t, k), lot(t, k), round(level.setdefault((t, k), r.gauss(20, 2)) + r.gauss(0, .3), 2)) for t in "AB" for k in range(8) for _ in range(per)]


@pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
def test_what_counts_once(find):
    head = "tool,operator,lot,y"
    own = find(head, made(operator=lambda t, k: f"O{k % 2}", lot=lambda t, k: f"{t}{k}"))
    assert (own.by, own.within) == (["lot"], "operator")  # both operators ran lots of their own on both tools
    lone = find(head, made(operator=lambda t, k: f"O{k % 2}" if t == "A" else "O9", lot=lambda t, k: f"{t}{k}"))
    assert (lone.by, lone.within) == (["lot"], "") and "the operator alone" in lone.first
    assert find(head, made(operator=lambda t, k: t, lot=lambda t, k: t)).alone
    assert find(head, made(operator=lambda t, k: "O1", lot=lambda t, k: f"{t}{k}"), unit="reading").by == []


@pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
@pytest.mark.parametrize("sparse", ["doping", "tool"])
@pytest.mark.parametrize("seed", range(3))
def test_columns_filled_on_few_rows_give_what_those_rows_give_as_a_file(tmp_path, duckdb, sparse, seed):
    """640 wafers once and 16 of them at four sites more: with the whole file's number of wafers, those 64 readings passed for 64 wafers."""
    r = random.Random(seed)
    head, rows, mine = ["wafer", "tool", "site", "thickness", "doping"], [], []
    for i in range(640):
        rows.append([f"W{i}", f"T{i % 2}", "1", f"{r.gauss(400, 5):.3f}", f"{r.gauss(50, 1):.3f}"])
        rows[-1][head.index(sparse)] = ""
    for i in range(0, 640, 40):
        i, level = i + i // 40 % 4, r.gauss(50, 1)
        mine += [[f"W{i}", f"T{i % 2}", str(site), "", f"{level + r.gauss(0, 0.2):.3f}"] for site in range(1, 5)]
    for name, some in (("wide", rows + mine), ("alone", mine)):
        (tmp_path / f"{name}.csv").write_text("\n".join(map(",".join, [head, *some])) + "\n")
    what = {"chart": "compare", "y": "doping", "group": "tool"} | ({"x": "site"} if seed else {})
    wide, alone = (chart.answer(data.table(tmp_path / f"{name}.csv"), what) for name in ("wide", "alone"))
    assert ("64 readings count as 16 points" in " ".join(wide.said)) and wide.test.p == pytest.approx(alone.test.p)


@pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
def test_many_columns_that_sound_like_holders_dont_hide_the_lot(tmp_path, duckdb):
    """Found by Fable: only twelve are asked about, and decimals named sample_1 to sample_12 took all places."""
    r = random.Random(1)
    rows = []
    for i in range(100):
        level = r.gauss(50, 1)
        rows += [[*(f"{r.gauss(5, 1):.4f}" for _ in range(12)), f"L{i}", f"T{i % 2}", f"{level + r.gauss(0, 0.2):.3f}" if i < 20 else ""] for _ in range(10)]
    (tmp_path / "t.csv").write_text("\n".join(map(",".join, [[*(f"sample_{i}" for i in range(1, 13)), "lot", "tool", "doping"], *rows])) + "\n")
    found = chart.answer(data.table(tmp_path / "t.csv"), {"chart": "compare", "y": "doping", "group": "tool"})
    assert "200 readings count as 20 points" in " ".join(found.said)


@pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
@pytest.mark.parametrize("seed", range(3))
def test_rows_without_x_dont_hide_that_the_others_repeat(tmp_path, duckdb, seed):
    """200 wafers once without a recipe, 100 twice with one: only these are compared, and their 200 readings are 100 wafers."""
    r, head = random.Random(seed), "wafer,tool,recipe,doping"
    once = [f"W{i},T{i % 2},,{r.gauss(50, 1):.3f}" for i in range(200)]
    twice = [f"W{i},T{i % 2},R{i // 2 % 4},{level + r.gauss(0, 0.2):.3f}" for i in range(200, 300) for level in [r.gauss(50, 1)] for _ in range(2)]
    for name, lines in (("all", once + twice), ("some", twice)):
        (tmp_path / f"{name}.csv").write_text("\n".join([head, *lines]) + "\n")
    every, some = (chart.answer(data.table(tmp_path / f"{name}.csv"), {"chart": "compare", "y": "doping", "group": "tool", "x": "recipe"}) for name in ("all", "some"))
    assert "400 readings count as 300 points" in " ".join(every.said) and "within the same recipe" in every.text()
    assert every.test.p == pytest.approx(some.test.p)


@pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
@pytest.mark.parametrize("seed", range(2))
def test_values_of_x_that_one_group_has_to_itself_dont_hide_that_the_others_repeat(tmp_path, duckdb, seed):
    """200 wafers once on a recipe that only their tool runs, 100 twice on shared ones: only these are compared."""
    r, head = random.Random(seed), "wafer,tool,recipe,doping"
    once = [f"W{i},T{i % 2},OWN{i % 2},{r.gauss(50, 1):.3f}" for i in range(200)]
    twice = [f"W{i},T{i % 2},R{i // 2 % 4},{level + r.gauss(0, 0.2):.3f}" for i in range(200, 300) for level in [r.gauss(50, 1)] for _ in range(2)]
    for name, lines in (("all", once + twice), ("some", twice)):
        (tmp_path / f"{name}.csv").write_text("\n".join([head, *lines]) + "\n")
    every, some = (chart.answer(data.table(tmp_path / f"{name}.csv"), {"chart": "compare", "y": "doping", "group": "tool", "x": "recipe"}) for name in ("all", "some"))
    assert "400 readings count as 300 points" in " ".join(every.said) and "within the same recipe" in every.text()
    assert every.test.p == pytest.approx(some.test.p)


@pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
def test_lots_that_go_on_over_the_shared_days_arent_hidden_by_those_of_other_days(tmp_path, duckdb):
    """One lot on two days is no two lots, also beside many that stand once on days that only their tool ran."""
    r = random.Random(3)
    lines = [f"L{i},T{i % 2},2026-0{1 + i % 2}-{1 + i // 2 % 20:02},{r.gauss(50, 1):.3f}" for i in range(200)]
    lines += [f"L{i},T{i % 2},2026-03-{day + i // 2 % 20:02},{level + r.gauss(0, 0.2):.3f}" for i in range(200, 300) for level in [r.gauss(50, 1)] for day in (1, 2)]
    (tmp_path / "t.csv").write_text("\n".join(["lot,tool,day,doping", *lines]) + "\n")
    found = chart.answer(data.table(tmp_path / "t.csv"), {"chart": "compare", "y": "doping", "group": "tool", "x": "day"})
    assert found.count == "400 readings, 300 points" and "its mean over them was compared" in " ".join(found.said)


@pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
def test_a_comparison_that_falls_back_to_all_rows_keeps_what_repeats(tmp_path, duckdb):
    """Found by Fable: center and edge of a wafer are no two wafers, also beside wafers without a site; two lots that were reworked don't stand for all others."""
    r, head = random.Random(2), "lot,tool,x,doping"

    def said(once, twice):
        lines = [f"L{i},T{i % 2},,{r.gauss(50, 1):.3f}" for i in range(once)]
        lines += [f"L{i},T{i % 2},{x},{level + r.gauss(0, 0.2):.3f}" for i, *xs in twice for level in [r.gauss(50, 1)] for x in xs]
        (tmp_path / "t.csv").write_text("\n".join([head, *lines]) + "\n")
        found = chart.answer(data.table(tmp_path / "t.csv"), {"chart": "compare", "y": "doping", "group": "tool", "x": "x"})
        return found.count, " ".join(found.said), found.test
    count, text, _ = said(200, [(i, "center", "edge") for i in range(200, 300)])
    assert count == "400 readings, 300 points" and "its mean over them was compared" in text
    count, text, _ = said(200, [(i, f"R{i % 2}", *[f"R{i % 2}"] * 3) for i in range(200, 260)])
    assert count == "440 readings, 260 points" and "don't share values" in text
    for own in (False, True):  # the tools share only a third of the readings, or no recipe at all
        count, text, _ = said(400, [(i, *[f"R{i % 2 if own else i // 2 % 2}"] * 10) for i in range(400, 420)])
        assert count == "600 readings, 420 points" and "compared at once" in text
    count, _, test = said(396, [(i, "yes", "yes") for i in (396, 397)])
    assert count == "400 readings" and test


def test_only_as_many_values_more_as_rows_are_left_out():
    """A serial number of its own on every row isn't asked about because of one empty cell: that would take long on millions of rows."""
    about = {"serial": columns.Column("text", False, 1000, 0, "", "", None), "tool": columns.Column("category", False, 2, 0, "", "", None), "y": columns.Column("number", False, 900, 1, "", "", None)}
    assert points.find({"y": "y", "group": "tool"}, about, 1000, lambda h: h, lambda sql: pytest.fail("asked")) == points.Points()
