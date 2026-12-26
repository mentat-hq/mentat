"""Reading data files with DuckDB (src/mentat/erg/duck.py): getting the program, and what a query may do."""
import hashlib
import io
import sys
import zipfile

import pytest

from mentat import cli, offline
from mentat.erg import duck

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


@pytest.fixture
def package(tmp_path, monkeypatch):
    """A made-up package; `put(script, bad_sha)` changes the program in it. Counts the downloads."""
    monkeypatch.setattr(duck.engine, "DIR", tmp_path / "engine")
    monkeypatch.setattr(offline, "is_on", lambda: False)
    blob, asked = [b""], []

    def put(script, bad_sha=False):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("duckdb_cli/duckdb", script)
        blob[0] = out.getvalue()
        sha = "0" * 64 if bad_sha else hashlib.sha256(blob[0]).hexdigest()
        monkeypatch.setattr(duck, "BUILDS", {k: ("a/duckdb.whl", sha, len(blob[0])) for k in duck.BUILDS})

    def urlopen(url, timeout):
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


def test_offline_says_what_to_copy(package, monkeypatch):
    package(OK)
    monkeypatch.setattr(offline, "is_on", lambda: True)
    with pytest.raises(duck.DataError, match=r"Copy .*/duckdb/2.*offline off"):
        duck.install()
    assert not package.asked


def test_doctor_names_it(capsys, monkeypatch):
    monkeypatch.setattr(cli, "_doctor_engine", lambda args: 0)
    monkeypatch.setattr(cli.vscode, "find_code", lambda *a: None)
    cli.main(["doctor"])
    assert "DuckDB, for data files: comes with the first data file" in capsys.readouterr().out


def test_the_real_program(duckdb):
    assert duck.state() == str(duckdb)
