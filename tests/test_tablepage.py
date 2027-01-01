"""A data file as a table on mentat's page (src/mentat/tablepage.py), and the DuckDB that stays open for it."""
import json
import os
import sys

import pytest
from test_agent import FakeUI

from mentat import agent, tablepage
from mentat.erg import data, demo, duck

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


class UI(FakeUI):
    def emit(self, m):
        self.sent.append(json.loads(json.dumps(m)))


@pytest.fixture(name="ask")
def _ask(tmp_path, monkeypatch, duckdb):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    root = tmp_path / "p"
    root.mkdir()
    (root / "tablets.csv").write_text(demo.rows())
    a = agent.Agent(root, "m", UI())

    def ask(kind, path="tablets.csv", **more):
        a.ui.sent = []
        tablepage.message(a.ui, a, None, {"type": kind, "id": "p-1", "path": path, **more})
        [got] = a.ui.sent
        assert got.pop("id") == "p-1" and got.pop("type") == {"table_open": "table_shown", "table_rows": "table_part", "table_bars": "table_counts"}[kind]
        return got
    ask.root = root
    yield ask
    tablepage._rest()


def rows(ask, path, first, last, *columns):
    return ask("table_rows", path, was=ask("table_open", path)["stamp"], **{"from": first, "to": last, "columns": list(columns)})


def test_it_says_what_is_in_the_columns_and_gives_the_rows_that_are_asked_for(ask):
    got = ask("table_open")
    lines = [line.split(",") for line in demo.rows().splitlines()]
    assert got["rows"] == len(lines) - 1 and [c["name"] for c in got["columns"]] == lines[0] and {c["kind"] for c in got["columns"]} == {"words", "number", "time"}
    part = rows(ask, "tablets.csv", 100, 103, 0, 2)
    assert part == {"rows": [[r[0], r[2]] for r in lines[101:104]], "void": []}
    assert len(rows(ask, "tablets.csv", len(lines) - 3, len(lines) + 90, 0)["rows"]) == 2  # no more than there are
    assert ask("table_open", was=got["stamp"]) == {"same": True}


def test_a_cell_that_counts_as_empty_says_what_the_file_has(ask):
    (ask.root / "odd.csv").write_text("lot,mg\n" + "".join(f"L{i},{-999 if i in (4, 9, 40) else 100 + i * 37 % 80 / 10}\n" for i in range(80)) + "L80,\n")
    assert "-999" in ask("table_open", "odd.csv")["notes"][0]
    got = rows(ask, "odd.csv", 0, 81, 0, 1)
    assert got["void"] == [[i, 1, "-999.0"] for i in (4, 9, 40)] and [i for i, r in enumerate(got["rows"]) if r[1] is None] == [4, 9, 40, 80]


@pytest.mark.parametrize("name", ['a "b"', "x\n.shell touch hit\n", "x';\n.shell touch hit\n--", "\x03\n.shell touch hit", "file_row_number", "mentat row", "c1", "n", "raw0", "[a]*?"])
def test_any_name_of_a_column_is_only_a_name(ask, name):
    (ask.root / "odd.csv").write_text('"' + name.replace('"', '""') + '",b\n' + "".join(f"{-999 if i in (3, 9, 40) else 100 + i * 37 % 80 / 10},t{i}\n" for i in range(90)), newline="")
    shown = ask("table_open", "odd.csv")
    assert rows(ask, "odd.csv", 7, 9, 0, 1)["rows"] == [["101.9", "t7"], ["105.6", "t8"]] and len(shown["columns"]) == 2
    assert rows(ask, "odd.csv", 3, 4, 1, 0)["void"] == ([] if "number" in name else [[0, 1, "-999.0"]])  # so its name was in the question too, a number of a thing has no placeholders
    assert not list(ask.root.rglob("hit")) and not os.path.exists("hit")


