"""What a chart's picture shows (src/mentat/erg/plot.py) and how a terminal paints it (draw.py): every mark at the place its number has, never
wider than the window, and painted from plain JSON alone."""
import argparse
import json
import random
import re
import shlex
import sys

import pytest

from mentat import cli
from mentat.erg import chart, data, demo, draw, duck, plot, tool
from mentat.menu import wide

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
CODE = re.compile(r"\033\[([0-9;]*)m([^\033]*)\033\[0m")


@pytest.fixture
def drawn(tmp_path, duckdb, monkeypatch):
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "copies")

    def draw_it(head, rows, color=True, width=80, **d):
        f = tmp_path / "w.csv"
        f.write_text("\n".join([head, *(",".join(map(str, r)) for r in rows)]) + "\n")
        found = chart.answer(f, d, picture=True)
        assert "failed" not in found.plot and chart.answer(f, d).text() == found.text()
        said = json.dumps(found.plot, allow_nan=False)
        assert len(said) < 50_000
        picture = draw.paint(json.loads(said), width, color)
        draw_it.found = found
        for one in (width, 47, 40):  # narrower ones too
            lines = CODE.sub(r"\2", draw.paint(found.plot, one, color)).split("\n")
            assert max(map(wide, lines)) <= one and "\033" not in "".join(lines) and "couldn't be drawn" not in lines[0]
        return picture.split("\n")
    return draw_it


def plain(lines):
    return [CODE.sub(r"\2", line) for line in lines]


BOX = {"chart": "compare", "y": "v", "group": "tool"}


def test_a_box_stands_where_its_numbers_are(drawn):
    r = random.Random(1)
    rows = [(t, f"{m + d:.2f}") for t, m in (("A", 20), ("B", 20), ("C", 80)) for d in [*range(-10, 11), *(r.gauss(0, 5) for _ in range(20))]]
    lines = drawn("tool,v", rows, **BOX)
    text = plain(lines)
    at = {ln[0]: ln for ln in text[1:6:2]}
    axis, words = text[6], text[7]
    of = lambda v: axis.index("┴", words.index(str(v)) - 1)
    assert text[0] == "v by tool" and abs(at["A"].index("┃") - of(20)) <= 1 and abs(at["C"].index("┃") - of(80)) <= 1
    assert at["C"].index("├") < at["C"].index("█") < at["C"].index("┃") < at["C"].rindex("█") < at["C"].index("┤")
    assert all(f"\033[{draw.APART}m" in ln if ln.startswith("C") else f"\033[{draw.APART}m" not in ln for ln in lines[1:6:2])


def test_wild_readings_few_readings_and_many_groups(drawn):
    r = random.Random(2)
    rows = [(f"T{i % 2}", f"{r.gauss(10, 1):.3f}") for i in range(200)] + [("T1", 900), ("NEW", 11), ("NEW", 12)]
    text = plain(drawn("tool,v", rows, **BOX))
    assert text[-2:] == ["< or >: 1 further out, the farthest 900", "under 5 readings: a dot for each"]
    assert next(ln for ln in text if ln.startswith("T1")).endswith(">") and next(ln for ln in text if ln.startswith("NEW")).count("·") == 2
    many = plain(drawn("tool,v", [(f"a-long-machine-name-{i % 30}", f"{r.gauss(10, 1):.3f}") for i in range(600)], **BOX))
    assert "10 groups in the middle aren't drawn" in many and len(many) == 1 + 20 + 1 + 2 and len({ln.split(" ")[0] for ln in many[1:11]}) == 10
    assert "┃" in plain(drawn("tool,v", [(f"T{i % 2}", 5) for i in range(20)], **BOX))[1]


def test_names_from_the_file_cannot_color_or_move_the_terminal(drawn):
    text = drawn("tool,v", [(f"\033[31mT{i % 2}", i % 7) for i in range(40)], **BOX, where=[["v", ">", 1]])
    assert text[0] == "v by tool, v > 1"


