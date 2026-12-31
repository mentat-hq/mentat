"""/wafer (src/mentat/erg/wafer.py): it finds the columns or asks, counts right, and draws every die once in its color. It never judges a pattern."""
import random
import re
import sys
from types import SimpleNamespace

import pytest

from mentat import commands
from mentat.erg import data, draw, duck, wafer
from mentat.menu import wide

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
DIES = [(x, y) for x in range(-14, 15) for y in range(-14, 15) if x * x + y * y <= 200]
CODE = re.compile(r"\033\[([0-9;]*)m([^\033]*)\033\[0m")


@pytest.fixture
def ask(tmp_path, duckdb, monkeypatch):
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "copies")

    def typed(rows, head="die_x,die_y,result", more=""):
        (tmp_path / "w.csv").write_text("\n".join([head, *(",".join(map(str, r)) for r in rows)]) + "\n")
        found = wafer.typed(f"w.csv {more}", tmp_path)
        for width in (80, 47, 40):
            lines = CODE.sub(r"\2", draw.paint(found.plot, width)).split("\n")
            assert max(map(wide, lines)) <= width and "\033" not in "".join(lines) and "couldn't be drawn" not in lines[0]
        return found
    return typed


@pytest.fixture
def asks(ask):
    def question(*args):
        with pytest.raises(duck.DataError) as e:
            ask(*args)
        return str(e.value)
    return question


def result(x, y):
    return "fail" if x > 10 else "pass"


def squares(lines, across=29):
    """The color of each square of a map, from the top left."""
    out = {}
    for i, line in enumerate(lines[1:]):
        x = 0
        for code, piece, bare in re.findall(r"\033\[([0-9;]*)m([^\033]*)\033\[0m|([^\033])", line):
            for ch in piece or bare:
                top, low = (code.split(";") + [""])[:2]
                if ch in "█▀":
                    out[x, 2 * i] = top
                if ch in "█▄" or low:
                    out[x, 2 * i + 1] = str(int(low) - 10) if low else top
                x += 1
            if x >= across:
                break
    return out


@pytest.mark.parametrize("place", [lambda i: i, lambda i: 2 * i, lambda i: 7.25 * i, lambda i: round(7.5 * i)])
def test_every_die_is_drawn_once_in_its_color_however_places_are_numbered(ask, place):
    bad = {(3, 5), (-14, 0), (0, -14), (-2, 1)}
    found = ask([(place(x), place(y), "fail" if (x, y) in bad else "pass") for x, y in DIES])
    lines = draw.paint(found.plot).split("\n")
    assert squares(lines) == {(x + 14, 14 - y): draw.BAD if (x, y) in bad else draw.PLAIN for x, y in DIES}
    assert "fail: 4" in CODE.sub(r"\2", "\n".join(lines)) and found.head == f"4 of {len(DIES)} dies fail (0.6%), so 99.4% yield. Every result except pass counts as a fail."


def test_values_take_five_steps_and_one_wild_die_does_not_flatten_them(ask):
    found = ask([(x, y, 100 + x if (x, y) != (0, 0) else 9000) for x, y in DIES], "die_x,die_y,thickness")
    colors = squares(draw.paint(found.plot).split("\n"))
    assert set(colors.values()) == set(draw.RAMP) and colors[0, 14] == draw.RAMP[0] and colors[28, 14] == draw.RAMP[-1]
    assert "to 9,000" in draw.paint(found.plot) and found.head.startswith("thickness is 1")


def test_counts_for_each_part_and_no_word_about_patterns(ask):
    found = ask([(x, y, result(x, y)) for x, y in DIES])
    table = {r[0]: r[1:] for r in found.table}
    assert table["low die_x half"][1] == table["center, inner 40%"][1] == "0.0%" and table["high die_x half"][1] != "0.0%"
    assert sum(int(table[p][0]) for p in ("center, inner 40%", "ring around it", "edge, outer 15%")) == len(DIES)
    rows = wafer.said(found).split("\n")[2:10]
    assert rows[0].startswith("part of the map    dies") and len({len(r) for r in rows}) == 1 and rows[1].startswith("center, inner 40%  ")
    assert "Every result except pass counts as a fail." in found.text() and not re.search("chance|pattern|stand", found.text())


