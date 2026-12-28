"""mentat's folders are closed to other users of the computer (ownfolders.py)."""
import os
import types
from pathlib import Path

import pytest

from mentat import ownfolders


@pytest.fixture
def home(tmp_path, monkeypatch) -> Path:
    for name in ("XDG_DATA_HOME", "XDG_CACHE_HOME", "MENTAT_CACHE_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(ownfolders, "close", REAL)
    return tmp_path


REAL = ownfolders.close


def _mode(p: Path) -> int:
    return p.stat().st_mode & 0o777


def test_closed_where_they_are_and_where_a_link_leads(home, monkeypatch, capsys):
    (home / "big").mkdir(mode=0o755)
    (home / ".cache").mkdir()
    (home / ".cache" / "mentat").symlink_to(home / "big")
    (home / ".config" / "mentat").mkdir(parents=True, mode=0o755)
    named = home / "named"
    (named / "daemons").mkdir(parents=True, mode=0o755)
    monkeypatch.setenv("MENTAT_CACHE_DIR", str(named))
    ownfolders.close()
    assert [_mode(p) for p in (home / "big", home / ".config/mentat", home / ".local/share/mentat", named / "daemons", named / "release")] == [0o700] * 5
    assert _mode(named) != 0o700   # the person's own folder, perhaps with more in it
    assert capsys.readouterr().err == ""


def test_says_so_when_one_stays_open(home, monkeypatch, capsys):
    monkeypatch.setattr(os, "fchmod", lambda fd, mode: (_ for _ in ()).throw(PermissionError()))
    (home / ".config" / "mentat").mkdir(parents=True, mode=0o755)
    ownfolders.close()
    assert "~/.config/mentat" in (said := capsys.readouterr().err) and "other users" in said


@pytest.mark.skipif(os.getuid() != 0, reason="only root can give a file away")
def test_a_link_that_someone_else_made_is_not_followed(home, capsys):
    (home / "theirs").mkdir(mode=0o755)
    (home / ".config").mkdir()
    os.symlink(home / "theirs", home / ".config" / "mentat")
    os.lchown(home / ".config" / "mentat", 12345, 12345)
    ownfolders.close()
    assert _mode(home / "theirs") == 0o755 and "~/.config/mentat" in capsys.readouterr().err


@pytest.mark.skipif(os.getuid() != 0, reason="only root can give a file away")
def test_root_closes_the_folders_of_the_person_whose_home_it_uses(home, capsys):
    folder = home / ".config" / "mentat"
    folder.mkdir(parents=True, mode=0o755)
    os.chown(folder, 12345, 12345)
    ownfolders.close()
    assert _mode(folder) == 0o700 and capsys.readouterr().err == ""


def test_a_start_on_windows_needs_nothing_that_only_unix_has(home, monkeypatch):
    monkeypatch.setattr(ownfolders, "folders", lambda: {home / "own"})
    monkeypatch.setattr(ownfolders, "_close", lambda folder: 1 / 0)
    monkeypatch.setattr(ownfolders, "os", types.SimpleNamespace(name="nt", environ={}, path=os.path))
    ownfolders.close()
    assert (home / "own").is_dir()
