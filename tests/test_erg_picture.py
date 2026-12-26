"""The picture of a chart: its numbers, and the page that holds them."""
import base64
import hashlib
import json
import random
import re
import sys
from datetime import datetime, timedelta

import pytest

from mentat.erg import chart, data, duck, picture

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


@pytest.fixture
def show(tmp_path, duckdb):
    """A description's picture, as the page holds it."""
    def one(rows, **d):
        f = tmp_path / "lots.csv"
        f.write_text("\n".join(rows) + "\n")
        found = chart.answer(f, {"chart": "compare", "y": "hardness", "group": "press"} | d, tmp_path / "home", draw=True)
        page = found.page.read_text()
        return json.loads(re.search(r'<script id="picture" type="application/json">(.*?)</script>', page, re.DOTALL)[1]) | {"page": page, "file": found.page}
    return one


def _lots(n=400, low="P2", gap=3.0, minutes=300):
    r, t, rows = random.Random(1), datetime(2026, 3, 2, 6), ["lot,press,when,batch,hardness"]
    for i in range(n):
        p = f"P{i % 4 + 1}"
        rows.append(f"L{i},{p},{t + timedelta(minutes=i * minutes):%Y-%m-%d %H:%M},B{i // 100},{90 + r.gauss(0, 1) - gap * (p == low):.3f}")
    return rows


def test_trend_and_boxes(show):
    p = show(_lots(), x="when")
    assert p["title"] == "P2 runs 2.95 or more below every other press in hardness within the same day" and [g["tone"] for g in p["groups"]] == [2, 1, 3, 4]
    assert "400 readings, 398 compared, a line's point is the mean of a week." in p["about"]
    assert [(g["name"], g["n"]) for g in p["groups"]] == [("P1", 100), ("P2", 100), ("P3", 100), ("P4", 100)]
    p2 = p["groups"][1]
    assert sum(t[2] for t in p2["trend"]) == 100 and len(p2["trend"]) == 12
    assert p2["box"] == sorted(p2["box"]) and p2["out"] == len(p2["far"])
    assert len(p["dots"]) == 3 * 400
    lo, hi = p["x"]["range"]
    first = datetime(2026, 3, 2, 6)
    assert lo < (first - datetime(1970, 1, 1)).total_seconds() * 1000 < p2["trend"][0][0] < p2["trend"][-1][0] < hi  # the file's own clock, whatever zone this computer is in


def test_one_wild_reading_does_not_flatten_it(show):
    rows = [*_lots(), "L900,P1,2026-03-05 10:00,B1,9000", "L901,P1,2026-03-05 11:00,B1,-5000"]
    p = show(rows, x="when")
    assert p["y"][1] < 100 and (p["below"], p["above"]) == (1, 1) and len(p["dots"]) == 3 * 400


def test_times_shared_by_the_groups_have_a_point_each(show):
    rows = [re.sub(r"(\d{4}-\d\d-\d\d) \d\d:\d\d", lambda m: m[1], r) for r in _lots(minutes=15)]
    p = show(rows, x="when")
    assert p["each"] == 0 and len(p["groups"][0]["trend"]) == 5 and "a line's point" not in p["about"]


def test_boxes_per_batch(show):
    p = show([*_lots(), "L900,P1,2026-03-05 10:00,B9,90"], x="batch")
    assert p["x"]["places"] == ["B0", "B1", "B2", "B3", "B9"] and len(p["cells"]) == 17 and not p["points"] and p["dots"]
    assert p["cells"][-1] == [4, 0, [90.0] * 5, 1]  # one reading is no box


def test_without_x_and_with_a_filter(show):
    p = show(_lots(gap=0), where=[["batch", "=", "B1"]])
    assert p["x"] is None and p["dots"] == [] and p["title"] == "The groups of press can't be told apart in hardness" and p["about"].startswith("batch = B1, 100 readings.")
    assert not p["test"]["clear"] and not any(pair[4] for pair in p["pairs"])


