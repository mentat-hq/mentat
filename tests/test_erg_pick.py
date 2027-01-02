"""Filters before a source is read (src/mentat/erg/pick.py). tests/sqlserver_check.py asks a real SQL Server."""
import sys

import pytest

from mentat.erg import duck, pick, run
from mentat.erg.analysis import Bad

COLUMNS = {"lot": "varchar(20)", "nm": "decimal(9,3)", "weight": "real", "made": "datetime2(7)", "id]": "int", "blob": "varbinary(9)"}
KINDS = {"lot": "category", "nm": "number", "weight": "number", "made": "time", "id]": "number", "blob": "category"}


def around(*picks, snow=False, taken=(), kinds=KINDS):
    sql, given, left = pick.around("SELECT a ;\n", COLUMNS, [list(p) for p in picks], kinds, dict.fromkeys(taken), snow)
    return sql.partition("q WHERE ")[2], given, left


def test_which_queries_take_a_condition_around_them():
    for sql, word in (("select a from ( select top 3 b from t order by b ) x", ""), ("select a from t order by a", "order"), ("with x as ( select 1 ) select * from x", "with"), ("select top 5 a from t", "top"), ("select a from t with ( nolock )", ""),
                      ("select a from t union all select b from s", "union"), ("select a from t limit 5", "limit"), ("( select a from t )", "(")):
        assert pick.whole(sql.split()) == word, sql


def test_texts_are_the_databases_to_compare_and_an_empty_cell_is_none_of_them():
    assert around(["lot", "in", ["L1", "L2"]]) == ("(q.[lot] IN (@pick0))", {"pick0": ["L1", "L2"]}, [])
    assert around(["lot", "not in", ["L1"]], snow=True) == ('(q."lot" IS NULL OR q."lot" NOT IN (@pick0))', {"pick0": ["L1"]}, [])
    assert around(["lot", "in", ["", "L1"]], taken=["pick0"]) == ("(q.[lot] IN (@pick_0) OR q.[lot] IS NULL OR q.[lot] = '')", {"pick_0": ["L1"]}, [])
    assert around(["lot", "in", [""]])[:2] == ("(q.[lot] IS NULL OR q.[lot] = '')", {}) and around(["lot", "not in", [""]])[:2] == ("q.[lot] <> ''", {})


def test_numbers_and_times_go_out_wider_and_are_looked_at_again():
    sql, given, left = around(["nm", ">=", "1.5"], ["id]", "in", ["3", "7"]], ["weight", "=", "0.1"], ["made", "<=", "2026-01-31"])
    assert sql == "q.[nm] >= @pick0 AND q.[id]]] >= @pick1 AND q.[id]]] <= @pick2 AND q.[weight] >= @pick3 AND q.[weight] <= @pick4 AND q.[made] <= @pick5" and len(left) == 4
    assert str(given["pick5"]) == "2026-02-02 00:00:00" and float(given["pick3"]) < 0.1 < float(given["pick4"]) and len(given) == 6  # the server takes no input that isn't used
    assert around(["nm", "!=", "1"], ["blob", "=", "x"]) == ("", {}, [["nm", "!=", "1"], ["blob", "=", "x"]])  # nothing for the server
    assert around(["lot", ">=", "5"], kinds=KINDS | {"lot": "number"}) == ("", {}, [["lot", ">=", "5"]])  # a text that the file takes for a number
    assert around(["made", "<=", "9999-12-31"])[0] == ""
    assert around(["nm", "<=", "1e40"]) == ("", {}, [["nm", "<=", "1e40"]])
    assert len(around(["lot", "in", [f"L{i}" for i in range(5000)]])[1]["pick0"]) == 5000


def test_a_long_list_is_compared_here_as_a_short_one(duckdb, monkeypatch):
    column = lambda name: ("category", f'"{name}"')
    rows = lambda op, values: [r["a"] for r in duck.query(f"SELECT a FROM {pick.here([['a', op, values]], '(VALUES (NULL), (chr(39)), (chr(10)), (chr(26230)), (chr(120))) t(a)', column)} ORDER BY a NULLS FIRST")[0]]
    for more in ([], [f"long name {i}" for i in range(9000)]):
        assert rows("in", ["'", "晶", *more]) == ["'", "晶"] and rows("in", ["", "x", *more]) == [None, "x"]
        assert rows("not in", ["'", "x", "\n", *more]) == [None, "晶"] and rows("not in", ["", "x", *more]) == ["\n", "'", "晶"]
    asked = pick.here([["a", "in", ["x" * 30_000]]], "(VALUES ('x')) t(a)", column)
    monkeypatch.setattr(duck, "_lists", {})
    with pytest.raises(duck.DataError, match="is gone"):  # never an empty one
        duck.query(f"SELECT * FROM {asked}")


