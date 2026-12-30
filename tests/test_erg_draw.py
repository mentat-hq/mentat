"""Erg's charts as characters (src/mentat/erg/draw.py): every mark at the place its number has, and never wider than 80 columns."""
import random
import re
import sys

import pytest

from mentat.erg import chart, data, draw, tool
from mentat.menu import wide

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
CODE = re.compile(r"\033\[([0-9;]*)m([^\033]*)\033\[0m")


@pytest.fixture
def drawn(tmp_path, duckdb, monkeypatch):
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "copies")

    def draw_it(head, rows, color=True, **d):
        f = tmp_path / "w.csv"
        f.write_text("\n".join([head, *(",".join(map(str, r)) for r in rows)]) + "\n")
        found = chart.answer(f, d, color=color)
        lines = found.drawn.split("\n")
        assert max(wide(CODE.sub(r"\2", line)) for line in lines) <= draw.WIDE and "\033" not in CODE.sub(r"\2", found.drawn)
        return lines
    return draw_it


def plain(lines):
    return [CODE.sub(r"\2", line) for line in lines]


BOX = {"chart": "compare", "y": "v", "group": "tool"}


def test_a_box_stands_where_its_numbers_are(drawn):
    r = random.Random(1)
    rows = [(t, f"{m + d:.2f}") for t, m in (("A", 20), ("B", 20), ("C", 80)) for d in [*range(-10, 11), *(r.gauss(0, 5) for _ in range(20))]]
    lines = drawn("tool,v", rows, **BOX)
    text = plain(lines)
    at = {ln[0]: ln for ln in text[1:4]}
    axis, words = text[4], text[5]
    of = lambda v: axis.index("┴", words.index(str(v)) - 1)
    assert text[0] == "v by tool" and abs(at["A"].index("┃") - of(20)) <= 1 and abs(at["C"].index("┃") - of(80)) <= 1
    assert at["C"].index("├") < at["C"].index("█") < at["C"].index("┃") < at["C"].rindex("█") < at["C"].index("┤")
    assert all(f"\033[{draw.APART}m" in ln if ln.startswith("C") else f"\033[{draw.APART}m" not in ln for ln in lines[1:4])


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


DIES = [(x, y) for x in range(-14, 15) for y in range(-14, 15) if x * x + y * y <= 200]
MAP = {"chart": "wafer", "x": "die_x", "y": "die_y", "value": "v"}


def squares(lines, wide=29):
    """The color of each square of a map, from the top left."""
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


def test_every_die_is_drawn_once_and_in_its_color(drawn):
    bad = {(3, 5), (-14, 0), (0, -14), (-2, 1)}
    rows = [(x, y, "fail" if (x, y) in bad else "pass") for x, y in DIES]
    lines = drawn("die_x,die_y,v", rows, **MAP)
    assert squares(lines) == {(x + 14, 14 - y): draw.BAD if (x, y) in bad else draw.PLAIN for x, y in DIES}
    assert any("fail: 4" in ln for ln in plain(lines)) and any(f"pass: {len(DIES) - 4:,}" in ln for ln in plain(lines))


def test_values_take_five_steps_and_one_wild_die_does_not_flatten_them(drawn):
    rows = [(x, y, 100 + x if (x, y) != (0, 0) else 9000) for x, y in DIES]
    lines = drawn("die_x,die_y,v", rows, **MAP)
    colors = squares(lines)
    assert set(colors.values()) == set(draw.RAMP) and colors[0, 14] == draw.RAMP[0] and colors[28, 14] == draw.RAMP[-1]
    assert any("to 9,000" in ln for ln in plain(lines))


def test_a_shrunken_wafer_says_what_a_square_is(drawn):
    big = [(x, y, 2 if (x, y) == (0, 0) else 1) for x in range(-45, 46) for y in range(-45, 46) if x * x + y * y <= 2025]
    text = drawn("die_x,die_y,bin", big, **MAP | {"value": "bin", "pass": 1})
    assert "red if any die in it is not 1" in plain(text)[-1] and "not 1: 1" in plain(text)[-2]
    assert len(re.findall(r"\[(?:91[;m]|90;101m)", "".join(text[:-2]))) == 1