def test_without_colors(drawn):
    assert "\033" not in "".join(drawn("tool,v", [(f"T{i % 2}", i % 7) for i in range(40)], color=False, **BOX))


def test_only_a_terminal_gets_the_picture(tmp_path, duckdb, monkeypatch, capsys):
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "copies")
    f, got = tmp_path / "w.csv", []
    f.write_text("tool,v\n" + "".join(f"T{i % 2},{i % 7}\n" for i in range(40)))
    say = lambda picture: tool.reply(f, dict(BOX), None, lambda: False, print, True, picture)
    text = say(None)
    assert say(lambda *a: got.append(a)) == text and len(got) == 1 and text.startswith(got[0][0]) and got[0][1]["kind"] == "compare"
    monkeypatch.setitem(plot.KINDS, "compare", lambda *a: 1 / 0)  # a picture that fails doesn't cost the answer
    assert say(lambda *a: got.append(a)) == text and draw.paint(got[1][1], color=False) == "This chart couldn't be drawn (ZeroDivisionError)."
    monkeypatch.undo(), monkeypatch.setattr(data, "folder", lambda: tmp_path / "copies")
    monkeypatch.setitem(draw.PAINTERS, "compare", lambda *a: [][0])  # nor does one that can't be painted
    assert draw.paint(got[0][1], color=False) == "This chart couldn't be drawn (IndexError)."
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
    assert cli.cmd_chart(argparse.Namespace(file=str(f), what=json.dumps(BOX), demo=False)) == 0
    out = capsys.readouterr().out
    assert "couldn't be drawn (IndexError)" in out and got[0][0] in out


def test_every_kind_of_chart_is_drawn_or_says_why_not():
    """The rule for charts: one kind, one plot, and every place that shows charts paints it. The page's painters join here once it has them."""
    assert set(plot.KINDS) | {"wafer"} == set(draw.PAINTERS) and not set(draw.PAINTERS) & set(draw.NO_PICTURE)
    assert set(chart.KINDS) | {"wafer"} == set(draw.PAINTERS) | set(draw.NO_PICTURE) and all(draw.NO_PICTURE.values())


def test_the_numbers_of_a_box_are_those_of_the_table(drawn):
    r = random.Random(5)
    drawn("tool,v", [(f"T{i % 3}", f"{r.gauss(10 + i % 3, 1):.3f}") for i in range(300)], **BOX)
    table = {r[0]: r for r in drawn.found.table[1:]}
    for b in drawn.found.plot["boxes"]:
        _, n, _, median, middle, *_ = table[b["name"]]
        low, q1, mid, q3, high = b["box"]
        assert n == str(b["n"]) and median == chart.num(mid) and middle == f"{chart.num(q1)} to {chart.num(q3)}" and low <= q1 <= mid <= q3 <= high


def test_a_histogram_counts_every_reading_and_stands_on_its_numbers(drawn):
    text = plain(drawn("v", [(v,) for v in range(12) for _ in range(5 if v != 4 else 10)], chart="histogram", y="v"))
    top, axis, words = text[1], text[9], text[10]
    each = top.count("█")
    assert each and top.index("█") == text[8].index("█") + 4 * each and all(ln.count("█") == 12 * each for ln in text[5:9]) and text[11] == "highest: 10 of 65"
    assert top.index("█") <= words.index(" 4") + 1 < top.index("█") + each and axis[words.index(" 4") + 1] == "┴"
    groups = plain(drawn("g,v", [(f"G{i % 8}", i % 23) for i in range(400)], chart="histogram", y="v", group="g"))
    assert sum(ln.startswith("G") for ln in groups) == 6 and groups[-1] == "the 2 smaller groups aren't drawn"


