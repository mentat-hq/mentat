"""The copy of a data file that charts read (src/mentat/erg/data.py): right numbers, made once, and gone when the file changes."""
import os
import sys
import time

import pytest

from mentat.erg import chart, data, duck

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


@pytest.fixture
def read(tmp_path, duckdb):
    def go(content, name="lots.csv", **more):
        (tmp_path / name).write_bytes(content if isinstance(content, bytes) else content.encode())
        return data.table(tmp_path / name, tmp_path / "home", **more)
    return go


def values(t, column):
    return [r["v"] for r in duck.query(f"SELECT {duck.name(column)} v FROM {t.rows_sql}", t.files)[0]]


def test_what_is_in_each_column(read):
    t = read("lot,tool,at,nm,n,none\n" + "".join(f"L{i},{'AB'[i % 2]},2026-11-{1 + i % 9:02},{i + 0.5},{i},\n" for i in range(60)) + "L60,,,,,\n")
    assert t.rows == 61 and not t.notes and {k: c.says() for k, c in t.columns.items()} == {
        "lot": "text, about 61 different", "tool": "category: A, B, 1 empty", "at": "time, 2026-11-01 to 2026-11-09, 1 empty",
        "nm": "number, 0.5 to 59.5, 1 empty", "n": "whole number, 0 to 59, 1 empty", "none": "category: always empty, 61 empty"}


def test_a_word_far_down_and_old_letters(read):
    t = read("k,v\n" + "a,1\n" * 30000 + "b,x1\n")
    assert t.rows == 30001 and values(t, "v")[-1] == "x1" and "stays text" in t.notes[0]
    late = read("k,v\n" + "a,\n" * 25000 + "b,1.5\n", "late.csv")
    assert late.columns["v"].says() == "number, 1.5 to 1.5, 25,000 empty"
    for letters in ("cp1252", "utf-16", "utf-8-sig"):
        t = read("Größe,v\n€Ä,1\n".encode(letters), f"{letters}.csv")
        assert list(t.columns) == ["Größe", "v"] and values(t, "Größe") == ["€Ä"]


def test_excel_writes_wide_letters_and_tabs(read):
    assert values(read("v\tk\n1,5\ta\n2,5\tb\n".encode("utf-16"), "unicode.txt"), "v") == [1.5, 2.5]


def test_a_damaged_letter_leaves_the_others(read):
    t = read("Größe,v\nÄ,1\n".encode() + b"\xff,2\n")
    assert list(t.columns) == ["Größe", "v"] and values(t, "Größe") == ["Ä", "\ufffd"] and "damaged" in t.notes[0]


def test_no_line_is_lost_to_a_hash_sign(read):
    assert read("k,v\n" + "a,1.5\n" * 20 + "#N/A,2.5\n" * 3).rows == 23
    with pytest.raises(duck.DataError, match="number of cells|cells, not"):
        read("k,v\n" + "a,1.5\n" * 20 + "# checked by QA\na,2\n", "remark.csv")


def test_excel_names_the_separator(read):
    assert values(read("sep=;\nv;k\n1,5;a\n"), "v") == [1.5]


def test_cells_between_semicolons(read):
    t = read("Export, line 3\na;b\n0,1;1,25\n0,2;1,26\n")
    assert values(t, "b") == [1.25, 1.26] and t.notes[0] == "the first line isn't part of the table and was left out"
    assert list(read('tool,"width (um; mean)"\nA,1.5\nB,2.5\n', "quoted.csv").columns) == ["tool", "width (um; mean)"]
    assert values(read("id,tags\n1,x;y\n2,y;z\n3,x;z\n", "tags.csv"), "tags") == ["x;y", "y;z", "x;z"]
    assert values(read("a;b\n0,5;1,25\n0,7;1,5\n", "comma.csv"), "a") == [0.5, 0.7]


def test_lines_above_the_names_and_no_names(read):
    t = read("Report of lot 7\n\na,b\n1,2\n3,4\n")
    assert list(t.columns) == ["a", "b"] and t.notes == ["the first 2 lines aren't part of the table and were left out"]
    assert read("A,1.5\nB,2.5\n", "none.csv").rows == 2 and read("L1,2026-01-01\nL2,2026-01-02\n", "dates.csv").rows == 2 and list(read("tool,shift\nA,B\n", "text.csv").columns) == ["tool", "shift"]


