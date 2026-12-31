"""Snowflake's driver is fetched once, with its checksums (src/mentat/erg/snowflake.py). Nothing is downloaded here."""
import re
import subprocess
import sys
from pathlib import Path

import pytest

from mentat.erg import snowflake
from mentat.erg.readonly import ReadError


@pytest.fixture
def fetch(tmp_path, monkeypatch):
    """The commands that ran. `fetch.fails` holds, for a word in the command, what it says when it fails."""
    class Calls(list):
        def __init__(self): self.fails = {}
    calls = Calls()

    def run(command, **options):
        command = [str(c) for c in command]
        calls.append(command)
        assert options["cwd"] == "/"
        if "--target" in command:
            Path(command[command.index("--target") + 1], "snowflake").mkdir(parents=True)
        if "slow" in calls.fails:
            raise subprocess.TimeoutExpired(command, 1)
        said = next((text for word, text in calls.fails.items() if word in command), "")
        return subprocess.CompletedProcess(command, int(bool(said)), "", said)
    monkeypatch.setattr(snowflake.engine, "DIR", tmp_path)
    monkeypatch.setattr(snowflake.release, "uv", lambda: "/bin/uv")
    monkeypatch.setattr(snowflake.offline, "is_on", lambda: False)
    monkeypatch.setattr(snowflake.subprocess, "run", run)
    return calls


def there():
    return [d.name for d in snowflake.folder().parent.iterdir()]


def test_it_is_fetched_once_with_its_checksums_and_an_older_one_goes(fetch):
    old = snowflake.folder().parent / f"5.3.0-abcdef12-{sys.implementation.cache_tag}"
    other = snowflake.folder().parent / "5.3.0-abcdef12-cpython-39"  # of a mentat that runs on another Python
    old.mkdir(parents=True)
    other.mkdir()
    said = []
    snowflake.install(said.append)
    snowflake.install(said.append)
    assert len(said) == 1 and len(fetch) == 2 and {"--require-hashes", "--no-deps", ":all:", "--no-cache", "--link-mode=copy", str(snowflake._PACKAGES)} <= set(fetch[0])
    assert fetch[1][1:3] == ["-I", "-S"]
    assert sorted(there()) == sorted([snowflake.folder().name, other.name]) and (snowflake.folder() / "snowflake").is_dir()


def test_other_pinned_packages_get_another_folder(tmp_path, monkeypatch):
    before, text = snowflake.folder(), snowflake._PACKAGES.read_text()
    monkeypatch.setattr(snowflake, "_PACKAGES", tmp_path / "lock")
    (tmp_path / "lock").write_text(text.replace("cffi==", "cffi==9"))
    assert snowflake.folder() != before


def test_what_is_missing_is_said_and_nothing_is_left(fetch, monkeypatch):
    fetch.fails = {"/bin/uv": "error: no answer from\n https://me:S3cret@packages.example/simple https://T0ken@packages.example/?token=T0ken"}
    with pytest.raises(ReadError, match="couldn't be fetched: error: no answer") as e:
        snowflake.install()
    assert "S3cret" not in str(e.value) and "T0ken" not in str(e.value) and there() == []
    fetch.fails = {"-c": "ImportError: libodd.so"}
    with pytest.raises(ReadError, match="doesn't run on this computer: ImportError: libodd.so"):
        snowflake.install()
    assert there() == []
    fetch.fails = {"slow": ""}
    with pytest.raises(ReadError, match="it took too long"):
        snowflake.install()
    fetch.clear()
    monkeypatch.setattr(snowflake.release, "uv", lambda: None)
    with pytest.raises(ReadError, match="uv isn't on this computer"):
        snowflake.install()
    monkeypatch.setattr(snowflake.offline, "is_on", lambda: True)
    with pytest.raises(ReadError, match="downloads are off"):
        snowflake.install()
    assert not fetch


def test_every_package_is_pinned_with_checksums():
    packages = re.split(r"\n(?=\w)", snowflake._PACKAGES.read_text())
    assert {"snowflake-connector-python", "pyarrow"} <= {p.split("==")[0] for p in packages}
    assert all(re.fullmatch(r"[\w-]+==[\d.]+( ;[^\n]*)?( \\\n    --hash=sha256:[0-9a-f]{64})+\n?", p) for p in packages)