def test_without_colors(drawn):
    assert plain(drawn("die_x,die_y,v", [(x, y, "pass") for x, y in DIES], color=False, **MAP)) == ["v by die: the map needs colors, and NO_COLOR turns them off"]
    assert "\033" not in "".join(drawn("tool,v", [(f"T{i % 2}", i % 7) for i in range(40)], color=False, **BOX))


def test_only_a_terminal_gets_the_drawing(tmp_path, duckdb, monkeypatch):
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "copies")
    f, got = tmp_path / "w.csv", []
    f.write_text("tool,v\n" + "".join(f"T{i % 2},{i % 7}\n" for i in range(40)))
    say = lambda color: tool.reply(f, dict(BOX), None, lambda: False, print, True, color, lambda *a: got.append(a))
    text = say(None)
    assert not got and say(True) == text and len(got) == 1 and text.startswith(got[0][0]) and "┃" in got[0][1] and "┃" not in text


def test_a_histogram_counts_every_reading_and_stands_on_its_numbers(drawn):
    text = plain(drawn("v", [(v,) for v in range(12) for _ in range(5 if v != 4 else 10)], chart="histogram", y="v"))
    top, axis, words = text[1], text[9], text[10]
    each = top.count("█")
    assert each and top.index("█") == text[8].index("█") + 4 * each and all(ln.count("█") == 12 * each for ln in text[5:9])
    assert abs(axis.index("┴", words.index(" 4")) - top.index("█")) <= 1
    groups = plain(drawn("g,v", [(f"G{i % 8}", i % 23) for i in range(400)], chart="histogram", y="v", group="g"))
    assert sum(ln.startswith("G") for ln in groups) == 6 and groups[-1] == "the 2 smaller groups aren't drawn"


def test_bars_are_as_long_as_their_numbers(drawn):
    text = plain(drawn("tool,v", [("A", 100), ("B", 50), ("C", -50)], chart="bar", x="tool", y="v"))
    a, b, c = (sum({"█": 2, "▌": 1, "▐": 1}.get(ch, 0) for ch in ln) for ln in text[1:])
    assert text[0] == "mean of v by tool" and abs(a - 2 * b) <= 2 and abs(b - c) <= 2 and text[1].endswith(" 100") and text[3].index("█") < text[1].index("█")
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
    assert len(drawn("day,v", [("2026-11-01", 5)], chart="line", x="day", y="v")) == draw.HIGH + 3


def _colors(lines):
    """The squares right of the scale, by column and row."""
    return squares([lines[0], *(re.sub(r"^.*?\033\[90m[┤│]\033\[0m", "", ln) for ln in lines[1:1 + draw.HIGH])], 80)


def test_a_scatter_holds_every_point_but_wild_ones_and_says_so(drawn):
    r = random.Random(4)
    rows = [(f"{x:.2f}", f"{x * 2 + r.gauss(0, 3):.2f}") for x in (r.gauss(50, 10) for _ in range(3000))]
    lines = drawn("a,b", [*rows, (90000, 5)], chart="scatter", x="a", y="b")
    text, seen = plain(lines), _colors(lines)
    assert text[-1] == "1 further out is not drawn" and "or more" in text[-2] and set(seen.values()) <= set(draw.RAMP)
    assert min(seen)[1] > max(seen)[1]
    assert set(_colors(drawn("a,b", [(1, 1), (2, 5), (3, 2)], chart="scatter", x="a", y="b")).values()) == {draw.ALONE}
    two = drawn("a,b,g", [(a, b, "PQ"[i % 2]) for i, (a, b) in enumerate(rows)], chart="scatter", x="a", y="b", group="g")
    assert plain(two)[-1].split() == ["██", "P", "██", "Q"]
