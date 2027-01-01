"""A JMP table as mentat's charts and its model see it (src/mentat/erg/data.py). The files are made byte by byte in test_erg_jmp.py."""
import random
import shutil
import struct
import sys

import pytest
from test_agent import FakeUI
from test_erg_jmp import NONE, fixed, listed, numbers, prop, small, table, text

from mentat import agent
from mentat.erg import chart, data, duck, jmp, layout, tool

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
SCRIPT = 'Fit(Open Database("DSN=fab;UID=me;PWD=hunter2", "SELECT a FROM t"));'


def scripts(*all_of_them: str) -> tuple:
    return 3, struct.pack("<H", len(all_of_them)) + b"".join(b"\3" + struct.pack("<I", len(s)) + s.encode() for s in all_of_them)


@pytest.fixture
def read(tmp_path, duckdb):
    def go(content: bytes, name="lots.jmp") -> data.Table:
        (tmp_path / name).write_bytes(content)
        return data.table(tmp_path / name, tmp_path / "home")
    return go


def values(t, column):
    return [r["v"] for r in duck.query(f"SELECT {duck.name(column)} v FROM {t.rows_sql}", t.files)[0]]


def test_a_jmp_table_opens_like_a_csv(read, tmp_path):
    t = read(table(4, listed("tool", [1, 0, 255, 1], ["B", "A"]), numbers("nm", [1.5, NONE, 2, 3], said=prop('Units("nm")')), small("n", [5, 6, 7, -127], 1),
                   numbers("day", [jmp.EPOCH + 86400.0 * i for i in range(4)], 0x65), numbers("at", [jmp.EPOCH + 3600.0 * i for i in range(4)], 0x69)))
    assert {k: c.says() for k, c in t.columns.items()} == {
        "tool": "category: A, B, 1 empty", "nm": "number, 1.5 to 3 nm, 1 empty", "n": "whole number, 5 to 7, 1 empty, ordinal in JMP",
        "day": "time, 1970-01-01 to 1970-01-04", "at": "time, 1970-01-01 to 1970-01-01 03:00:00"}
    assert values(t, "tool") == ["A", "B", None, "A"] and not t.notes and not t.holds
    assert "2.25" in chart.answer(tmp_path / "lots.jmp", {"chart": "bar", "x": "tool", "y": "nm"}, tmp_path / "home").text()
    assert not list((tmp_path / "home").rglob("raw.parquet"))


def test_values_that_jmp_counts_as_missing_are_empty_and_told(read):
    t = read(table(5, numbers("nm", [1.5, -999, 9999, -999, 2.5], said=prop("Missing Value Codes({-999, 9999})")), small("n", [0, 1, 2, 0, 3], 1, said=prop("Missing Value Codes({0})")),
                   fixed("lot", ["A", "?", "B", "A", ""], 1, said=prop('Missing Value Codes({"?"})')), numbers("plain", [-999, 1, 2, 3, 4]), numbers("none", [1, 2, 3, 4, 5], said=prop("Missing Value Codes({7})"))))
    assert values(t, "nm") == [1.5, None, None, None, 2.5] and values(t, "n") == [None, 1, 2, None, 3]
    assert values(t, "lot") == ["A", None, "B", "A", None] and values(t, "plain")[0] == -999
    assert t.notes == ["nm: 3 of its values are -999 or 9999, which JMP counts as missing, so they count as empty", "n: 2 of its values are 0, which JMP counts as missing, so they count as empty",
                       "lot: 1 of its values is ?, which JMP counts as missing, so it counts as empty"]


@pytest.mark.parametrize("said", ["Missing Value Codes({-999, x})", 'Missing Value Codes({"-999"})', "Missing Value Codes({})", "Missing Value Codes({-999)", "Missing Value Codes({1e999})",
                                  'Set Property("Missing Value Codes", {-999})', "missing value code({-999})"])
def test_codes_that_cannot_be_read_change_nothing_and_are_told(read, said):
    t = read(table(2, numbers("nm", [-999, 1], said=prop(said))))
    assert values(t, "nm") == [-999, 1] and "couldn't read which" in t.notes[0]


def test_the_order_and_kind_that_somebody_chose_in_jmp(read):
    order = 'Value Order({Custom Order({"soft", "firm", "hard"}), Common Order(0), Numerical Order(0)})'
    t = read(table(4, fixed("feel", ["hard", "firm", "soft", "new"], 4, said=prop(order)), fixed("size", ["low", "medium", "high", "low"], 6, said=prop('Value Order({"high", "medium", "low"})')),
                   bytes_with_kind(numbers("press", [1, 2, 3, 1]), "press", 2), bytes_with_kind(numbers("dose", [0.5, 1, 2.5, 1]), "dose", 1), numbers("x", [1, 2, 3, 4])))
    assert t.columns["feel"].values == ["soft", "firm", "hard", "new"] and t.columns["feel"].use == "ordered"
    assert t.columns["size"].values == ["high", "medium", "low"] and not t.notes
    assert [t.columns[c].jmp for c in ("press", "dose", "x")] == ["nominal", "ordinal", "continuous"] and t.columns["press"].says() == "whole number, 1 to 3, nominal in JMP"
    assert layout.read(t, lambda sql: duck.query(sql, t.files)).coded == ["press", "dose", "x"]


