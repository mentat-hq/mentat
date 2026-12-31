"""Wild readings and placeholders (src/mentat/erg/odd.py, missing.py): neither may hide a bad tool, and the answer says what was done."""
import datetime
import random
import sys

import pytest

from mentat.erg import chart, duck, missing, odd, stats

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


@pytest.fixture
def ask(tmp_path, duckdb):
    def asked(rows, **d):
        f = tmp_path / "t.csv"
        f.write_text("\n".join([",".join(rows[0]), *(",".join(map(str, r.values())) for r in rows)]) + "\n")
        return chart.answer(f, {"chart": "compare", "y": "y", "group": "tool"} | d if d.get("chart") != "why" else d, tmp_path / "home")
    return asked


def tools(seed=1, n=240, gap=-1.5):
    r = random.Random(seed)
    return [{"tool": f"T{i % 4}", "y": round(100 + gap * (i % 4 == 2) + r.gauss(0, 1), 3)} for i in range(n)]


def test_a_few_wild_readings_do_not_hide_a_bad_tool(ask):
    rows = tools()
    for i in (3, 40, 77, 121, 162, 200):
        rows[i]["y"] += 40
    found = ask(rows)
    assert found.head.startswith("T2 runs ") and "below every other tool" in found.head and found.test.p < 0.001
    assert found.more[1 + len(chart.pairs(found.test))].startswith("6 wild readings lie far from the rest of the same tool: ")
    assert "1 in T3" in "".join(found.more) and "With every reading in full the test gives p = " in "".join(found.more)
    assert sum(r["n"] for r in found.rows) == 240 and max(r["most"] for r in found.rows) > 135  # none left out


def test_wild_readings_on_one_tool_alone_make_no_difference_in_level(ask):
    rows = tools(5, 160, 0)
    for i in range(1, 160, 40):
        rows[i]["y"] += 40
    found = ask(rows)
    assert found.test.p >= 0.05 and "4 wild readings lie far from the rest of the same tool in T1." in "".join(found.more)
    assert found.head.endswith("T1 has 4 of the 4 wild readings, more than its share, so look at those too.")


def test_without_wild_readings_nothing_is_said_and_nothing_changes(ask):
    rows = tools()
    found, plain = ask(rows), {}
    for t in range(4):
        v = [r["y"] for r in rows if r["tool"] == f"T{t}"]
        m = sum(v) / 60
        plain[f"T{t}"] = 60, m, sum((x - m) ** 2 for x in v) / 59
    assert "wild" not in found.text() and found.test.p == pytest.approx(stats.welch(plain).p, rel=1e-6)


@pytest.mark.parametrize("draw", [lambda r: r.lognormvariate(0, 1), lambda r: r.lognormvariate(0, 0.5), lambda r: r.expovariate(1), lambda r: sum(r.random() < 0.01 for _ in range(30))])
def test_a_long_tail_or_a_rare_count_is_not_wild(ask, draw):
    r = random.Random(2)
    assert "wild" not in ask([{"tool": f"T{i % 2}", "y": round(draw(r), 4)} for i in range(400)]).text()


def test_an_empty_cell_beside_wild_readings_stays_empty(ask):
    rows = tools()
    for i in (3, 40, 77, 121, 162, 200):
        rows[i]["y"] += 40
    for i in range(1, 120, 4):
        rows[i]["y"] = ""
    found = ask(rows)
    assert found.head.startswith("T2 runs ") and {r["g"]: r["n"] for r in found.rows}["T1"] == 30 and found.test.counts["T1"] == 30


def test_a_step_called_9999_is_a_group(ask):
    r = random.Random(3)
    rows = [{"tool": step, "y": round(100 + 4 * (step == 9999) + r.gauss(0, 1), 2)} for step in [*range(100, 1300, 100), 9999] for _ in range(20)]
    assert ask(rows).head.startswith("Tool 9999 runs ")


def test_many_columns_with_placeholders_are_read_and_named(ask):
    r = random.Random(4)
    rows = [{"tool": f"T{i % 2}"} | {f"p{k}": -999 if i % 40 == k % 40 else round(r.gauss(5, 1), 3) for k in range(300)} for i in range(120)]
    said = "".join(ask(rows, y="p299", group="tool").more), "".join(ask(rows, y="p0", group="tool").more)
    assert "count as empty" in said[1] and "3 of its values are -999" in said[0] and "they count in full" in said[0]


def test_too_few_readings_to_call_one_wild(ask):
    rows = tools(3, 32)
    rows[1]["y"] += 60
    said = ask(rows).text()
    assert "Some readings in T1 lie far from the rest there, but under 20 readings are too few" in said and "wild readings lie" not in said


@pytest.mark.parametrize("extra", [{"unit": "lot"}, {"x": "day"}, {"x": "day", "unit": "reading"}])
def test_wild_readings_with_lots_and_within_days(ask, extra):
    r = random.Random(8)
    rows = [{"tool": f"T{t}", "lot": f"L{t}{d}", "day": f"2026-11-{d + 1:02}", "y": round(50 + d / 5 - 3 * (t == 1) + r.gauss(0, 1) + 90 * (d % 7 == t and w == 2), 2)} for d in range(20) for t in range(3) for w in range(6)]
    found = ask(rows, **extra)
    assert found.head.startswith("T1 runs ") and found.test.p < 0.01 and "wild readings lie far" in found.text()


