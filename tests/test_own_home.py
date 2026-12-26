"""conftest.py keeps the tests away from this person's own mentat settings: a test once replaced them with its values."""
import os
from pathlib import Path

import pytest

from mentat import ssh
from mentat.access import Access

REAL = Path.home() / ".config" / "mentat"


def test_settings_are_the_tests_own(tmp_path):
    acc = Access(tmp_path)
    assert REAL not in acc.store.parents and REAL not in ssh.DEFAULT_HOST_RULES_PATH.parents
    acc.add_command_rule("exact", "make deploy")
    assert acc.store.is_file() and Access(tmp_path / "home", home=tmp_path).store == tmp_path / ".config/mentat/access.json"


@pytest.mark.parametrize("change", [
    lambda f: f.write_text("x"), lambda f: f.open("a"), lambda f: os.replace(__file__, f), lambda f: f.unlink(), lambda f: os.open(f, os.O_WRONLY | os.O_CREAT)])
def test_changing_the_real_ones_fails(change):
    with pytest.raises(RuntimeError, match="this person's own"):
        change(REAL / "no-such-file.json")