def bytes_with_kind(column: bytes, name: str, kind: int) -> bytes:
    at = 2 + len(name) + 1
    return column[:at] + bytes([kind]) + column[at + 1:]


def test_jmps_row_marks_are_no_cause(read):
    """Rows are often excluded because their readings are bad."""
    dice, marks = random.Random(1), b"".join(bytes([0, 0, 0, 0, 2 * (i % 10 == 0), 0, 0, 0]) for i in range(200))
    t = read(table(200, text("press", [f"P{i % 3}" for i in range(200)]), numbers("nm", [dice.gauss(0, 1) + 9 * (i % 10 == 0) for i in range(200)]), about=[(16, marks)]))
    assert jmp.MARK in t.columns and "20 rows are marked" in t.notes[0]
    found = layout.read(t, lambda sql: duck.query(sql, t.files))
    assert jmp.MARK not in found.steps + found.coded + found.numbers


def test_the_model_reads_what_jmp_keeps_without_passwords(tmp_path, duckdb, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    place = tmp_path / "p"
    place.mkdir()
    (place / "lots.jmp").write_bytes(table(3, numbers("a", [1, 2, 3]), numbers("b", [2, 4, 6], said=prop("Formula(:a * 2)")), about=[scripts(SCRIPT)]))
    ws = agent.Agent(place, "m", FakeUI()).ws
    said = ws.read_file("lots.jmp")
    assert "3 rows, 2 columns" in said and "b: Formula(:a * 2)" in said and tool.BESIDE in said and "Open Database" in said and "hunter2" not in said
    listed_columns = ws.chart("lots.jmp")
    assert "1 formula and 1 script or variable." in listed_columns and "hunter2" not in listed_columns
    assert ws.outline("lots.jmp") == said
    (place / "alias.txt").symlink_to("lots.jmp")
    for name in ("alias.txt", "lots.jmp/", "lots.jmp/."):
        assert "hunter2" not in ws.read_file(name) + ws.outline(name)
    for which in (shutil.which, lambda name: None):  # with ripgrep and without
        monkeypatch.setattr(shutil, "which", which)
        assert "hunter2" not in ws.search("PWD")
    before = (place / "lots.jmp").read_bytes()
    assert "can't write" in ws.write_file("lots.jmp", "a\n1\n") and "can't write" in ws.write_file("new.jmp", "a\n1\n") and (place / "lots.jmp").read_bytes() == before
    (place / "bad.jmp").write_bytes(b"no table")
    assert ws.read_file("bad.jmp").startswith("error: [fix-arg] bad.jmp can't be read")


def test_a_wide_table(read):
    t = read(table(2, *(numbers(f"a longer name of a column {i}", [i, i + 0.5], said=prop("Missing Value Codes({-9})")) for i in range(1500))))
    assert len(t.columns) == 1500 and values(t, "a longer name of a column 1499") == [1499, 1499.5]


def test_a_table_without_rows(read):
    with pytest.raises(duck.DataError, match="lots.jmp has no rows"):
        read(table(0, numbers("a", [])))


def test_what_concerns_the_whole_table_is_told_first(read):
    marks = b"".join(bytes([0, 0, 0, 0, flag, 0, 0, 0]) for flag in (0, 2))
    t = read(table(2, *(numbers(f"took {i}", [i, 90], 0x6B) for i in range(9)), numbers("nm", [-9, 1], said=prop("Missing Value Codes({-9})")), about=[(16, marks)]))
    assert "1 rows are marked" in t.notes[0] and t.notes[1].startswith("nm: 1 of its values")


def test_a_unit_from_jmp_makes_no_group_and_a_foreign_order_none(read):
    t = read(table(4, numbers("pressure", [99.5, 100, 101, 100], said=prop('Units("kPa")')), fixed("feel", ["soft", "hard", "soft", "hard"], 4, said=prop('Value Ordering({"Soft", "Hard"})')),
                   fixed("size", ["b", "a", "b", "a"], 1, said=prop('Value Ordering({"b", "a"})'))))
    assert "pressure" not in layout.read(t, lambda sql: duck.query(sql, t.files)).coded and t.columns["pressure"].unit == "kPa"
    assert not t.columns["feel"].ranked and t.columns["size"].values == ["b", "a"]


def test_a_code_named_like_a_key_keeps_the_other_missing_codes(read):
    t = read(table(3, fixed("kind", ["Token", "N/A", "Normal"], 6, said=prop('Missing Value Codes({"Token", "N/A"})')),
                   fixed("plain", ["N/A", "Normal", "Normal"], 6, said=prop('Missing Value Codes({"N/A"})'))))
    assert values(t, "kind") == [None, None, "Normal"] and values(t, "plain") == [None, "Normal", "Normal"]