def test_a_half_tested_wafer_keeps_its_center(ask):
    found = ask([(x, y, "" if x > 0 else result(x, y)) for x, y in DIES])
    assert "high die_x half" not in {r[0] for r in found.table} and len(found.plot["squares"][0]) == 29


@pytest.mark.parametrize("names", ["die_x,die_y", "DieX,DieY", "X,Y", "die_col,die_row", "XCoord,YCoord", "x_die,y_die"])
def test_the_place_is_found_by_its_names(ask, names):
    r = random.Random(1)
    found = ask([(i, x, y, f"{r.gauss(5, 1):.2f}") for i, (x, y) in enumerate(DIES)], f"id,{names},leak_na")
    assert [found.plot["x"], found.plot["y"]] == names.split(",") and found.plot["value"] == "leak_na"


def test_it_asks_for_the_wafer_then_the_lot_then_the_column(ask, asks):
    rows = [(lot, w, x, y, 5 + x, 9 + y) for lot in "AB" for w in (1, 2) for x, y in DIES if abs(x) < 4 > abs(y)]
    head = "lot,wafer,die_x,die_y,leak,vth"
    assert asks(rows, head) == "Which wafer: 1, 2? For example: /wafer w.csv 1"
    assert asks(rows, head, "02") == "Which lot: A, B? For example: /wafer w.csv 02 A"
    assert asks(rows, head, "2 b") == "Which column: leak, vth? For example: /wafer w.csv 2 b leak"
    found = ask(rows, head, "wafer 2 b VTH")
    assert found.head.startswith("wafer = 2 and lot = B: vth is 9.") and found.plot["where"] == "wafer = 2 and lot = B" and "readings per die" not in found.text()
    assert "Nothing here is called 7: wafer has 1, 2, lot has A, B." in asks(rows, head, "7")


def test_bins_and_codes(ask, asks):
    rows = [(x, y, 7 if x > 10 else 1) for x, y in DIES]
    assert "Every hard_bin except 1 counts as a fail." in ask(rows, "die_x,die_y,hard_bin").text()
    other = ask(rows, "die_x,die_y,hard_bin", "pass=7")
    assert other.plot["good"] == "7" and "never is 3. It has: 1, 7" in asks(rows, "die_x,die_y,hard_bin", "pass=3")
    flags = [(x, y, int(x > 10)) for x, y in DIES]
    assert asks(flags, "die_x,die_y,defect") == "Which defect does a good die have: 0 or 1? Several go like pass=1,2. For example: /wafer w.csv pass=0"
    assert ask(flags, "die_x,die_y,defect", "pass=0").plot["fails"] == sum(x > 10 for x, _ in DIES)
    grades = [(x, y, "B" if x > 10 else "A") for x, y in DIES]
    assert "Type the one to map after the file: grade" in asks(grades, "die_x,die_y,grade")
    assert ask(grades, "die_x,die_y,grade", "grade pass=A").plot["fails"] == sum(x > 10 for x, _ in DIES)


def test_lots_and_wafers_with_the_same_numbers_are_not_swapped(ask, asks):
    rows = [(lot, w, x, y, 10 * lot + w) for lot in (1, 2, 3) for w in (1, 2, 3) for x, y in DIES if abs(x) < 4 > abs(y)]
    head = "lot,wafer,die_x,die_y,leak"
    for said in ("lot 2 wafer 3", "wafer 3 lot 2"):
        assert ask(rows, head, said).head.startswith(tuple(f"{a} and {b}: leak is 23 " for a, b in (("lot = 2", "wafer = 3"), ("wafer = 3", "lot = 2"))))
    assert asks(rows, head, "3") == "Is 3 the wafer or the lot? For example: /wafer w.csv wafer 3"
    assert "Nothing here is called lot 9: lot has 1, 2, 3." in asks(rows, head, "lot 9")


