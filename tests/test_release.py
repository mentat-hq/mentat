"""`mentat update` installs the newest published release, and only the wheel whose SHA256 that release names."""
import argparse
import hashlib
import importlib.metadata
import json
import subprocess
from pathlib import Path

import pytest

from mentat import cli, release, windows

WHEEL = b"PK the published wheel"
NAME = "mentat-0.2.10-py3-none-any.whl"


@pytest.fixture
def github(tmp_path, monkeypatch):
    """The releases page as a folder, and `mentat update` with 0.2.9 installed. ran: what it started, with the wheel's content."""
    (tmp_path / "latest/download").mkdir(parents=True), (tmp_path / "download/v0.2.10").mkdir(parents=True)
    (tmp_path / "latest/download/SHA256SUMS").write_text(f"{hashlib.sha256(WHEEL).hexdigest()}  {NAME}\n{'1' * 64}  mentat-agent.vsix\n{'2' * 64}  install.sh\n")
    (tmp_path / "download/v0.2.10" / NAME).write_bytes(WHEEL)
    ran = []
    monkeypatch.setenv("MENTAT_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(release, "RELEASES", tmp_path.as_uri())
    monkeypatch.setattr(cli, "__version__", "0.2.9")
    monkeypatch.setattr("shutil.which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(cli.Runner, "run", lambda self, cmd, **kw: ran.append((cmd[:-1], Path(cmd[-1]).name, Path(cmd[-1]).read_bytes())))
    monkeypatch.setattr(cli.subprocess, "run", lambda cmd, **kw: ran.append(cmd) or argparse.Namespace(returncode=0))
    return tmp_path, ran


def update():
    return cli.cmd_update(argparse.Namespace(dry_run=False, ext_only=False))


def test_update_installs_the_newest_release(github):
    _, ran = github
    assert update() == 0
    assert ran == [(["uv", "tool", "install", "--force", "--no-cache", "--link-mode=copy"], NAME, WHEEL), ["/bin/mentat", "update", "--ext-only"]]


def test_a_wheel_with_one_changed_byte_is_refused_and_the_old_version_stays(github, capsys):
    page, ran = github
    (page / "download/v0.2.10" / NAME).write_bytes(WHEEL.replace(b"p", b"q", 1))
    assert update() == 1 and ran == []
    out = "".join(capsys.readouterr())
    assert "not the published one" in out and "mentat 0.2.9 stays" in out


@pytest.mark.parametrize("sums", [None, "", "not a list", f"{'a' * 64}  mentat-0.2.10-py3-none-any.whl.exe\n", f"{'a' * 64}  ../mentat-0.2.10-py3-none-any.whl\n",
                                  f"{'a' * 64}  {NAME}\n{'b' * 64}  mentat-0.2.11-py3-none-any.whl\n"])
def test_without_one_clear_release_nothing_changes(github, capsys, sums):
    page, ran = github
    (page / "latest/download/SHA256SUMS").unlink()
    if sums is not None:
        (page / "latest/download/SHA256SUMS").write_text(sums)
    assert update() == 1 and ran == []
    assert "Nothing was changed" in "".join(capsys.readouterr())


def test_a_failed_install_says_so_without_a_traceback(github, monkeypatch, capsys):
    def fails(self, cmd, **kw):
        raise subprocess.CalledProcessError(2, cmd, stderr="error: disk full\n")
    monkeypatch.setattr(cli.Runner, "run", fails)
    assert update() == 1 and github[1] == []
    said = "".join(capsys.readouterr())
    assert said.index("disk full") < said.index("uv could not install the new mentat")


def test_an_endless_answer_is_refused(github, monkeypatch, capsys):
    monkeypatch.setattr(release, "_MOST", len(WHEEL) - 1)
    assert update() == 1 and github[1] == [] and "is larger than" in "".join(capsys.readouterr())


def test_an_updated_mentat_names_its_release_as_its_source(monkeypatch, tmp_path):
    """Setup inside WSL installs from there: the same build, not today's main."""
    monkeypatch.setenv("MENTAT_CACHE_DIR", str(tmp_path))
    for at, want in ((tmp_path / "release", f"https://github.com/mentat-hq/mentat/releases/download/v0.2.10/{NAME}"), (tmp_path, None)):  # any other file: not known
        monkeypatch.setattr(importlib.metadata, "distribution", lambda name, at=at: argparse.Namespace(read_text=lambda f: json.dumps({"url": (at / NAME).as_uri(), "archive_info": {}})))
        assert windows.own_source() == want


def test_versions_are_compared_as_numbers():
    assert release.newer("0.2.1000", "0.2.999") and release.newer("0.3", "0.2.999") and not release.newer("0.2.9", "0.2.9") and not release.newer("0.2.9", "0.2.10")
