"""A database's driver is fetched once, with its checksums (src/mentat/erg/drivers.py). Nothing is downloaded here."""
import re
import subprocess
import sys
from pathlib import Path

import pytest

from mentat.erg import drivers
from mentat.erg.readonly import ReadError
from mentat.erg.sqlserver import DRIVER


@pytest.fixture
def fetch(tmp_path, monkeypatch):
    """The commands that ran. `fetch.fails` holds, for a word in the command, what it says when it fails."""
    class Calls(list):
        fails = {}
    calls = Calls()

    def run(command, **options):
        command = [str(c) for c in command]
        calls.append(command)
        assert options["cwd"] == "/"
        if "--target" in command:
            Path(command[command.index("--target") + 1], "mssql_python").mkdir(parents=True)
        if "slow" in calls.fails:
            raise subprocess.TimeoutExpired(command, 1)
        said = next((text for word, text in calls.fails.items() if word in command), "")
        return subprocess.CompletedProcess(command, int(bool(said)), "", said)
    monkeypatch.setattr(drivers.engine, "DIR", tmp_path)
    monkeypatch.setattr(drivers.release, "uv", lambda: "/bin/uv")
    monkeypatch.setattr(drivers.offline, "is_on", lambda: False)
    monkeypatch.setattr(drivers.subprocess, "run", run)
    return calls


def test_it_is_fetched_once_with_its_checksums_and_an_older_one_goes(fetch):
    home = DRIVER.folder().parent
    old, other = home / f"1.19.0-abcdef12-{sys.implementation.cache_tag}", home / "1.19.0-abcdef12-cpython-39"  # of a mentat that runs on another Python
    old.mkdir(parents=True)
    other.mkdir()
    said = []
    assert DRIVER.install(said.append) == DRIVER.install(said.append) == DRIVER.folder()
    assert said == ["Getting SQL Server's driver, once (70 MB)"] and {d.name for d in home.iterdir()} == {DRIVER.folder().name, other.name}
    assert len(fetch) == 2 and {"--require-hashes", "--no-deps", ":all:", "--no-cache", "--link-mode=copy"} <= set(fetch[0]) and fetch[0][-1].endswith("sqlserver.lock") and fetch[1][1:3] == ["-I", "-S"]


@pytest.mark.parametrize("fails, words", [
    ({"/bin/uv": "error: no answer from\n https://me:S3cret@packages.example/?token=T0ken"}, "couldn't be fetched: error: no answer"), ({"-c": "ImportError: libodd.so"}, "doesn't run on this computer: ImportError"),
    ({"-c": "OSError: libssl.so.3: cannot open shared object file"}, "needs OpenSSL .libssl.so.3.*the package libssl3 on Ubuntu"), ({"slow": ""}, "took too long")])
def test_what_is_missing_is_said_and_nothing_is_left(fetch, fails, words):
    fetch.fails = fails
    with pytest.raises(ReadError, match=words) as e:
        DRIVER.install()
    assert "S3cret" not in str(e.value) and "T0ken" not in str(e.value) and not list(DRIVER.folder().parent.iterdir())


def test_without_uv_or_with_downloads_off_nothing_is_tried(fetch, monkeypatch):
    monkeypatch.setattr(drivers.release, "uv", lambda: None)
    with pytest.raises(ReadError, match="uv isn't on this computer"):
        DRIVER.install()
    monkeypatch.setattr(drivers.offline, "is_on", lambda: True)
    with pytest.raises(ReadError, match="downloads are off. Copy"):
        DRIVER.install()
    assert not fetch


def test_every_package_is_pinned_with_checksums_and_no_closed_one_is_there():
    packages = re.split(r"\n(?=\w)", DRIVER._lock().read_text())
    assert [p.split("==")[0] for p in packages] == ["mssql-python", "mssql-python-rs", "pyarrow"]  # not mssql-python-odbc, Microsoft's older driver
    assert all(re.fullmatch(r"[\w-]+==[\d.]+( ;[^\n]*)?( \\\n    --hash=sha256:[0-9a-f]{64})+\n?", p) for p in packages)