def test_what_does_not_fit_its_column():
    for p, said in ((["nm", "=", "x"], "nm is a number, and x"), (["made", ">=", "soon"], "Write it like 2026"), (["lot", "<=", "a"], "use = or != with it"), (["nm", "in", [""]], "nm is a number"),
                    (["made", "in", ["2026-01-01", "2026-01-01 10:00"]], "only days")):
        with pytest.raises(Bad, match=said):
            pick.check("t", [p], KINDS)
    pick.check("t", [["unknown", "=", "x"]], KINDS)


def test_what_a_person_types():
    f = {"tables": {"a": {"expect": {"lot": {"kind": "category"}, "made": {"kind": "time"}}}, "b": {"expect": {"lot": {"kind": "category"}}}, "c": {"from": {"table": "a"}}}}
    assert pick.typed(f, ["lot = L1, L2", "a/made>=today-3d", "b/Other x!=5"], lambda said: f"<{said}>") == {
        "a": [["lot", "in", ["L1", "L2"]], ["made", ">=", "<today-3d>"]], "b": [["lot", "in", ["L1", "L2"]], ["Other x", "not in", ["5"]]]}
    assert pick.told([["lot", "in", ["L1"]], ["nm", "<=", "5"]]) == "lot = L1 and nm <= 5" and pick.told([["lot", "not in", ["L1", "L2"]]]) == "lot is not L1 or L2"
    assert pick.typed(f, ["LOT=L1"], str)["b"] == [["LOT", "in", ["L1"]]]  # run.py takes the file's name for it
    for word, said in (("lot==L1", "more than one"), ("lot=L1 made>=today", "quotes of its own"), ("nm>5", "Use =, !=, >= or <=")):
        with pytest.raises(Bad, match=said):
            pick.typed(f, [word], str)


def test_which_column_a_name_means():
    assert [pick.source(w, ["N m", "Lot", "lot", "TOOL"]) for w in ("nm", "lot", "tool", "x")] == ["N m", "lot", "TOOL", None]
    assert pick.mine({"lot": {}, "cs": {}}, "LOT") == "lot" and pick.mine({"lot": {}}, "Tool") == "Tool"


@pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
def test_a_data_file_is_filtered_too(duckdb, tmp_path):
    (tmp_path / "d.csv").write_text("Lot,nm,made,Other\nL1,1.5,2026-01-01,x\nL2,2.5,2026-01-02,\nL3,,2026-01-03,y\nl1,9,2026-01-04,x\n")
    f = {"mentat": 1, "id": "a1b2c3d4e5", "version": 1, "name": "T", "tables": {"t": {"from": {"file": "d.csv"}, "expect": {"lot": {"kind": "category", "column": "Lot"}, "nm": {"kind": "number"}, "made": {"kind": "time"}}}},
         "charts": {"c": {"title": "C", "table": "t", "chart": {"chart": "bar", "x": "lot"}}}}
    for picks, lots in (([["lot", "in", ["L1", "L3"]]], "L1 L3"), ([["nm", "not in", ["1.5"]]], "L2 L3 l1"), ([["made", "<=", "2026-01-02"]], "L1 L2"), ([["Other", "in", [""]]], "L2"),
                        ([["Other", "in", ["x"]], ["nm", ">=", "2"]], "l1")):
        got = run.Run(tmp_path, tmp_path / "home").go(f, picks={"t": picks})
        assert " ".join(r["lot"] for r in duck.query(f"SELECT lot FROM {got.tables['t'].rows_sql} ORDER BY lot", got.tables["t"].files)[0]) == lots, picks
    assert "there is no column Othr. Did you mean Other" in str(run.Run(tmp_path, tmp_path / "home").go(f, picks={"t": [["Othr", "in", ["x"]]]}).wrong)