def test_a_long_cell_is_cut_and_every_letter_of_a_short_one_comes(ask):
    (ask.root / "odd.csv").write_text('a,b\n"' + "x" * 5000 + '",1\n"two\nlines, ""é"" \U0001f600",2\n"[{""mentat done"":1}]",3\n')
    assert [r[0] for r in rows(ask, "odd.csv", 0, 3, 0)["rows"]] == ["x" * tablepage.LONG, 'two\nlines, "é" \U0001f600', '[{"mentat done":1}]']


def test_another_version_of_the_file_gives_no_rows_of_the_old_one(ask):
    was = ask("table_open")["stamp"]
    p = ask.root / "tablets.csv"
    p.write_text("a,b\n1,2\n3,4\n")
    assert ask("table_rows", was=was, **{"from": 0, "to": 2, "columns": [0]}) == {"changed": True}
    assert rows(ask, "tablets.csv", 0, 2, 0, 1)["rows"] == [["1", "2"], ["3", "4"]]


@pytest.mark.parametrize("more", [{"from": 0, "to": 5000}, {"from": 5, "to": 5}, {"from": -1}, {"from": "0"}, {"from": True}, {"columns": []}, {"columns": [99]}, {"columns": [-1]}, {"columns": ["0"]}, {"columns": [0] * 999}, {"columns": None}])
def test_what_is_no_part_of_the_table_is_refused(ask, more):
    got = ask("table_rows", was=ask("table_open")["stamp"], **{"from": 0, "to": 9, "columns": [0], **more})
    assert set(got) == {"why"}


def test_a_file_outside_the_project_or_without_a_table_says_why(ask, tmp_path):
    (tmp_path / "other.csv").write_text("a\n1\n")
    (ask.root / "empty.csv").write_text("")
    for path in (str(tmp_path / "other.csv"), "../other.csv", "gone.csv", "empty.csv"):
        assert set(ask("table_open", path)) == {"why"}


def test_one_duckdb_stays_open_and_ends_by_itself(ask, monkeypatch):
    rows(ask, "tablets.csv", 0, 5, 0)
    one = tablepage._shown.cells
    rows(ask, "tablets.csv", 50, 55, 1)
    assert tablepage._shown.cells is one and one._run.poll() is None
    place = one._tmp.name
    (ask.root / "b.csv").write_text("a\n1\n")
    rows(ask, "b.csv", 0, 1, 0)
    assert one._run.poll() is not None and not os.path.exists(place)
    tablepage._rest()
    assert tablepage._shown.cells is None and rows(ask, "b.csv", 0, 1, 0)["rows"] == [["1"]]


def test_a_duckdb_that_ended_is_started_again(ask):
    rows(ask, "tablets.csv", 0, 1, 0)
    tablepage._shown.cells._run.kill()
    tablepage._shown.cells._run.wait()
    assert len(rows(ask, "tablets.csv", 0, 1, 0)["rows"]) == 1


def test_the_kept_duckdb_reads_nothing_else_and_stops_when_it_takes_too_long(ask, tmp_path):
    (tmp_path / "other.csv").write_text("a\n1\n")
    t = data.table(ask.root / "tablets.csv", tmp_path / "home")
    kept = duck.Kept(t.files, [f"CREATE TEMP VIEW t AS SELECT * FROM {t.as_is};"])
    assert kept.ask("SELECT count(*) AS n FROM t; SELECT 1 AS x WHERE false") == [[{"n": t.rows}], []]
    for bad in ("SELECT 1;\n.shell ls", "SELECT 'é'"):
        with pytest.raises(ValueError):
            kept.ask(bad)
    with pytest.raises(duck.DataError, match="(?i)permission|not allowed|disabled"):
        kept.ask(f"SELECT * FROM read_csv('{tmp_path / 'other.csv'}')")
    slow = duck.Kept(t.files, [])
    with pytest.raises(duck.DataError, match="stopped"):
        slow.ask("SELECT count(*) AS n FROM range(100000000000) a", timeout=0.5)
    assert slow._run.poll() is not None
