"""Runner.run(says=...): one line instead of another program's text, which shows only when it fails."""
import os
import sys

import pytest

from mentat import system


@pytest.fixture
def r(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    return system.Runner()


def program(code: int, text: str = "Unpacking libfoo", out: str = "stderr") -> list[str]:
    return [sys.executable, "-c", f"import sys; sys.{out}.buffer.write({text.encode()!r} + bytes([10])); sys.exit({code})"]


def test_a_program_that_works_says_one_line_and_leaves_the_rest_in_the_log(r, capfd):
    assert r.run(program(0), check=False, says="Installing foo").returncode == 0
    assert r.run(program(0, "second", "stdout"), check=False, says="").returncode == 0
    assert capfd.readouterr() == ("  Installing foo...\n", "")
    log = system.log().read_text()
    assert "Unpacking libfoo\n" in log and "second\n" in log and "sys.exit(0)" in log
    system.Runner().run(program(0, "the next setup"), says="")
    assert "libfoo" not in system.log().read_text()


def test_a_program_that_fails_shows_everything(r, capfd):
    got = r.run(program(3, "one\ntwo"), check=False, says="Installing foo")
    out = capfd.readouterr().out
    assert got.returncode == 3 and "Installing foo" in out and "[fail]" in out and "    one\n    two\n" in out


def test_windows_text_in_utf_16_is_read(r, capfd):
    code = "import sys; sys.stdout.buffer.write('No distribution'.encode('utf-16-le') + bytes([10]) + '\\x1b[32mgrün'.encode()); sys.exit(1)"
    r.run([sys.executable, "-c", code], check=False, says="")
    assert "    No distribution\n    grün\n" in capfd.readouterr().out


def test_a_dry_run_still_names_the_command(capfd):
    system.Runner(dry_run=True).run(["apt-get", "update"], says="Reading the list of packages")
    assert capfd.readouterr().out == "  $ apt-get update\n"


def test_a_password_that_is_refused_stops_there(r, monkeypatch, tmp_path, capfd):
    (tmp_path / "sudo").write_text('#!/bin/sh\n[ "$1" = -v ] && exit 1\ntouch "$HOME/ran"\n')
    (tmp_path / "sudo").chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    assert r.run(["sudo", "true"], check=False, says="Installing foo").returncode == 1 and not (tmp_path / "ran").exists()


def test_a_failure_raises_where_the_caller_wants_that_and_a_progress_bar_shows_its_end(r, capfd):
    with pytest.raises(system.subprocess.CalledProcessError):
        r.run(program(2, "10 %\r90 %\r\nbroken"), says="Installing foo")
    assert capfd.readouterr().out.endswith("    90 %\n    broken\n") and system.log().stat().st_mode & 0o77 == 0
    with pytest.raises(ValueError):
        r.run("ls", shell=True, says="x")


def test_wsl_keeps_the_console_or_windows_never_asks_for_permission(r, monkeypatch, tmp_path):
    for name in ("wsl.exe", "other"):
        (tmp_path / name).write_text(f'#!/bin/sh\nread line; echo "$line" > "$HOME/{name}.got"\n')
        (tmp_path / name).chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    (tmp_path / "typed").write_text("yes\nyes\n")
    was = os.dup(0)
    try:
        for name in ("wsl.exe", "other"):
            with open(tmp_path / "typed") as console:
                os.dup2(console.fileno(), 0)
            r.run([name], check=False, says="Downloading Ubuntu")
    finally:
        os.dup2(was, 0)
        os.close(was)
    assert (tmp_path / "wsl.exe.got").read_text() == "yes\n" and (tmp_path / "other.got").read_text() == "\n"