@pytest.mark.parametrize("content, name, why", [
    ("", "a.csv", "no rows"), ("a,b\n", "a.csv", "no rows"), ("a,b\n1,2\n3,4,5\n6\n", "a.csv", "same number of cells"),
    ("a,b\n" + "1,2\n" * 9 + "3,4,5\n", "a.csv", "same number of cells"),
    (bytes(range(256)) * 20, "a.csv", "isn't a text file"), ("x", "a.xlsx", "It works with .csv")])
def test_says_what_is_wrong_with_the_file(read, tmp_path, content, name, why):
    with pytest.raises(duck.DataError, match=why) as e:
        read(content, name)
    assert name in str(e.value) and len(str(e.value)) < 500
    assert not list((tmp_path / "home").glob("*"))


def test_one_copy_until_the_file_changes(read, tmp_path):
    said = []
    first = read("a\n1\n", say=said.append)
    at = os.stat(tmp_path / "lots.csv").st_mtime_ns
    os.utime(tmp_path / "lots.csv", ns=(at, at))
    assert data.table(tmp_path / "lots.csv", tmp_path / "home", say=said.append) == first and said == ["Reading lots.csv"]
    second = read("a\n1\n2\n")
    assert second.rows == 2 and [p.name for p in (tmp_path / "home").iterdir()] == [second.files[0].parent.name]


def test_old_copies_go_away(read, tmp_path):
    old, used = read("a\n1\n", "old.csv").files[0].parent, read("a\n1\n", "used.csv").files[0].parent
    long_ago = time.time() - 31 * 86400
    for place in (old, used):
        os.utime(place, (long_ago, long_ago))
    data.table(tmp_path / "used.csv", tmp_path / "home")  # a look counts as use
    (used / "about.json").touch()
    read("a\n1\n", "new.csv")
    assert not old.exists() and used.exists()


def test_the_copy_is_small(read, tmp_path):
    t = read("tool,nm\n" + "ETCH01,91.25\n" * 5000)
    assert t.files[0].stat().st_size < 5000
    assert duck.query(f"SELECT DISTINCT compression c FROM parquet_metadata({duck.file(t.files[0])})", t.files) == [[{"c": "ZSTD"}]]


def test_a_parquet_file_is_read_where_it_is(tmp_path, duckdb):
    f = tmp_path / "x.parquet"
    duck.query(f"COPY (SELECT * FROM (VALUES (1, 'nan'::DOUBLE, 'P1', TIMESTAMPTZ '2026-12-26 01:45:00-05'), (2, 2.5, 'P2', NULL)) t(id, v, press, \"at\")) TO {duck.text(f)} (FORMAT parquet)", write=f)
    t = data.table(f, tmp_path / "home")
    assert t.files == [f] and not list((tmp_path / "home").rglob("*.parquet")) and values(t, "v") == [None, 2.5]
    assert t.columns["at"].says() == "time, 2026-12-26 06:45:00 to 2026-12-26 06:45:00 UTC, 1 empty"


def test_a_wide_parquet_file(tmp_path, duckdb):
    f = tmp_path / "wide.parquet"
    duck.query([f"CREATE TEMP TABLE t{i} AS SELECT {','.join(f'1.5::DOUBLE AS a_measurement_with_a_long_name_{i}_{j}' for j in range(700))};" for i in range(4)]
               + [f"COPY (SELECT * FROM t0, t1, t2, t3) TO {duck.text(f)} (FORMAT parquet)"], write=f)
    t = data.table(f, tmp_path / "home")
    assert len(t.columns) == 2800 and len(t.rows_sql) < 500


def test_a_half_written_copy_is_made_again(read, tmp_path):
    place = read("a\n1\n").files[0].parent
    (place / "about.json").write_text("")
    assert data.table(tmp_path / "lots.csv", tmp_path / "home").rows == 1


