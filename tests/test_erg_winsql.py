"""Rows read as the Windows user (src/mentat/erg/winsql.py), with a stand-in for Windows' PowerShell. The real one: tests/winsql_check.py."""
import base64
import json
import os
import re
import time

import pytest

from mentat.erg import winsql
from mentat.erg.address import Address
from mentat.erg.readonly import ReadError

FACTORY = Address("sqlserver", "sql01", "Factory")
HEAD = {"account": "CORP\\ana", "database": "Factory", "writes": False, "columns": [{"name": "a", "kind": "int", "error": "", "said": ""}, {"name": 'b"', "kind": "nvarchar(9)", "error": "", "said": ""}]}
TWO = {"head": HEAD, "out": '1,"x""y"\n\uffff,"\uffff"\n2,""\n', "err": "ROWS 3\nDONE\n"}


def _error(number, said="", step="read", level=16):
    return "ERROR " + json.dumps({"step": step, "number": number, "class": level, "said": said}) + "\n"


def _read(monkeypatch, tmp_path, sql="SELECT a, b FROM lots", where=FACTORY, *, head=None, out="", err="", code=0, slow=0, end=True, **options):
    """What the stand-in was told, and what came of it."""
    fake = tmp_path / "bin"
    fake.mkdir(exist_ok=True)
    (fake / "exe").write_text(f"""#!/usr/bin/env python3
import json, sys, time
with open({str(fake / 'told')!r}, "w") as told:
    print(json.dumps(sys.argv[1:-1]), sys.stdin.readline(), sep="\\n", end="", file=told)
    head = {head!r}
    if head:
        print(head if isinstance(head, str) else json.dumps(head), flush=True)
        if isinstance(head, dict):
            print(sys.stdin.readline(), end="", file=told)
    out = {out!r} + ("\uffff\uffff" if {end!r} else "")
if {slow!r}:
    sys.exit(sys.stdin.read() and 9)
sys.stdout.buffer.write(out.encode())
sys.stderr.write({err!r})
sys.exit({code})
""")
    (fake / "exe").chmod(0o755)
    monkeypatch.setattr(winsql, "_WINDOWS", str(fake / "exe"))
    (tmp_path / "out").mkdir(exist_ok=True)
    try:
        return winsql.read(where, sql, tmp_path / "out" / "lots.csv", **options)
    finally:
        assert not [f for f in os.listdir(tmp_path / "out") if f != "lots.csv"]


def test_rows_and_who_read_them(monkeypatch, tmp_path):
    seen = []
    table = _read(monkeypatch, tmp_path, "SELECT a, b FROM lots WHERE lot IN (@lots)", **TWO, say=seen.append, inputs={"lots": ["L1", ""]})
    assert table.file.read_text() == '"a","b"""\n1,"x""y"\n,\n2,""\n' and table.file.stat().st_mode & 0o777 == 0o600
    assert (table.account, table.rows, table.writes, table.columns, seen) == ("CORP\\ana", 3, False, {"a": "int", 'b"': "nvarchar(9)"}, [3])
    options, asked, go = (tmp_path / "bin" / "told").read_text().splitlines()
    asked = [base64.b64decode(x).decode() for x in asked.split(" ")]
    assert "lots" not in options and asked[:2] == ["sql01", "Factory"] and go == "go"
    assert asked[4:] == ["no", "EXEC sys.sp_executesql @p0, @p1, @lots#1 = @p2, @lots#2 = @p3", "SELECT a, b FROM lots WHERE lot IN (@lots#1, @lots#2)", "@lots#1 varchar(8000), @lots#2 varchar(8000)", "L1", ""]


def test_one_missing_value_alone_is_still_a_row(monkeypatch, tmp_path):
    table = _read(monkeypatch, tmp_path, head={**HEAD, "columns": HEAD["columns"][:1]}, out="\uffff\n", err="ROWS 1\nDONE\n")
    assert table.file.read_text() == '"a"\n""\n'


def test_a_mark_on_the_border_of_two_reads():
    class Out:
        def __init__(self, parts):
            self.parts = parts

        def read1(self, _):
            return self.parts.pop(0) if self.parts else b""
    import io
    every = 'é,"\uffff",\uffff\n"a\nb",\uffff,1\n\uffff\uffff'.encode()
    for at in range(len(every)):
        f = io.BytesIO()
        assert winsql._rows(Out([p for p in (every[:at], every[at:]) if p]), f, b"") and f.getvalue().decode() == 'é,,\n"a\nb",,1\n'