def test_bars_are_as_long_as_their_numbers(drawn):
    text = plain(drawn("tool,v", [("A", 100), ("B", 50), ("C", -50)], chart="bar", x="tool", y="v"))
    a, b, c = (sum({"█": 2, "▌": 1, "▐": 1}.get(ch, 0) for ch in ln) for ln in text[1::2])  # an empty row between them
    assert text[0] == "mean of v by tool" and abs(a - 2 * b) <= 2 and abs(b - c) <= 2 and text[1].endswith(" 100") and text[5].index("█") < text[1].index("█")
    many = plain(drawn("lot,v", [(f"L{i:02}", i) for i in range(40)], chart="bar", x="lot", y="v"))
    assert len(many) == 22 and "20 in the middle aren't drawn" in many


def test_a_line_rises_where_its_numbers_do(drawn):
    rows = [(f"2026-11-{d:02}", t, d if t == "A" else 30 - d) for d in range(1, 31) for t in "AB"]
    lines = drawn("day,tool,v", rows, chart="line", x="day", y="v", group="tool")
    text = plain(lines)
    up, down = ([(x, y) for (x, y), c in _colors(lines).items() if c == code] for code in draw.SERIES[:2])
    assert min(up)[1] > max(up)[1] and min(down)[1] < max(down)[1]
    assert "2026-11-01" in text[-2] and "2026-11-30" in text[-2] and text[-1].split() == ["██", "A", "██", "B"]
    assert plain(drawn("day,tool,v", rows, color=False, chart="line", x="day", y="v", group="tool"))[0].endswith("NO_COLOR turns them off")
    one = plain(drawn("day,v", [("2026-11-01", 5)], chart="line", x="day", y="v"))
    assert len(one) == draw.HIGH + 3 and one[-1].split() == ["2026-11-01", "00:00"]


def squares(lines, wide=29):
    """The color of each square of a picture, from the top left."""
    out = {}
    for i, line in enumerate(lines[1:]):
        x = 0
        for code, piece, bare in re.findall(r"\033\[([0-9;]*)m([^\033]*)\033\[0m|([^\033])", line):
            for ch in piece or bare:
                top, low = (code.split(";") + [""])[:2]
                if ch == "█" or ch == "▀":
                    out[x, 2 * i] = top
                if ch in "█▄" or low:
                    out[x, 2 * i + 1] = str(int(low) - 10) if low else top
                x += 1
            if x >= wide:
                break
    return out


def _colors(lines):
    """The squares right of the scale, by column and row."""
    return squares([lines[0], *(re.sub(r"^.*?\033\[90m[┤│]\033\[0m", "", ln) for ln in lines[1:1 + draw.HIGH])], 80)


def test_a_scatter_holds_every_point_but_wild_ones_and_says_so(drawn):
    r = random.Random(4)
    rows = [(f"{x:.2f}", f"{x * 2 + r.gauss(0, 3):.2f}") for x in (r.gauss(50, 10) for _ in range(3000))]
    lines = drawn("a,b", [*rows, (90000, 5)], chart="scatter", x="a", y="b")
    text, seen = plain(lines), _colors(lines)
    assert text[-1] == "1 further out is not drawn" and "or more" in text[-2] and text[-3] == "points per square:" and set(seen.values()) <= set(draw.RAMP)
    assert min(seen)[1] > max(seen)[1]
    assert set(_colors(drawn("a,b", [(1, 1), (2, 5), (3, 2)], chart="scatter", x="a", y="b")).values()) == {draw.ALONE}
    two = drawn("a,b,g", [(a, b, "PQ"[i % 2]) for i, (a, b) in enumerate(rows)], chart="scatter", x="a", y="b", group="g")
    assert plain(two)[-1].split() == ["██", "P", "██", "Q"]