@pytest.mark.parametrize("d", [{}, {"chart": "why", "y": "y"}])
def test_placeholders_count_as_empty_and_are_named(ask, d):
    r = random.Random(4)
    rows = [{"tool": f"T{t}", "y": round(100 - 2 * (t == 2) + r.gauss(0, 1), 3)} for t in r.choices(range(4), k=400)]
    clean = ask(rows, **d).head
    for i in range(0, 400, 50):
        rows[i]["y"] = -999 if i % 100 else 9999
    found = ask(rows, **d)
    assert found.head.split(" (")[0].split(" runs ")[0] == clean.split(" runs ")[0]
    assert "Note: y: 8 of its values are -999 or 9999, far from all others, which mostly stands for a missing value, so they count as empty." in found.more


@pytest.mark.parametrize("values", [[*range(9000, 10000), 9999], [*range(100), -999], [1, 2, 3, 999] * 20, [2 ** (i / 5) for i in range(60)] + [9999] * 3])
def test_a_real_reading_is_no_placeholder(ask, values):  # among others like it, only once, a code of its own, the end of a long tail
    assert "missing value" not in ask([{"tool": f"T{i % 2}", "y": v} for i, v in enumerate(values)]).text()


def test_agree_keeps_the_larger_p_and_no_gap_that_goes_the_other_way():
    one, other = stats.welch({"a": (30, 1.0, 1.0), "b": (30, 2.0, 1.0)}), stats.welch({"a": (30, 5.0, 1.0), "b": (30, 4.0, 1.0)})
    one.agree(other)
    assert one.pair("a", "b").p == 1.0
    assert -999 in missing.possible("-999", "4") and -999 not in missing.possible("-998", "4")


def test_two_tests_that_disagree_find_nothing():
    one, other = stats.welch({"a": (3000, 1.0, 1.0), "b": (3000, 1.2, 1.0)}), stats.welch({"a": (3000, 1.2, 1.0), "b": (3000, 1.0, 1.0)})
    assert one.p < 0.001
    one.agree(other)
    assert one.p == 1.0 and not one.clear()


def large(rows, ask, monkeypatch, **d):
    """The same comparison once as in a small file and once in the way of one with millions of rows."""
    small = ask(rows, **d)
    monkeypatch.setattr(odd, "SORTED", 100)
    monkeypatch.setattr(odd, "SAMPLE", 1000)
    monkeypatch.setattr(chart, "MOMENTS", 100)
    return small, ask(rows, **d)


@pytest.mark.parametrize("whole", [False, True])  # whole numbers: many equal readings on one place
def test_a_large_file_gets_the_same_answer_without_sorting_all_rows(ask, monkeypatch, whole):
    rows = tools(3, 4000, -0.3)
    for r in rows:
        r["y"] = round(r["y"]) if whole else r["y"]
    for i in range(5, 4000, 400):
        rows[i]["y"] += 60
    small, big = large(rows, ask, monkeypatch)
    assert big.head == small.head and big.table == small.table and "wild readings" in " ".join(big.more)
    assert big.test.p == pytest.approx(small.test.p, rel=0.5)


def test_millions_of_different_times_are_not_each_kept_in_memory(ask, monkeypatch):
    start = datetime.datetime(2026, 1, 1)
    rows = [r | {"made": start + datetime.timedelta(seconds=97 * i)} for i, r in enumerate(tools(4, 4000, -0.5))]
    small, big = large(rows, ask, monkeypatch, x="made")
    assert big.text() == small.text() and small.same == " within the same hour"


def test_places_in_a_large_file_keep_the_order(monkeypatch, duckdb):
    source = "(SELECT NULL x, y, 'a' g, NULL h, row_number() OVER () i FROM (VALUES (3), (1), (1), (1), (900), (NULL), (2)) t(y))"
    query = lambda sql: duck.query(sql)
    exact = duck.query(f"SELECT y FROM {odd.ranks(source, query)} ORDER BY y NULLS LAST")[0]
    monkeypatch.setattr(odd, "SORTED", 3)
    sql = odd.ranks(source, query)
    got = duck.query(f"SELECT y FROM {sql} ORDER BY y NULLS LAST")[0]
    assert exact[-1]["y"] is None and got[-1]["y"] is None and [r["y"] for r in got[:-1]] == sorted(r["y"] for r in got[:-1])


def test_a_few_rows_of_a_large_file_are_ranked_exactly(ask, monkeypatch):
    rows = [r | {"part": "rare" if i % 40 < 2 else "usual"} for i, r in enumerate(tools(6, 4000, -3))]
    for i in range(0, 4000, 400):
        rows[i]["y"] += 60
    small = ask(rows, where=[["part", "=", "rare"]])
    monkeypatch.setattr(odd, "SORTED", 1000)
    monkeypatch.setattr(odd, "SAMPLE", 20)
    assert ask(rows, where=[["part", "=", "rare"]]).text() == small.text() and "wild reading" in small.text()


def test_shared_times_of_a_large_file_are_counted_and_not_estimated(ask, monkeypatch):
    rows = [{"tool": f"T{i % 2}", "y": r["y"], "made": f"2026-01-01 {i // 2 // 60:02d}:{i // 2 % 60:02d}:00"} for i, r in enumerate(tools(7, 2000))]
    small = ask(rows, x="made")
    monkeypatch.setattr(chart, "MOMENTS", 100)
    monkeypatch.setattr(chart, "PART", 4)
    assert ask(rows, x="made").text() == small.text() and "all 2,000 readings" in small.text()
