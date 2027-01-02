"""Reading data files with DuckDB (src/mentat/erg/duck.py): getting the program, and what a query may do."""
import hashlib
import io
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

from mentat import cli
from mentat.erg import duck

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


@pytest.fixture
def package(tmp_path, monkeypatch):
    """A made-up package; `put(script, bad_sha)` changes the program in it. Counts the downloads."""
    monkeypatch.setattr(duck.engine, "DIR", tmp_path / "engine")
    blob, asked = [b""], []

    def put(script, bad_sha=False):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("duckdb_cli/duckdb", script)
        blob[0] = out.getvalue()
        sha = "0" * 64 if bad_sha else hashlib.sha256(blob[0]).hexdigest()
        monkeypatch.setattr(duck, "BUILDS", {k: ("a/duckdb.whl", sha, len(blob[0])) for k in duck.BUILDS})

    def urlopen(url, timeout, context):
        asked.append(url)
        return io.BytesIO(blob[0])
    monkeypatch.setattr(duck.enginebuild.urllib.request, "urlopen", urlopen)
    put.asked = asked
    return put


OK = f"#!/bin/sh\necho 'v{duck.VERSION} (Name) abc'\n"


def test_fetched_once_and_told(package):
    package(OK)
    said = []
    duck.install(said.append)
    duck.install(said.append)
    assert duck.installed() and len(package.asked) == len(said) == 1 and "DuckDB" in said[0]
    assert [p.name for p in duck.program().parent.parent.iterdir()] == [duck.VERSION]  # no leftovers
    assert duck.state() == str(duck.program())


@pytest.mark.parametrize("script, bad_sha, why", [
    (OK, True, "checksum"), ("#!/bin/sh\necho 'libm.so.6: not found' >&2; exit 127\n", False, "libm"),
    ("#!/bin/sh\necho 'v1.0.0 (Old)'\n", False, "v1.0.0")])
def test_a_bad_download_installs_nothing(package, script, bad_sha, why):
    package(script, bad_sha)
    with pytest.raises(duck.DataError, match=why):
        duck.install()
    assert not duck.installed()


def test_without_internet_it_says_what_to_copy(package, monkeypatch):
    package(OK)
    monkeypatch.setattr(duck.enginebuild.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError("no network")))
    with pytest.raises(duck.DataError, match=r"no network.*Copy the folder .*/duckdb/2"):
        duck.install()


def test_doctor_names_it(capsys, monkeypatch):
    monkeypatch.setattr(cli, "_doctor_engine", lambda args: 0)
    cli.main(["doctor"])
    assert "DuckDB, for data files: comes with the first data file" in capsys.readouterr().out


def test_the_real_program(duckdb):
    assert duck.state() == str(duckdb)


# ---- queries ----

@pytest.fixture
def lots(tmp_path, duckdb):
    f = tmp_path / "lot's [1].csv"
    f.write_text("tool,nm\nA,1\nB,2.5\nA,\n")
    return f


def test_each_select_gives_its_rows(lots):
    a, b, c = duck.query(f"SELECT * FROM {duck.file(lots)}; SELECT 1 x WHERE false; SELECT 'nan'::DOUBLE n, 1e999::DOUBLE i, '}}]\n[' s", [lots])
    assert a == [{"tool": "A", "nm": 1}, {"tool": "B", "nm": 2.5}, {"tool": "A", "nm": None}]
    assert b == [] and c == [{"n": None, "i": None, "s": "}]\n["}]


def test_names_from_a_file_stay_names(lots):
    # Ctrl-C at a line's start ended the statement when the SQL came on stdin
    odd = [f"a\"b\n{c}\n.shell touch pwned\n;{c}SELECT 2; --'" for c in map(chr, range(1, 256))]
    got = duck.query(";".join(f"SELECT 7 {duck.name(o)}, {duck.text(o)} t" for o in odd))
    assert got == [[{o: 7, "t": o}] for o in odd]
    with pytest.raises(duck.DataError, match="NUL"):
        duck.name("a\0b")


@pytest.mark.parametrize("sql", [".shell touch {}", ["SELECT 1", ".shell touch {}"], [".once {}", "SELECT 1"], ["SELECT 1", "\n .shell touch {}"]])
def test_a_command_of_the_program_never_runs(tmp_path, duckdb, sql):
    made = tmp_path / "made"
    with pytest.raises(duck.DataError, match="starts with a dot"):
        duck.query([p.format(made) for p in ([sql] if isinstance(sql, str) else sql)])
    assert not made.exists()


@pytest.mark.parametrize("sql", ["SELECT 1;\n.shell touch {}", "/**/.shell touch {}", ";.shell touch {}", "\ufeff.shell touch {}", "\xa0.shell touch {}"])
def test_a_dot_further_on_is_only_wrong_sql(tmp_path, duckdb, sql):
    made = tmp_path / "made"
    with pytest.raises(duck.DataError):
        duck.query(sql.format(made))
    assert not made.exists()


