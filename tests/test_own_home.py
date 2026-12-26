"""conftest.py keeps the tests away from this person's own mentat settings: a test once replaced them with its values."""
import os
from pathlib import Path

import pytest
from conftest import _stop_real_writes

from mentat import ssh
from mentat.access import Access

REAL = Path.home() / ".config" / "mentat"


def test_settings_are_the_tests_own(tmp_path):
    acc = Access(tmp_path)
    assert REAL not in acc.store.parents and REAL not in ssh.DEFAULT_HOST_RULES_PATH.parents
    acc.add_command_rule("exact", "make deploy")
    assert acc.store.is_file() and Access(tmp_path / "home", home=tmp_path).store == tmp_path / ".config/mentat/access.json"


@pytest.mark.parametrize("event, args", [
    ("open", (REAL / "access.json", "w", 0)), ("open", (str(REAL / "access.json"), None, os.O_RDONLY | os.O_TRUNC)), ("os.remove", (REAL / "x", -1)),
    ("os.rename", ("/tmp/x", REAL / "x", -1, -1)), ("os.rename", (REAL, "/tmp/x", -1, -1)), ("shutil.rmtree", (REAL, None)), ("shutil.rmtree", (REAL.parent, None)),
    ("os.mkdir", (REAL / "x", 511, -1)), ("os.truncate", (REAL / "x", 0)), ("os.symlink", ("/tmp/x", REAL / "x", -1))])
def test_changing_the_real_ones_fails(event, args):
    """Only told about it: nothing here would change a file if the guard were gone."""
    with pytest.raises(RuntimeError, match="this person's own"):
        _stop_real_writes(event, args)


def test_reading_them_and_changing_others_is_fine(tmp_path):
    for event, args in (("open", (REAL / "access.json", "r", 0)), ("os.remove", (tmp_path / "x", -1)), ("open", (tmp_path / "x", "w", 0))):
        _stop_real_writes(event, args)


def test_the_guard_is_on(tmp_path, monkeypatch):
    import conftest
    monkeypatch.setattr(conftest, "_REAL", (str(tmp_path / "own") + os.sep,))
    with pytest.raises(RuntimeError):
        (tmp_path / "own").mkdir()