def test_a_scatter_without_color_and_in_a_narrow_window():
    scatter = {"kind": "scatter", "where": "", "x": "a", "y": "b", "group": None, "along": "number", "ends": [0, 10], "marks": [0, 5, 10], "across": [0, 5, 10], "names": [], "left_out": 0, "beyond": 0}
    no_color = draw.paint({**scatter, "squares": [[0, 1, 25, 5], [0, 0, 1, 5], [1, 1, 25, 5], [2, 0, 1, 5]]}, color=False).split("\n")
    assert no_color[draw.HIGH].endswith("┤█▀▄") and "points per square:" not in no_color
    narrow = draw.paint({**scatter, "squares": [[0, 0, 12, 5], [1, 0, 12, 5]]}, width=40).split("\n")
    assert "points per square:" in plain(narrow) and "11 or more" in plain(narrow)[-1] and set(_colors(narrow).values()) == {draw.RAMP[3]}


@pytest.mark.parametrize("values", [[0, 1] * 50, [1, 2, 3, 4, 5] * 20, [0.3, 0.5, 0.7] * 20, list(range(0, 201)), [7] * 10, [-3, -1, 0]])
def test_a_histogram_loses_no_reading(drawn, values):
    text = plain(drawn("v", [(v,) for v in values], chart="histogram", y="v"))
    assert sum(drawn.found.plot["groups"][0]["counts"]) == len(values) and not any("further out" in ln for ln in text)


def test_small_and_close_numbers_are_told_apart_on_an_axis():
    for low, high in ((3e-13, 9e-13), (4.1e-12, 5.2e-12), (100000.1, 100000.9), (-2, 3), (0, 9e6), (1767119563000, 1767119563004), (1767119563000123456, 1767119563000123456 + 256), (1e23, 4e23)):
        said = [w for _, w in draw._numbers(plot.ticks(low, high))]
        assert len(set(said)) == len(said) > 2, said


def test_times_within_a_minute_and_a_scatter_without_pairs(drawn, tmp_path):
    text = plain(drawn("t,v", [(f"2026-11-01 12:00:{s:02}", s % 5) for s in range(50)], chart="scatter", x="t", y="v"))
    assert text[-1].split()[0] == "12:00:00" and text[-1].split()[-1] == "12:00:49"
    f = tmp_path / "gaps.csv"
    f.write_text("a,b\n" + "1,\n,2\n" * 9)
    assert chart.answer(f, {"chart": "scatter", "x": "a", "y": "b"}, picture=True).plot is None


def test_more_groups_than_colors_are_grey(drawn):
    lines = drawn("a,b,g", [(i % 40, i % 7, f"G{i % 8}") for i in range(400)], chart="scatter", x="a", y="b", group="g")
    assert plain(lines)[-1] == "grey: 3 more groups" and draw.PLAIN in _colors(lines).values()


@pytest.mark.parametrize("gap", [1, 4])
def test_a_line_through_large_numbers_close_together(drawn, gap):
    """Milliseconds since 1970, which differ from the 13th digit on: along the line's foot, and as what it shows."""
    times = [1767119563000 + gap * i for i in range(5)]
    text = plain(drawn("t,v", [(t, i % 3) for i, t in enumerate(times)], chart="line", x="t", y="v"))
    assert text[-1].split()[0] == "1,767,119,563,000"
    lines = drawn("i,t", list(enumerate(times)), chart="line", x="i", y="t")
    at = _colors(lines)
    assert [v for _, v in drawn.found.plot["lines"][0]["points"]] == times and min(at)[1] > max(at)[1]


def test_a_long_line_keeps_its_peaks(drawn):
    drawn("x,v", [(i, 500 if i == 7777 else i % 10) for i in range(20000)], chart="line", x="x", y="v")
    points = drawn.found.plot["lines"][0]["points"]
    assert len(points) <= 4 * plot.PARTS + 4 and [7777, 500] in points and points == sorted(points)


def test_the_farthest_reading_is_named_only_on_the_side_where_one_is(drawn):
    r = random.Random(2)
    lines = plain(drawn("tool,v", [(t, f"{r.gauss(20, 1):.2f}") for t in "AB" for _ in range(200)] + [("A", v) for v in (70, 500, 900)], **BOX))
    assert drawn.found.plot["farthest"] == [900] and any(ln.endswith("3 further out, the farthest 900") for ln in lines)