def test_many_long_names(read):  # more than one SQL statement can hold
    names = [f"a_measurement_with_a_long_name_{i:04}" for i in range(1500)]
    t = read(",".join(names) + "\n" + ("1.5," * 1499 + "2\n") * 21 + "overload," * 1499 + "3\n")
    assert len(t.columns) == 1500 and t.columns[names[0]].kind == "number" and len(t.notes) == 1499


def test_a_file_that_changes_meanwhile_is_no_copy(read, tmp_path):
    def say(text):
        with (tmp_path / "lots.csv").open("a") as f:
            f.write("9\n")
    with pytest.raises(duck.DataError, match="changed while"):
        read("a\n1\n", say=say)
    assert not list((tmp_path / "home").glob("*/about.json"))


def test_signs_inside_the_cells_and_lines_with_notes(read):
    assert values(read("tool\tsteps\tyield\n" + "A\tpre;etch;clean\t94.5\nB\ta|b|c;d;e\t97\n" * 4, "tabs.tsv"), "yield") == [94.5, 97] * 4
    notes = "".join(f"# header {i}: line A\n" for i in range(10))
    for n, sign in enumerate(";,\t"):
        t = read(f"{notes}tool{sign}y\nA{sign}4.5\nB{sign}5.5\n", f"notes{n}.csv")
        assert values(t, "y") == [4.5, 5.5] and t.notes == ["the first 10 lines aren't part of the table and were left out"]
    t = read("# a\n# b\nMeasurement export\nlot;y\nL1;4,5\nL2;5,5\nL3;5,6\n", "title.csv")
    assert values(t, "y") == [4.5, 5.5, 5.6] and "first 3 lines" in t.notes[0]
    assert read("#id,x\n#1,5.5\n#2,6.5\n3,7.5\n4,8.5\n", "hash.csv").rows == 4
    assert list(read("#;y\n1;4,5\n2;5,5\n", "number.csv").columns) == ["#", "y"]
    said = "# Run on Dec 26, 2026\n# Checked by QA, fab 2\n"
    assert list(read(said + "tool,y\nA,4.5\nB,5.5\n", "commas.csv").columns) == ["tool", "y"]
    assert list(read("# Sample,Result\nA1,pass\nA2,fail\nA3,pass\n", "header.csv").columns) == ["# Sample", "Result"]
    assert list(read(said[22:] + "tool,y\nA,4.5\nB,5.5\n", "comma.csv").columns) == ["tool", "y"]
    assert list(read("# of units,y\n5,4.5\n6,5.5\n", "units.csv").columns) == ["# of units", "y"]
    assert list(read("tool\tsteps (pre; main)\tyield\n" + "A\tpre;etch\t94.5\nB\tpre;ash\t97\n" * 4, "title.tsv").columns) == ["tool", "steps (pre; main)", "yield"]


def test_long_whole_numbers_stay_exact(tmp_path, duckdb):
    f, small = tmp_path / "serials.parquet", tmp_path / "small.parquet"
    duck.query(f"COPY (SELECT * FROM (VALUES (123456789012345678::BIGINT, 10.5), (123456789012345679::BIGINT, 11.5)) t(serial_id, nm)) TO {duck.text(f)} (FORMAT parquet)", write=f)
    duck.query(f"COPY (SELECT * FROM (VALUES (1::BIGINT, 10.5), (2::BIGINT, 11.5)) t(serial_id, nm)) TO {duck.text(small)} (FORMAT parquet)", write=small)
    t, s = data.table(f, tmp_path / "home"), data.table(small, tmp_path / "home")
    ans = chart.answer(f, {"chart": "histogram", "y": "nm", "where": [["serial_id", "=", 123456789012345678]]}, tmp_path / "home")
    ans_small = chart.answer(small, {"chart": "histogram", "y": "nm", "where": [["serial_id", "=", 1]]}, tmp_path / "home")
    assert t.columns["serial_id"].values == ["123456789012345678", "123456789012345679"] and ans.table[1][:3] == ["all", "1", "10.5"]
    assert s.columns["serial_id"].values == ["1", "2"] and ans_small.table[1][:3] == ["all", "1", "10.5"]