def test_good_bins_are_not_guessed(ask, asks):
    rows = [(x, y, 0 if x < 8 else 1 + (x > 11)) for x, y in DIES]
    assert asks(rows, "die_x,die_y,bin").startswith("Which bin does a good die have: 0 or 1 or 2?")
    both = [ask(rows, "die_x,die_y,bin", p).head for p in ("pass=0,1", "pass=0 pass=1")]
    assert both[0] == both[1] and both[0].startswith(f"{sum(x > 11 for x, _ in DIES)} of ") and "except 0 and 1 counts" in both[0]
    assert ask([(x, y, "PASS" if x % 2 else "Pass") for x, y in DIES]).head.startswith("0 of ")


def test_codes_in_the_file_do_not_reach_the_terminal(ask, asks):
    rows = [(f"\033]0;pwn\007W{w}", x, y, result(x, y)) for w in (1, 2) for x, y in DIES]
    said = asks(rows, "wafer,die_x,die_y,res\033[2Jult")
    found = ask(rows[:len(DIES)], "wafer,die_x,die_y,res\033[2Jult")
    assert "\033" not in said + wafer.said(found) and "\007" not in said + wafer.said(found)


def test_markers_for_a_missing_value_are_named_and_a_sample_of_dies_is_drawn(ask):
    r = random.Random(1)
    found = ask([(x, y, -999 if (x, y) in ((0, 0), (1, 1)) else f"{r.gauss(100, 1):.2f}") for x, y in DIES], "die_x,die_y,leak")
    assert found.head.endswith(f"on average over {len(DIES) - 2} dies.") and "2 of its values are -999" in found.more[-1]
    found = ask([(x, y, -500 if (x, y) in ((0, 0), (1, 1)) else f"{r.gauss(100, 1):.2f}") for x, y in DIES], "die_x,die_y,leak")
    assert "2 dies lie far from the others, such as -500, and count in every mean." in found.head
    assert "average over 40 dies" in ask([(x, y, 5 + i % 3) for i, (x, y) in enumerate(r.sample(DIES, 40))], "die_x,die_y,leak").head


def test_several_columns_with_a_place(ask, asks):
    rows = [(x, y, 7 * x, 7 * y, 5 + x) for x, y in DIES]
    assert ask(rows, "die_x,die_y,x_mm,y_mm,leak").plot["x"] == "die_x"
    assert ask(rows, "die_x,die_y,x_mm,y_mm,leak", "x_mm y_mm").plot["x"] == "x_mm"
    assert asks(rows, "site_x,site_y,x_mm,y_mm,leak").endswith("/wafer w.csv site_x site_y")
    assert "Type them after the file, x first" in asks(rows, "a,b,c,d,leak") and ask(rows, "a,b,c,d,leak", "a b leak").plot["y"] == "b"
    assert asks(rows, "die_x,die_y,ovl_x,ovl_y,leak").startswith("Which column: ovl_x, ovl_y, leak?")
    assert asks(rows, "site_x,site_y,x_mm,y_mm,leak", "leak x_mm").startswith("Which columns hold")
    r = random.Random(2)
    assert "don't lie in rows and columns" in asks([(r.random(), r.random(), 5 + i % 3) for i in range(300)], "x,y,leak")