@pytest.mark.parametrize("values", [[0, 1, 1], [5, 5, 5], [1, 2, 3, 4], [351], [1003], [-351]])
def test_whole_numbers_have_whole_marks(drawn, values):
    drawn("v", [[v] for v in values * 5], chart="histogram", y="v")
    marks = drawn.found.plot["marks"]
    assert marks and all(m in values for m in marks)


def test_an_even_histogram_stays_even_in_a_narrow_window(drawn):
    lines = plain(drawn("tool,v", [(t, v) for t in "AB" for v in range(36)] * 600, width=40, chart="histogram", y="v", group="tool"))
    assert "highest: 6% of its group" in lines  # two numbers in each column


def test_many_long_lines_stay_small(drawn):
    r = random.Random(3)  # drawn() itself checks the size
    drawn("tool,t,v", [(t, x, f"{r.gauss(20, 5):.5f}") for t in "ABCDE" for x in range(700)], chart="line", x="t", y="v", group="tool")


def test_the_demo_draws_every_kind_with_a_command_that_works(tmp_path, duckdb, monkeypatch, capsys):
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "copies")
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
    assert {d["chart"] for d in demo.SHOWS} | {"wafer"} == set(draw.PAINTERS)
    assert cli.main(["chart", "--demo"]) == 0 and "couldn't be drawn" not in (said := capsys.readouterr().out)
    made = [shlex.split(line)[1:] for line in said.splitlines() if line.startswith("mentat chart --demo '")]
    assert [json.loads(m[2]) for m in made] == [*demo.SHOWS, demo.WHY]
    was = (tmp_path / "copies" / demo.NAME).stat().st_mtime_ns
    assert cli.main(made[0]) == 0 and "| D2 |" in capsys.readouterr().out  # alone: its table too
    assert cli.main(made[-1]) == 0 and "lower with dryer D2" in capsys.readouterr().out
    assert (tmp_path / "copies" / demo.NAME).stat().st_mtime_ns == was  # not made again


def test_the_demo_stands_in_place_of_a_file(tmp_path, monkeypatch, capsys):
    assert cli.main(["chart"]) == 2 and cli.main(["chart", "--demo", "lots.csv", "{}"]) == 2
    assert capsys.readouterr().err.count("or --demo in its place") == 2
    (tmp_path / "file").write_text("")
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "file" / "copies")
    assert cli.main(["chart", "--demo"]) == 2 and "couldn't be saved" in capsys.readouterr().err


TWO_BOXES = {"kind": "compare", "where": "", "y": "nm", "group": "tool", "marks": [40, 45, 50, 55, 60], "left_out": 0, "beyond": 0, "farthest": [],
       "boxes": [{"name": g, "n": 9, "apart": False, "box": [48, 49, 50, 51, 52], "far": [], "below": False, "above": False} for g in "AB"]}


def test_limits_stand_where_they_belong_and_are_named():
    rows = draw.paint(TWO_BOXES | {"limits": {"low": 45, "high": 70}}, 80, False).splitlines()
    foot = next(r for r in rows if "└" in r)
    at = [i for i, c in enumerate(foot) if c == "┴"][1]  # the mark of 45
    assert all(r[at] == "│" for r in rows[1:4]) and rows[-1] == "limits: low 45  high 70 (right of the chart)"
    assert all(len(r) <= 40 for r in draw.paint(TWO_BOXES | {"limits": {"low": 45, "target": 50, "high": 70}}, 40, False).splitlines())


def test_a_histogram_draws_or_names_a_limit_by_one_and_the_same_axis():
    p = {"kind": "histogram", "where": "", "y": "n", "group": None, "start": -0.5, "width": 1, "marks": [0, 100, 200], "beyond": 0, "left_out": 0, "groups": [{"name": "", "n": 200, "counts": [1] * 200}]}
    for limit in (150, 200.2, 260):
        said = draw.paint(p | {"limits": {"high": limit}}, 80, False)
        assert ("right of" in said) == (limit > 201.5), said