def test_brackets_in_a_file_name_are_no_pattern(tmp_path, duckdb):
    odd, plain = tmp_path / "a[1]*.csv", tmp_path / "a1.csv"
    odd.write_text("v\n1\n")
    plain.write_text("v\n2\n")
    for files in ([odd], [odd, plain]):
        assert duck.query(f"SELECT v FROM {duck.file(odd)}", files) == [[{"v": 1}]]


@pytest.mark.parametrize("sql", ["SELECT * FROM '{other}'", "SELECT * FROM glob('/etc/*')", "COPY (SELECT 1) TO '{new}'", "SET threads=64",
                                 "SET enable_external_access=true", "INSTALL httpfs", "ATTACH '{new}' AS d"])
def test_only_the_named_files(lots, tmp_path, sql):
    other, new = tmp_path / "other.csv", tmp_path / "new"
    other.write_text("k\n1\n")
    with pytest.raises(duck.DataError, match="Permission Error|has been locked"):
        duck.query(sql.format(other=other, new=new), [lots])
    assert not new.exists()


def test_the_error_is_one_line(lots):
    with pytest.raises(duck.DataError) as e:
        duck.query(f"SELECT nmm FROM {duck.file(lots)}", [lots])
    assert "nmm" in str(e.value) and "\n" not in str(e.value) and "SELECT" not in str(e.value)
    lots.unlink()
    with pytest.raises(duck.DataError, match="isn't there any more"):
        duck.query("SELECT 1", [lots])
    with pytest.raises(duck.DataError, match="too many columns"):
        duck.query("SELECT " + "1," * 70_000)


def test_it_writes_only_where_told(lots, tmp_path):
    new = tmp_path / "copy.parquet"
    duck.query(f"COPY (FROM {duck.file(lots)}) TO {duck.text(new)} (FORMAT parquet, COMPRESSION zstd)", [lots], write=new)
    assert duck.query(f"SELECT count(*) n FROM {duck.file(new)}", [new]) == [[{"n": 3}]]


def test_a_killed_mentat_leaves_nothing_running(tmp_path, duckdb):
    home = duck.program().parent.parent
    code = ("import sys\nfrom pathlib import Path\nfrom mentat import engine\nfrom mentat.erg import duck\nengine.DIR = Path(sys.argv[1])\n"
            "duck.query('SELECT count(*) FROM range(100000000) a, range(100000) b')")
    parent = subprocess.Popen([sys.executable, "-c", code, str(home.parent)])
    children = Path(f"/proc/{parent.pid}/task/{parent.pid}/children")
    end = time.monotonic() + 20
    while not (child := children.read_text().split()) and time.monotonic() < end:
        time.sleep(0.02)
    time.sleep(0.3)
    parent.kill()
    parent.wait()

    def runs():
        try:
            return Path(f"/proc/{child[0]}/stat").read_text().split()[2] != "Z"
        except (FileNotFoundError, ProcessLookupError):  # gone, also when it goes between opening and reading
            return False
    while (alive := runs()) and time.monotonic() < end:
        time.sleep(0.02)
    assert not alive and list(home.glob(".tmp-*"))
    duck.query("SELECT 1")
    assert not list(home.glob(".tmp-*"))


def test_stop_and_time_limit_end_it(duckdb):
    long = "SELECT count(*) FROM range(100000000) a, range(100000) b"
    for how, why in ({"stopped": lambda: True}, "stopped"), ({"timeout": 0.3}, "minutes"):
        t = time.monotonic()
        with pytest.raises(duck.DataError, match=why):
            duck.query(long, **how)
        assert time.monotonic() - t < 5
    assert not list(Path(duck.program().parent.parent).glob(".tmp-*"))


def test_it_leaves_room_for_the_model(monkeypatch, duckdb):
    monkeypatch.setattr(duck, "limits", lambda: (1, 700))
    assert duck.query("SELECT current_setting('threads')::INT t, current_setting('memory_limit') m") == [[{"t": 1, "m": "667.5 MiB"}]]


def test_threads_and_memory(monkeypatch):
    monkeypatch.setattr(duck.os, "sched_getaffinity", lambda pid: range(24), raising=False)
    monkeypatch.setattr(duck.system, "detect_ram", lambda: 32.0)
    for free, want in ((30_000, 8192), (6000, 3000), (100, 512)):  # MB; the model may hold most of it
        monkeypatch.setattr(duck.Path, "read_text", lambda self, free=free: f"MemTotal: 1 kB\nMemAvailable: {free * 1024} kB\n")
        assert duck.limits() == (12, want)
