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


def _exe(monkeypatch, tmp_path, script):
    exe = tmp_path / "exe"
    exe.write_text("#!/usr/bin/env python3\n" + script)
    exe.chmod(0o755)
    monkeypatch.setattr(winsql, "_WINDOWS", str(exe))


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


def test_everyday_unicode_and_replacing_an_old_file(monkeypatch, tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "lots.csv").write_text("old\n")
    head = '{"account":"CORP\\\\ana","database":"Factory","writes":false,"columns":[{"name":"note \\ud83d\\ude00","kind":"nvarchar(20)","error":"","said":""}]}'
    table = _read(monkeypatch, tmp_path, "SELECT N'Prüfgerät 晶圆 😀' AS [note 😀] FROM lots WHERE lot = @lot",
                  head=head, out='"Prüfgerät 晶圆 😀"\n', err="ROWS 1\nDONE\n", inputs={"lot": "晶圆-1"})
    assert table.columns == {"note 😀": "nvarchar(20)"} and table.file.read_text(encoding="utf-8") == '"note 😀"\n"Prüfgerät 晶圆 😀"\n'


def test_account_and_a_slow_open(monkeypatch, tmp_path):
    _exe(monkeypatch, tmp_path, "import sys\nsys.stdout.write('CORP\\\\ana')\n")
    assert winsql.account() == "CORP\\ana"
    _exe(monkeypatch, tmp_path, f"import json, sys, time\nsys.stdin.readline()\ntime.sleep(0.3)\nprint({json.dumps(HEAD)!r}, flush=True)\n"
         "sys.stdin.readline()\nsys.stdout.buffer.write('1,\"ok\"\\n\\uffff\\uffff'.encode())\nsys.stderr.write('ROWS 1\\nDONE\\n')\n")
    table = winsql.read(FACTORY, "SELECT a, b FROM lots", tmp_path / "lots.csv")
    assert table.rows == 1 and table.account == "CORP\\ana"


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
    ({"head": HEAD, "out": "1,2\n", "err": "ROWS 5000\nODD\n", "code": 2}, ReadError, "^A text holds .* its column out"),
    ({"head": HEAD, "out": "1,2\n", "err": "ROWS 1\nDONE\n", "end": False}, ReadError, "broke off before all rows"),
    ({"head": HEAD, "out": "1,2\n", "err": "ROWS 5000\n"}, ReadError, "broke off before all rows"), ({"head": HEAD, "out": "1,2\n", "err": "ROWS 1\nDONE\n", "code": 1}, ReadError, "broke off"),
    ({"head": {**HEAD, "columns": [{"name": "", "kind": "", "error": "208", "said": "Invalid object name 'x'."}]}}, ReadError, "no table x in Factory"),
    ({"head": {**HEAD, "columns": HEAD["columns"][:1] * 2}}, ReadError, "Two columns"),
    ({"head": '{"account":"CORP', "code": 1}, ReadError, "broke off before all rows"),
    ({"err": 'ERROR {"step":"open"\n', "code": 2}, ReadError, "broke off before all rows"),
    ({"err": "ERROR Access denied by policy\n", "code": 1}, winsql.NoSignIn, "didn't start.*Access denied by policy"),
    ({"head": '{"account":"CORP\\\\a","database":"F","writes":false,"columns":[{"name":"\\ud800","kind":"int","error":"","said":""}]}'}, ReadError, "^Column 1 .*name"),
    ({"head": HEAD, "err": _error(18456, "Login failed for user 'NT AUTHORITY\\ANONYMOUS LOGON'.", level=14), "code": 2}, ReadError, r"^sql01 says: Login failed for user 'NT AUTHORITY\\ANONYMOUS LOGON'")])
def test_what_went_wrong(monkeypatch, tmp_path, answer, kind, words):
    with pytest.raises(kind, match=words) as e:
        _read(monkeypatch, tmp_path, **answer)
    assert type(e.value) is kind and str(e.value).encode() and not (tmp_path / "out" / "lots.csv").exists()


def test_when_the_file_can_not_be_written(monkeypatch, tmp_path):
    (tmp_path / "out" / "lots.csv").mkdir(parents=True)
    with pytest.raises(ReadError, match="lots.csv") as e:
        _read(monkeypatch, tmp_path, **TWO)
    assert "broke off" not in str(e.value)


def test_a_long_query_can_be_stopped(monkeypatch, tmp_path):
    for options, words in (({"stopped": lambda: True}, "stopped"), ({"timeout": 0.1}, "took over")):
        start = time.monotonic()
        with pytest.raises(ReadError, match=words):
            _read(monkeypatch, tmp_path, head=HEAD, slow=1, **options)
        assert time.monotonic() - start < 4  # it ended by itself, before it is killed
    _exe(monkeypatch, tmp_path, "import sys, time\nsys.stdin.readline()\ntime.sleep(10)\n")
    start = time.monotonic()
    with pytest.raises(ReadError, match="stopped"):
        winsql.read(FACTORY, "SELECT 1 a", tmp_path / "x.csv", stopped=lambda: True)
    assert time.monotonic() - start < 4


def test_stderr_held_open_after_the_helper_ended(monkeypatch, tmp_path):
    _exe(monkeypatch, tmp_path, "import subprocess, sys\nsubprocess.Popen([sys.executable, '-c', 'import time; time.sleep(9)'], close_fds=False)\nsys.exit(1)\n")
    start = time.monotonic()
    with pytest.raises(ReadError):
        winsql.read(FACTORY, "SELECT 1 a", tmp_path / "x.csv", timeout=0.2)
    assert time.monotonic() - start < 6
    _exe(monkeypatch, tmp_path, "import subprocess, sys\nsys.stdout.write('CORP\\\\ana')\nsys.stdout.flush()\n"
         "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(9)'], stdout=subprocess.DEVNULL, close_fds=False)\n")
    start = time.monotonic()
    assert winsql.account() == "CORP\\ana" and time.monotonic() - start < 6


def test_a_slow_listener_and_many_open_files(monkeypatch, tmp_path):
    err = "".join(f"ROWS {n}\n" for n in range(1, 60)) + "DONE\n"
    assert _read(monkeypatch, tmp_path, head=HEAD, out="1,2\n", err=err, say=lambda n: time.sleep(0.05)).rows == 59
    import resource  # not on Windows
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    if hard != resource.RLIM_INFINITY and hard < 1300:
        pytest.skip("this computer lets a program open too few files")
    resource.setrlimit(resource.RLIMIT_NOFILE, (max(soft, 1300), hard))
    files = [os.open(os.devnull, os.O_RDONLY) for _ in range(1100)]
    try:
        assert _read(monkeypatch, tmp_path, **TWO).rows
    finally:
        for f in files:
            os.close(f)
        resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))


def test_an_odd_answer_ends_the_helper_at_once(monkeypatch, tmp_path):
    _exe(monkeypatch, tmp_path, "import sys\nsys.stdin.readline()\nprint('{}', flush=True)\nsys.stdin.readline()\n")
    start = time.monotonic()
    with pytest.raises(ReadError, match="broke off"):
        winsql.read(FACTORY, "SELECT 1 a", tmp_path / "x.csv", timeout=30)
    assert time.monotonic() - start < 5


def test_nothing_starts_for_what_can_not_work(monkeypatch, tmp_path):
    for sql, where in (("DELETE lots", FACTORY), ("SELECT 1 a; SELECT 2 b", FACTORY), ("SELECT N'\ud800' AS a", FACTORY), ("SELECT 1 a", Address("snowflake", "a-b", "x"))):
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
    assert text.index("$watch = [PowerShell]") < text.index("$con.Open()")