def test_an_axis_makes_room_for_a_near_limit_only():
    assert plot.with_limits(10, 20, {"low": 0, "high": 31}) == (0, 20) and plot.with_limits(10, 20, None) == (10, 20)


def test_low_and_high_are_not_drawn_on_a_course_of_means(tmp_path, duckdb):
    f = tmp_path / "t.csv"
    f.write_text("made,nm\n" + "".join(f"2026-01-{1 + i // 2:02d} {i % 2:02d}:00,{10 + i % 5}\n" for i in range(40)))
    limits = {"low": 5, "target": 12, "high": 20}
    drawn = lambda **d: chart.answer(f, {"chart": "line", "x": "made", "y": "nm", **d}, tmp_path / "home", picture=True, limits=limits).plot.get("limits")
    assert drawn(per="day") == {"target": 12} and drawn() == limits and drawn(per="day", stat="max") == limits and drawn(per="day", stat="sum") is None


def steady(n, wild=(), size=1.0, middle=50.0):
    r = random.Random(4)
    return [(f"2026-{1 + i // 28:02}-{1 + i % 28:02}", dict(wild).get(i, f"{r.gauss(middle, size):.4f}")) for i in range(n)]


CONTROL = {"chart": "control", "x": "t", "y": "v"}


def sides(lines):
    """Of one plane: the rows of the limits, of the points inside and of the x."""
    rows = [(line.split("│" if "│" in line else "┤", 1) + [""])[1] for line in lines if "│" in line or "┤" in line]
    solid = [i for i, r in enumerate(rows) if "──" in r]
    return solid, [i for i, r in enumerate(rows) if set(r) & set("▀▄█")], [i for i, r in enumerate(rows) if "x" in r]


@pytest.mark.parametrize("color", [True, False])
def test_a_control_chart_marks_what_lies_outside_without_red(drawn, color):
    lines = drawn("t,v", steady(90, {31: 55.6, 55: 45.1}), color=color, **CONTROL)
    (top, bottom), inside, outside = sides(plain(lines))
    assert len(outside) == 2 and outside[0] < top < bottom < outside[1] and top <= min(inside) and max(inside) <= bottom
    assert not any("91" in code.split(";") for code, _ in CODE.findall("\n".join(lines)))  # red is for spec limits
    assert plain(lines)[-1] == "lines: control limits and center  x outside"


def test_each_group_has_its_own_limits_and_the_ones_outside_come_first(drawn):
    rows = [(f"T{g}", *row) for g in range(5) for row in steady(5000 if g == 4 else 40, {7: 58} if g in (1, 2) else {}, middle=50 + g)[:40 if g < 4 else 336]]
    lines = plain(drawn("tool,t,v", rows, group="tool", **CONTROL))
    heads = [line.split()[0] for line in lines if line.endswith(" outside") and " of " in line]
    assert heads[:2] == ["T1", "T2"] and len(heads) == 3 and "2 more groups aren't drawn" in lines
    assert sum(line.count("x") for line in lines if "│" in line or "┤" in line) >= 2


def test_every_point_outside_is_drawn_in_the_small_planes_too(drawn):
    r = random.Random(1)
    for spots in ({20: 57.5, 30: 46.3}, {20: 54.2}, {20: 45.8}):
        rows = [(g, f"2026-01-{1 + i % 28:02} {i // 28:02}:00", spots.get(i, f"{r.gauss(50, 1):.3f}") if g == "A" else f"{r.gauss(50, 1):.3f}") for g in "ABC" for i in range(50)]
        panels = {p["name"]: p for p in (drawn("tool,t,v", rows, group="tool", **CONTROL), drawn.found.plot)[1]["panels"]}
        for p in panels.values():
            solid, _, outside = sides(plain(draw.paint(drawn.found.plot | {"panels": [p, p]}, 80).split("\n"))[:12])
            assert len(solid) == 2 and bool(outside) == bool(p["out"]) and not set(outside) & set(solid)