def test_several_readings_and_several_parameters(ask, asks):
    twice = [(x, y, 5 + i) for x, y in DIES for i in (0, 1)]
    assert "up to 2 readings of leak, and no column names the wafer. Which count" in asks(twice, "die_x,die_y,leak") and asks(twice, "die_x,die_y,leak").endswith("/wafer w.csv last")
    assert ["5.0" in ask(twice, "die_x,die_y,leak", w).head or "is 5 " in ask(twice, "die_x,die_y,leak", w).head for w in ("first", "last", "all")] == [True, False, False]
    again = [(x, y, v) for x, y in DIES for v in (["fail", "pass"] if x > 10 else ["pass"])]
    assert ask(again, more="last").head.startswith("0 of ") and ask(again, more="first").head.startswith(f"{sum(x > 10 for x, _ in DIES)} of ")
    assert "failed at least once" in ask(again, more="all").head and "Of up to 2 readings per die their mean counts." in ask(again, more="all").head
    r = random.Random(2)
    tall = [(x, y, p, f"{m + r.gauss(0, 1):.2f}") for x, y in DIES for p, m in (("leak_na", 5), ("vth_mv", 400), ("ron_ohm", 90))]
    assert asks(tall, "die_x,die_y,parameter,value").startswith("Which parameter: ") and "on average" in ask(tall, "die_x,die_y,parameter,value", "vth_mv").head


@pytest.mark.parametrize("rows", [[(0, 0, "fail")], [(0, 0, "pass")], [(x, 0, "fail") for x in range(9)], [(0, 0, "fail"), (1, 0, "pass")]])
def test_a_few_dies_are_no_trouble(ask, rows):
    assert "fail" in ask(rows, more="result pass=" + rows[-1][2]).head


def test_a_large_wafer_and_names_with_codes(ask):
    big = [(x, y, 2 if x == y else 1) for x in range(-40, 41) for y in range(-40, 41) if x * x + y * y <= 1600]
    assert "red if any die in it is not 1" in draw.paint(ask(big, "die_x,die_y,bin").plot)
    assert "needs colors" in draw.paint(ask(big, "die_x,die_y,bin").plot, color=False)


def test_the_command_in_a_pipe_and_in_a_ghost_chat(tmp_path, duckdb, monkeypatch):
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "copies")
    (tmp_path / "my lots.csv").write_text("die_x,die_y,result\n0,0,pass\n0,1,fail\n")
    agent = SimpleNamespace(ws=SimpleNamespace(root=tmp_path, ghost=True))
    said = commands.answer(agent, "/wafer 'my lots.csv'", None, None)
    assert said.startswith("1 of 2 dies fail (50.0%), so") and not (tmp_path / "copies").exists()
    agent.ws.ghost = False
    assert commands.answer(agent, "/wafer 'my lots.csv'", None, None) == said and (tmp_path / "copies").exists()
    assert commands.answer(agent, "/wafer", None, None) == wafer.USAGE and "there is no file nope.csv" in commands.answer(agent, "/wafer nope.csv", None, None)


def test_rounded_pitch_near_two_or_three_has_no_extra_gaps(ask):
    found = ask([(round(2.8 * x), round(2.8 * y), "fail" if (x, y) == (0, 0) else "pass") for x, y in DIES])
    assert (len(found.plot["squares"][0]), len(found.plot["squares"])) == (29, 29)
    gap = ask([(x, y, "fail" if (x, y) == (1, 0) else "pass") for x, y in DIES if x != 0])
    assert (len(gap.plot["squares"][0]), len(gap.plot["squares"])) == (29, 29) and all(row[14] is None for row in gap.plot["squares"])


def test_rows_without_a_lot_are_left_out_and_counted(ask):
    head = "lot,wafer,die_x,die_y,thickness"
    rows = [("L1", 1, -2, 0, 100.0), ("L1", 1, -1, 0, 100.0), ("L1", 1, 0, 0, 100.0), ("", 1, 1, 0, 200.0), ("", 1, 2, 0, 200.0)]
    found = ask(rows, head)
    assert found.plot["dies"] == 3 and "100" in found.head and "Left out: 2 rows without lot." in found.more
    full = ask([("L1", *r[1:]) for r in rows], head)
    assert full.plot["dies"] == 5 and "140" in full.head and "Left out:" not in full.text()