def test_few_readings_are_no_box_and_rows_without_a_time_are_told(show):
    p = show([*_lots(), "L900,P9,,B1,88", "L901,P9,,B1,89"], x="when")
    nine = next(g for g in p["groups"] if g["name"] == "P9")
    assert nine["box"] is None and sorted(v for v, _ in nine["far"]) == [88, 89] and nine["trend"] == []
    assert p["about"].endswith("2 without when, or with one far off, are only in the boxes on the right.")


def test_groups_that_are_numbers_are_named(show):
    assert show([r.replace(",P", ",") for r in _lots()])["title"] == "Press 2 runs 2.95 or more below every other press in hardness within the same batch"


def test_the_page_runs_only_its_own_code(show):
    p = show([r.replace("P2", "</script><script>alert(1)</script>") for r in _lots()], x="when")
    assert p["groups"][0]["name"] == "</script><script>alert(1)</script>"
    codes = re.findall(r"<script>(.*?)</script>", p["page"], re.DOTALL)
    assert len(codes) == 1 and "alert(1)" not in codes[0] and "<title>&lt;/script&gt;" in p["page"]
    assert f"default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; script-src 'sha256-{base64.b64encode(hashlib.sha256(codes[0].encode()).digest()).decode()}'" in p["page"]
    assert p["file"].stat().st_mode & 0o077 == 0


def test_a_stretch_of_time_fits_the_readings():
    def of(days, readings, n=10_000):
        return picture._stretch({"a": 0, "b": days * 86_400_000, "n": n, "readings": readings, "k": 4})[0]
    assert [of(1, 10_000), of(30, 10_000), of(365, 300), of(9000, 10_000)] == ["an hour", "a day", "12 weeks", "about a year"]
    assert of(30, 10_000, n=30) == ""


def test_a_shifted_batch_is_on_the_scale(show):
    p = show([*_lots(), *(f"L{i},P1,2026-06-01 10:00,B8,{140 + i % 7}" for i in range(30))], x="batch")
    assert p["y"][1] > 142 and p["above"] < 30


def test_a_date_far_off_does_not_squeeze_the_rest(show):
    p = show([*_lots(), "L900,P1,9999-12-31 00:00,B1,90", "L901,P1,1900-01-01 00:00,B1,90"], x="when")
    assert p["x"]["range"][1] - p["x"]["range"][0] < 100 * 86_400_000 and len(p["dots"]) == 3 * 400
    assert "2 without when, or with one far off" in p["about"]


def test_before_1970_each_reading_is_in_its_own_stretch(show):
    p = show([re.sub(r"2026-(\d\d)", r"1926-\1", r) for r in _lots()], x="when")
    ends = p["x"]["range"]
    assert all(ends[0] < t[0] < ends[1] for g in p["groups"] for t in g["trend"]) and len(p["groups"][0]["trend"]) == 12


def test_groups_the_title_names_have_a_color(show):
    r = random.Random(2)
    p = show(["press,hardness", *(f"T{i % 6},{i % 6 * 2 + r.gauss(0, 1):.2f}" for i in range(300))])
    names = [g["name"] for g in p["groups"]]
    assert p["title"].startswith("T5 runs ") and "above T0 in" in p["title"] and [names[i] for i, g in enumerate(p["groups"]) if g["tone"]] == ["T5", "T0"]


def test_the_numbers_stay_when_the_picture_fails(show, tmp_path, monkeypatch):
    show(_lots())
    monkeypatch.setattr(picture, "compare", lambda *a: 1 / 0)
    found = chart.answer(tmp_path / "lots.csv", {"chart": "compare", "y": "hardness", "group": "press"}, tmp_path / "home", draw=True)
    assert found.page is None and found.text().startswith("P2 runs 2.95 or more below") and "The picture couldn't be drawn" in found.text()


def _many(few):
    """Three products far above the others that overlap in a chain, and one with `few` readings among the high ones."""
    r = random.Random(4)
    of = {f"{i}": 50 + 2 * i for i in range(1, 8)} | {"21": 90, "22": 91, "23": 92}
    return ["press,hardness", *(f"{g},{m + r.gauss(0, 4):.2f}" for g, m in of.items() for _ in range(40)), *(f"9,{v}" for v in few)]


