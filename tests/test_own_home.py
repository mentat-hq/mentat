"""conftest.py keeps every test away from the person's own computer. One once replaced their settings with its values, one opened
their editor, and one ended a service of theirs."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import conftest
import pytest

from mentat import ssh
from mentat.access import Access

HOME = conftest.REAL_HOME
REAL = HOME / ".config" / "mentat"


def _refused(event, *args):
    """Only announced to the guard: nothing here would change anything if it were gone."""
    with pytest.raises(RuntimeError, match="a test tried to"):
        sys.audit(event, *args)
    assert conftest.TRIED  # so the test fails also when the code under test catches the error
    conftest.TRIED.clear()


def test_the_home_is_made_up_also_for_programs():
    home = Path.home()
    assert home != HOME and not (home / ".config/mentat").exists() and not list(Path(os.environ["XDG_RUNTIME_DIR"]).iterdir())
    said = subprocess.run([sys.executable, "-c", "import os, pathlib; print(pathlib.Path.home(), *map(os.environ.get, ('DISPLAY', 'DBUS_SESSION_BUS_ADDRESS')))"],
                          capture_output=True, text=True).stdout
    assert said.split() == [str(home), "None", "None"]


def test_settings_are_the_tests_own(tmp_path):
    acc = Access(tmp_path)
    assert REAL not in acc.store.parents and REAL not in ssh.DEFAULT_HOST_RULES_PATH.parents
    acc.add_command_rule("exact", "make deploy")
    assert acc.store.is_file() and Access(tmp_path / "home", home=tmp_path).store == tmp_path / ".config/mentat/access.json"


@pytest.mark.parametrize("event, args", [
    ("open", (REAL / "access.json", "w", 0)), ("open", (str(REAL / "access.json"), None, os.O_RDONLY | os.O_TRUNC)), ("os.remove", (REAL / "x", -1)),
    ("os.rename", ("/tmp/x", REAL / "x", -1, -1)), ("os.rename", (REAL, "/tmp/x", -1, -1)), ("shutil.rmtree", (REAL, None)), ("shutil.rmtree", (REAL.parent, None)),
    ("os.mkdir", (REAL / "x", 511, -1)), ("os.truncate", (REAL / "x", 0)), ("os.symlink", ("/tmp/x", REAL / "x", -1)),
    ("os.remove", (HOME / ".config/systemd/user/x.service", -1)), ("open", (HOME / ".local/share/applications/x.desktop", "w", 0))])
def test_changing_the_real_home_fails(event, args):
    _refused(event, *args)


@pytest.mark.parametrize("words", ["code .", "xdg-open https://example.com", "systemctl --user stop x.service", "sudo -n id", "uv tool uninstall mentat"])
def test_starting_a_real_program_that_shows_or_changes_something_fails(words, monkeypatch):
    monkeypatch.setattr(conftest, "_which", lambda name, path=None: "/usr/bin/" + name)  # also where it isn't installed
    _refused("subprocess.Popen", words.split()[0], words.split(), None, None)
    _refused("os.system", words.encode())


def test_asking_github_fails():
    _refused("urllib.Request", "https://github.com/mentat-hq/mentat/releases/latest/download/SHA256SUMS", None, {}, "GET")


def test_also_from_a_shell_or_another_program(tmp_path):
    """The programs that this computer has. What a test starts there only says that it was started."""
    names = [n for n in ("systemctl", "sudo", "xdg-open", "apt-get") if shutil.which(n)]
    for n in names:
        for line in (f"{n} a", f"env {n} a", f"true && nice {n} a"):
            r = subprocess.run(line, shell=True, capture_output=True, text=True)
            assert r.returncode == 97 and f"tried to start {n}" in r.stderr
    said = conftest._SAID.read_text().splitlines() if names else []
    conftest._SAID.unlink(missing_ok=True)
    assert len(said) == 3 * len(names)


def test_reading_and_what_is_made_up_are_fine(tmp_path, monkeypatch):
    for event, args in (("open", (REAL / "access.json", "r", 0)), ("os.remove", (tmp_path / "x", -1)), ("open", (tmp_path / "x", "w", 0)), ("os.symlink", (REAL, tmp_path / "x", -1)),
                        ("subprocess.Popen", ("systemctl", ["systemctl", "--user", "is-active", "x"], None, None))):
        sys.audit(event, *args)
    (tmp_path / "xdg-open").write_text("#!/bin/sh\n"), (tmp_path / "xdg-open").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    assert subprocess.run(["xdg-open", "x"]).returncode == 0


def test_the_guard_is_on(tmp_path, monkeypatch):
    with monkeypatch.context() as m:  # over before pytest deletes the folder
        m.setattr(conftest, "_REAL", (str(tmp_path / "own") + os.sep,))
        m.setattr(conftest, "_FREE", ())
        with pytest.raises(RuntimeError):
            (tmp_path / "own").mkdir()
    conftest.TRIED.clear()