def test_few_points_are_drawn_where_they_lie_and_not_judged(drawn):
    lines = plain(drawn("t,v", [(f"2026-01-0{1 + i}", v) for i, v in enumerate([0, .1, 0, .1, 0, .1, 0, .1, 10])], **CONTROL))
    (top, _), points, outside = sides(lines)
    assert "too few points to judge" in lines and not outside and min(points) < top


@pytest.mark.parametrize("middle, size", [(101325, .02), (775, .006), (1e-7, 1e-9), (3e8, 1e6), (0, 1)])
def test_the_numbers_beside_the_limits_differ(drawn, middle, size):
    r = random.Random(2)
    lines = plain(drawn("t,v", [(f"2026-01-{1 + i}" if i > 8 else f"2026-01-0{1 + i}", repr(r.gauss(middle, size))) for i in range(28)], **CONTROL))
    said = [line.split("┤")[0].strip() for line in lines if "┤" in line]
    assert len(said) >= 3 and len(set(said)) == len(said)


def test_long_names_and_far_points_keep_a_control_chart_in_its_window(drawn):
    rows = [("T" * 55 + g, *row) for g in "ABCD" for row in steady(30, {9: 1e6})]
    lines = plain(drawn("tool,t,v", rows, group="tool", **CONTROL))  # drawn() looks at the widths
    assert "1 at the edge lies further out" in lines and "with points outside: 1 of them" in lines


@pytest.mark.parametrize("first, last, said", [("2026-01-01 00:00:00", "2026-03-01 00:00:00", "2026-01-01"), ("2026-01-01 06:00:00", "2026-01-01 09:00:00", "06:00"),
                                               ("2026-01-01 06:00:01", "2026-01-01 06:00:40", "06:00:01"), ("1.4285714285714286", "9.5", "1.429"), ("2026", "2030", "2026"), ("lot.7", "lot.9", "lot.7")])
def test_a_place_is_as_short_as_it_stays_clear(first, last, said):
    assert plot._short(first, first, last) == said


def pairs(n, size=5, wild=(), spread=()):
    r = random.Random(4)
    return [(f"2026-{1 + i // 28:02}-{1 + i % 28:02}", f"{50 + dict(wild).get(i, 0) + r.gauss(0, dict(spread).get(i, 1)):.4f}") for i in range(n) for _ in range(size(i) if callable(size) else size)]


@pytest.mark.parametrize("within, what", [("range", "ranges"), ("sd", "standard deviations")])
def test_subgroups_have_their_spread_below_their_means(drawn, within, what):
    lines = plain(drawn("t,v", pairs(48, wild={30: 3}, spread={12: 5}), **CONTROL, within=within))
    cut_at = next(i for i, line in enumerate(lines) if line.startswith(f"{what}: "))
    assert lines[1].startswith("means: ") and lines[1].endswith(" of 48 outside") and lines[cut_at] == f"{what}: 1 of 48 outside"
    (top, bottom), inside, outside = sides(lines[2:cut_at])
    assert outside and min(outside) < top and top <= min(inside) and max(inside) <= bottom
    solid, _, outside = sides(lines[cut_at + 1:])
    assert len(solid) == 1 and outside == [solid[0] - 1]  # no lower limit for five readings: below 0 there is nothing
    assert sum("└" in line for line in lines) == 1 and len(lines) < 25


def test_limits_of_subgroups_step_with_their_size(drawn):
    lines = plain(drawn("t,v", pairs(48, size=lambda i: 3 if i < 24 else 12), **CONTROL, within="sd"))
    solid = [line for line in lines[:12] if "──────" in line]
    assert len(solid) == 4 and [len(line.rstrip()) > 60 for line in solid] == [False, True, True, False]


def test_groups_of_subgroups_stay_on_one_screen(drawn):
    rows = [(f"T{g}", *row) for g in range(4) for row in pairs(60, size=lambda i: 1 + i % 4, wild={9: 6} if g == 3 else {})]
    lines = plain(drawn("tool,t,v", rows, group="tool", **CONTROL, within="range"))
    assert lines[1].startswith("T3  means: ") and "2 more groups aren't drawn" in lines and len(lines) < 42