@pytest.mark.parametrize("answer, kind, words", [
    ({"head": "LIMITED", "code": 3}, winsql.Restricted, "restricted on this computer"),
    ({"err": "This program is blocked by group policy.", "code": 1}, winsql.NoSignIn, "didn't start.*blocked by group policy"),
    ({"err": _error(-2146893019, "chain", "open", 20), "code": 2}, winsql.Unproven, "can't prove that it is sql01"),
    ({"err": _error(18456, "Login failed", "open", 14), "code": 2}, ReadError, "doesn't let your Windows account in"),
    ({"err": _error(53, "network path", "open", 20), "code": 2}, ReadError, "sql01 doesn't answer"),
    ({"err": _error(-1, "instance", "open", 20), "code": 2}, ReadError, "sql01 doesn't answer"),
    ({"err": _error(4060, "Cannot open", "open", 11), "code": 2}, ReadError, "^Your Windows account can't open Factory"),
    ({"head": HEAD, "err": _error(229, "The SELECT permission was denied on the object 'lots'."), "code": 2}, ReadError, r"^CORP\\ana may not read lots"),
    ({"head": HEAD, "err": _error(8134, "Divide by zero."), "code": 2}, ReadError, "^sql01 says: Divide by zero"),
    ({"head": HEAD, "err": _error(10054, "reset", level=20), "code": 2}, ReadError, "broke off"),
    ({"head": HEAD, "err": "MANY\n", "code": 2}, ReadError, "more than one query"), ({"head": HEAD, "err": "ODD b\n", "code": 2}, ReadError, "^b holds"),
    ({"head": HEAD, "out": "1,2\n", "err": "ROWS 1\nDONE\n", "end": False}, ReadError, "broke off before all rows"),
    ({"head": HEAD, "out": "1,2\n", "err": "ROWS 5000\n"}, ReadError, "broke off before all rows"), ({"head": HEAD, "out": "1,2\n", "err": "ROWS 1\nDONE\n", "code": 1}, ReadError, "broke off"),
    ({"head": {**HEAD, "columns": [{"name": "", "kind": "", "error": "208", "said": "Invalid object name 'x'."}]}}, ReadError, "no table x in Factory"),
    ({"head": {**HEAD, "columns": HEAD["columns"][:1] * 2}}, ReadError, "Two columns")])
def test_what_went_wrong(monkeypatch, tmp_path, answer, kind, words):
    with pytest.raises(kind, match=words) as e:
        _read(monkeypatch, tmp_path, **answer)
    assert type(e.value) is kind and not (tmp_path / "out" / "lots.csv").exists()


def test_a_long_query_can_be_stopped(monkeypatch, tmp_path):
    for options, words in (({"stopped": lambda: True}, "stopped"), ({"timeout": 0.1}, "took over")):
        start = time.monotonic()
        with pytest.raises(ReadError, match=words):
            _read(monkeypatch, tmp_path, head=HEAD, slow=1, **options)
        assert time.monotonic() - start < 4  # it ended by itself, before it is killed


def test_nothing_starts_for_what_can_not_work(monkeypatch, tmp_path):
    for sql, where in (("DELETE lots", FACTORY), ("SELECT 1 a; SELECT 2 b", FACTORY), ("SELECT 1 a", Address("snowflake", "a-b", "x"))):
        with pytest.raises(ReadError):
            _read(monkeypatch, tmp_path, sql, where)
        assert not (tmp_path / "bin" / "told").exists()
    monkeypatch.setattr(winsql, "_WINDOWS", "/nowhere")
    monkeypatch.setenv("PATH", "")
    with pytest.raises(winsql.NoSignIn, match="Only a mentat in WSL"):
        winsql.read(FACTORY, "SELECT 1 a", tmp_path / "x.csv")
    monkeypatch.setattr(winsql, "_WINDOWS", str(tmp_path))
    with pytest.raises(winsql.NoSignIn, match="doesn't let mentat start"):
        winsql.read(FACTORY, "SELECT 1 a", tmp_path / "x.csv")


def test_the_helper_can_be_one_argument():
    text = winsql._HELPER.read_text(encoding="ascii")
    assert '"' not in text and len(text) < 30_000  # Windows takes 32,767 characters
    assert re.search(r"Integrated Security'\] = \$true", text) and "Commit" not in text and "Encrypt'] = $true" in text