def test_what_stands_apart_from_many_groups(show, tmp_path):
    p = show(_many([]))
    assert re.fullmatch(r"Presses 21, 22 and 23 run 2\d(\.\d+)? or more above every other press in hardness( within the same batch)?", p["title"])
    assert {g["name"] for g in p["groups"] if g["tone"] == 1} == {"21", "22", "23"} and {g["tone"] for g in p["groups"]} == {0, 1}
    p = show(_many([85, 97]))  # two readings: nobody can say where it belongs, and no headline or listed pair rests on it
    assert p["title"].startswith("Presses 21, 22 and 23 run ") and p["title"].endswith(" the rest in hardness (groups with under 5 readings left out)")
    assert "Under 5 readings, so the headline doesn't rest on them: press 9." in p["test"]["said"]
    said = chart.answer(tmp_path / "lots.csv", {"chart": "compare", "y": "hardness", "group": "press"}, tmp_path / "home").text()
    assert "between groups with 5 readings or more" in said and not re.search(r"^- 9 is|above 9 \(", said, re.MULTILINE)
    gaps = [float(g) for g in re.findall(r"^- \d+ is ([\d.]+) above", said, re.MULTILINE)]
    assert len(gaps) == 6 and gaps == sorted(gaps, reverse=True)


def test_the_numbers_under_the_picture(show):
    p = show(["press,hardness", "A,1", "A,2", "A,3", "A,4", "A,5", "B,11", "B,12", "B,13", "B,14", "B,15", "C,9"])
    a, _, c = p["groups"]
    assert a["mean"] == 3 and a["error"] == pytest.approx(0.70711, abs=1e-5) and a["reach"] == pytest.approx(1.96324, abs=1e-3)  # t for 4 degrees of freedom is 2.77645
    assert (c["error"], c["reach"]) == (None, None) and p["mean"] == pytest.approx(89 / 11) and p["groupName"] == "press"
    assert p["pairs"] == [[1, 0, 10, "< 0.001", True]] and dict(p["test"]["cells"]) == {"F": "100", "groups df": "1", "error df": "8", "explained": "93%", "p": "< 0.001"}


def _drawing(file, home):
    t = data.table(file, home)

    def ask(sql):
        return duck.query(sql, t.files)

    def draw(like=None, **d):
        d = {"chart": "compare", "y": "hardness", "group": "press"} | d
        return picture.compare(d, t, chart._rows(d, t), ask, chart._compare(d, t, ask), like)
    return draw, lambda p, timed, **d: picture.marked(p, timed, chart._rows({"y": "hardness", "group": "press"} | d, t), ask)


def _dots(p):
    return set(zip(*[iter(p["dots"])] * 3))


def test_a_filter_moves_nothing(tmp_path, duckdb):
    f, r = tmp_path / "lots.csv", random.Random(3)
    f.write_text("\n".join(["when,shift,step,press,hardness", *(f"{datetime(2026, 3, 2) + timedelta(minutes=9 * i):%Y-%m-%d %H:%M},{'AB'[i % 2]},Step {i // 7 % 12},P{i % 7},{r.gauss(50 + i % 7 % 3, 1 + i % 2):.4f}" for i in range(30_000))]) + "\n")
    draw, marked = _drawing(f, tmp_path / "home")
    for x in ("when", "step"):
        every = draw(x=x)
        assert len(every["dots"]) == 3 * picture.DOTS and draw(x=x)["dots"] == every["dots"]
        for where in (["shift", "=", "B"], ["press", "in", ["P5", "P1", "P2"]], ["when", ">=", "2026-04-20"], ["step", "in", ["Step 3", "Step 10"]]):
            p = draw(every, x=x, where=[where])
            assert (p["y"], p["x"], p["each"], [g["name"] for g in p["groups"]]) == (every["y"], every["x"], every["each"], [g["name"] for g in every["groups"]])
            stay = marked(every, x == "when", x=x, where=[where])
            assert sum(stay["n"]) == sum(g["n"] for g in p["groups"]) and len(stay["points"]) == picture.LIT
            assert {tuple(q[:3]) for q in stay["points"]} & _dots(every) <= _dots(p) and len(_dots(p) & _dots(every)) > 500  # what was drawn and stays is drawn, where it was
    some = draw(draw(x="when"), x="when", where=[["press", "in", ["P5", "P1", "P2"]]])
    warm = [g["name"] for g in some["groups"] if g["tone"]]
    assert warm and all(g in some["title"] for g in warm)
    assert [g["n"] > 0 for g in some["groups"]].count(True) == 3 and [g["mean"] is None for g in some["groups"]].count(True) == 4