def test_many_uneven_subgroups_stay_small(drawn):
    r = random.Random(6)
    rows = [(g, f"2026-01-{1 + i // 96:02} {i % 96 // 4:02}:{i % 4 * 15:02}", f"{r.gauss(50, 1):.4f}") for g in "AB" for i in range(1500) for _ in range(1 + i % 5)]
    drawn("tool,t,v", rows, group="tool", **CONTROL, within="range")


def test_a_subgroup_outside_its_own_limits_is_not_lost_among_many(drawn):
    r = random.Random(8)
    rows = [(i, f"{50 + (0.9 if i == 990 else 0) + r.gauss(0, 1):.4f}") for i in range(2000) for _ in range(25 if i == 990 else 2)]
    lines = plain(drawn("t,v", rows, **CONTROL, within="range"))
    assert drawn.found.rows[0]["out"] and any(i == 990 and out for i, _, out, *_ in drawn.found.plot["panels"][0]["planes"][0]["points"]) and any("x" in line for line in lines[2:11])


def test_a_spread_below_its_limit_has_its_x_below_the_line(drawn):
    lines = plain(drawn("t,v", pairs(40, size=12, spread={9: 0.01}), **CONTROL, within="sd"))
    solid, _, outside = sides(lines[next(i for i, line in enumerate(lines) if line.startswith("standard")) + 1:])
    assert len(solid) == 2 and outside == [solid[1] + 1]


@pytest.mark.parametrize("day", ["10000-06-01", "12026-01-05", "1899-12-30", "0044-03-15 (BC)"])
def test_days_that_python_has_no_date_for(tmp_path, duckdb, monkeypatch, day):
    """A wrong century in a few rows, or a date that stands for none."""
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "copies")
    f = tmp_path / "w.parquet"
    duck.query(f"COPY (SELECT DATE '2026-01-01' + i::INT AS d, i * 1.0 AS v FROM range(60) t(i) UNION ALL SELECT DATE '{day}' + i::INT, 7.0 + i FROM range(30) t(i)) TO {duck.text(f)} (FORMAT parquet)", write=f)
    for d in ({"chart": "line", "y": "v", "x": "d"}, {"chart": "bar", "y": "v", "x": "d"}, {"chart": "scatter", "y": "v", "x": "d"}):
        found = chart.answer(f, d, picture=True)
        picture = draw.paint(found.plot, 80, False)
        assert "failed" not in found.plot and "couldn't" not in picture and day.split("-")[0] in picture.split("\n")[-1], picture


@pytest.mark.parametrize(("said", "form", "shown"), [
    ("2026-02-28 10:11:12.5", "%Y-%m-%d %H:%M:%S", "2026-02-28 10:11:12"), ("1969-12-31", "%Y-%m-%d", "1969-12-31"), ("9999-12-31", "%Y-%m-%d", "9999-12-31"), ("10000-02-29", "%Y-%m-%d", "10000-02-29"),
    ("0001-01-01", "%Y-%m-%d", "0001-01-01"), ("0001-12-31 (BC)", "%Y-%m-%d", "0001-12-31 (BC)"), ("0044-03-15 12:30:00 (BC)", "%m-%d %H:%M", "03-15 12:30"), ("290000-01-01", "%Y", "290000")])
def test_a_time_and_its_seconds(said, form, shown):
    assert plot.moment(plot.seconds(said), form) == shown


def test_seconds_go_on_over_the_years():
    ends = ["0001-12-31 (BC)", "0001-01-01"], ["9999-12-31", "10000-01-01"], ["1969-12-31", "1970-01-01"]
    assert [plot.seconds(b) - plot.seconds(a) for a, b in ends] == [86400] * 3 and plot.seconds("1970-01-01") == 0