def test_a_filter_that_leaves_only_far_readings_shows_them(tmp_path, duckdb):
    f, r = tmp_path / "lots.csv", random.Random(3)
    f.write_text("\n".join(["sensor,press,hardness", *(f"{'bad' if i % 33 == 0 else 'good'},P{i % 4},{r.gauss(500 if i % 33 == 0 else 90, 1):.3f}" for i in range(2000))]) + "\n")
    draw, _ = _drawing(f, tmp_path / "home")
    p = draw(every := draw(), where=[["sensor", "=", "bad"]])
    assert every["y"][1] < 100 and p["y"][0] == every["y"][0] and p["y"][1] > 500 and (p["below"], p["above"]) == (0, 0)
    one = draw(draw(where=[["press", "in", ["P1", "P3"]]]))  # a picture from before the file had more groups
    assert [g["name"] for g in one["groups"]] == ["P1", "P3", "P0", "P2"] and all(g["n"] for g in one["groups"])


def test_words_and_numbers_come_in_their_order(show):
    r = random.Random(3)
    sizes = ["XL", "S", "M", "L", "XXL"]
    rows = ["press,step,hardness", *(f"{sizes[i % 5]},Step {[10, 2, 1][i % 3]},{r.gauss(50 - i % 5, 1):.3f}" for i in range(300))]
    p = show(rows, x="step")
    assert [g["name"] for g in p["groups"]] == ["S", "M", "L", "XL", "XXL"] and p["x"]["places"] == ["Step 1", "Step 2", "Step 10"]
    assert [g["name"] for g in show(rows, where=[["press", "in", ["XL", "S"]]])["groups"]] == ["S", "XL"]
    assert [g["name"] for g in show([f"{i % 12 + 1},{r.gauss(50 - i % 12, 1):.3f}" if i >= 0 else "press,hardness" for i in range(-1, 240)])["groups"]] == [str(i) for i in range(1, 13)]


def test_marked_readings_stand_where_the_picture_has_them(tmp_path, duckdb):
    f = tmp_path / "lots.csv"
    f.write_text("\n".join([*_lots(), "L900,P9,,B1,88"]) + "\n")
    draw, marked = _drawing(f, tmp_path / "home")
    for x in ("when", "batch", None):
        d = {"x": x} if x else {}
        p = draw(**d)
        got = marked(p, x == "when", **d, where=[["press", "in", ["P2", "P9"]]])
        assert {g["name"]: n for g, n in zip(p["groups"], got["n"])} == {"P1": 0, "P2": 100, "P3": 0, "P4": 0, "P9": 1}
        assert len(got["points"]) == 101
        there = [tuple(q[:3]) for q in got["points"] if q[0] is not None]
        assert len(there) == {"when": 100, "batch": 101, None: 0}[x] and set(there) <= _dots(p)


def test_odd_columns_of_a_parquet_file(tmp_path, duckdb):
    f = tmp_path / "odd.parquet"
    duck.query(f"""COPY (SELECT i % 2 = 0 AS yes, (i % 5 / 10)::FLOAT AS dose, 'P' || (i % 3) press, 90 + hash(i) % 100 / 50 AS hardness, 1 AS file_row_number, 'x' AS "mentat row" FROM range(600) t(i)) TO {duck.text(f)} (FORMAT parquet)""", write=f)
    draw, marked = _drawing(f, tmp_path / "home")
    for x, places in (("yes", ["false", "true"]), ("dose", ["0.0", "0.1", "0.2", "0.3", "0.4"])):
        p = draw(x=x)
        assert p["x"]["places"] == places and len(p["dots"]) == 3 * 600
        assert {tuple(q[:3]) for q in marked(p, False, x=x)["points"]} == _dots(p)
