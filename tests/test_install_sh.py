"""install.sh, the Linux install line, with curl and uv faked: what it would install. Nothing is downloaded."""
import hashlib
import os
import pty
import runpy
import select
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pytest

from mentat import cli, release

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="the Linux installer")
ROOT = Path(__file__).resolve().parents[1]
NAME = "mentat-0.2.9-py3-none-any.whl"
URL = f"https://github.com/mentat-hq/mentat/releases/download/v0.2.9/{NAME}"
UV = """#!/bin/sh
echo "warning: uv has something to say" >&2
if [ "$1" = python ]; then  # mentat's own Python: `find` knows it once `install` ran
  at="$UV_PYTHON_INSTALL_DIR/python3.14"
  [ "$2 $UV_PYTHON_PREFERENCE $3 $4" = "find only-managed --system >=3.14.5,<3.15" ] && [ -f "$at" ] && echo "$at" && exit
  [ "$2 $3 $4" = "install --no-bin >=3.14.5,<3.15" ] && [ -z "$NO_PYTHON" ] && mkdir -p "${at%/*}" && : >"$at" && exit
  echo "error: No interpreter found" >&2; exit 2
fi
[ -f "$5" ] && [ -f "$7" ] || exit 9
[ -z "$UV_PYTHON_INSTALL_DIR$UV_PYTHON_PREFERENCE" ] || echo "mentat and what it starts would get these"
read -r answer || answer=
echo "ran: $1 $2 $3 $4 ${5##*/} $6 ${7##*/} $8 $9 ${10} ${11} ${12} answer=$answer"
exit "${UV_RC:-0}"
"""
CURL = """#!/bin/sh
case "$*" in
  *astral.sh*) echo "downloading uv" >&2; printf 'echo "advice about PATH"; cp "%s/uv.off" "%s/uv"\\n' "$FAKE" "$FAKE" ;;
  *) [ -f "$FAKE/wheel" ] && cp "$FAKE/wheel" "$3" ;;
esac
"""


@pytest.fixture(params=["dash", "bash"])
def box(tmp_path, request):
    if not shutil.which(request.param):
        pytest.skip(f"no {request.param} here")
    fake = tmp_path / "fake"
    fake.mkdir()
    (tmp_path / "tmp").mkdir()
    whl = tmp_path / NAME
    whl.write_bytes(b"wheel")
    (fake / "wheel").write_bytes(b"wheel")
    for name, text in (("curl", CURL), ("uv", UV)):
        (fake / name).write_text(text)
        (fake / name).chmod(0o755)
    (fake / "sh").symlink_to(shutil.which(request.param))
    for tool in ("cat", "cp", "mkdir", "mktemp", "rm", "sha256sum", "sort", "tail", "uname"):  # all it may use, so no real uv
        (fake / tool).symlink_to(shutil.which(tool, path="/usr/bin:/bin"))
    bundle = runpy.run_path(str(ROOT / "scripts" / "build_offline_bundle.py"))
    env = {"HOME": str(tmp_path), "FAKE": str(fake), "TMPDIR": str(tmp_path / "tmp"), "PATH": str(fake)}
    return tmp_path, bundle["pinned_installer"](whl, "install.sh"), env


def run(text, env, *args):
    """As `curl | sh` with no terminal at all (a new session has none)."""
    p = subprocess.run([f"{env['FAKE']}/sh", "-s", "--", *args], input=text, env=env, capture_output=True, text=True,
                       start_new_session=True, timeout=30)
    return p.returncode, p.stdout + p.stderr


def test_it_installs_its_own_release_and_passes_options_on(box):
    home, text, env = box
    assert f'wheel="{URL}"' in text and f'sha256="{hashlib.sha256(b"wheel").hexdigest()}"' in text
    rc, out = run(text, env, "--yes")
    assert rc == 0, out
    assert f"ran: tool run --no-cache --python python3.14 --from {NAME} mentat setup --source {URL} --yes" in out
    assert "export PATH=" in out  # ~/.local/bin was not on this terminal's PATH
    assert not list((home / "tmp").iterdir())  # the download is cleaned up
    assert "export PATH=" not in run(text, env | {"PATH": f"{home}/.local/bin:{env['PATH']}"})[1]


def test_a_changed_or_failed_download_is_not_run(box):
    home, text, env = box
    (home / "fake" / "wheel").write_bytes(b"other")
    rc, out = run(text, env)
    assert rc == 1 and "not the published one" in out and "ran:" not in out
    (home / "fake" / "wheel").unlink()
    rc, out = run(text, env)
    assert rc == 1 and f"Could not download mentat from {URL}" in out and "ran:" not in out
    assert not list((home / "tmp").iterdir())


def test_mentats_python_is_downloaded_once_and_a_failure_installs_nothing(box):
    home, text, env = box
    rc, out = run(text, env | {"NO_PYTHON": "1"})
    assert rc == 1 and "No interpreter found" in out and "uv self update" in out and f"copy the folder {home}/.local/share/mentat/python from" in out and "ran:" not in out and not list((home / "tmp").iterdir())
    assert "Downloading Python 3.14" in run(text, env)[1] and (home / ".local/share/mentat/python/python3.14").is_file()
    rc, out = run(text, env)
    assert rc == 0 and "Downloading Python" not in out and "would get these" not in out


def test_everything_names_the_python_that_the_tests_run_on():
    want = release.PYTHON[1]
    assert (ROOT / ".python-version").read_text().strip() == want
    assert f'WANT="{want}"' in runpy.run_path(str(ROOT / "scripts" / "build_offline_bundle.py"))["INSTALL_SH"] and f'requires-python = "{want.split(",")[0]}"' in (ROOT / "pyproject.toml").read_text()
    assert f'want="{want}"' in (ROOT / "install.sh").read_text() and f'"--python", "{want}"' in (ROOT / "install.ps1").read_text()
    assert str(Path.home() / ".local/share/mentat/python") == release.own_python()["UV_PYTHON_INSTALL_DIR"] and 'own="$HOME/.local/share/mentat/python"' in (ROOT / "install.sh").read_text()


def test_a_copy_of_no_release_installs_nothing(box):
    rc, out = run((ROOT / "install.sh").read_text(), box[2])
    assert rc == 1 and "belongs to no release" in out and "ran:" not in out


def test_setups_failure_is_the_installers(box):
    rc, out = run(box[1], box[2] | {"UV_RC": "3"})
    assert rc == 3 and "export PATH=" not in out


def test_uv_is_installed_only_when_missing(box):
    home, text, env = box
    assert "Installing uv" not in run(text, env)[1]
    (home / "fake" / "uv").rename(home / "fake" / "uv.off")
    rc, out = run(text, env)
    assert rc == 0 and "Installing uv" in out and "ran:" in out and "advice" not in out and "downloading uv" not in out
    (home / "fake" / "uv").unlink()  # its installer ran, but uv isn't there afterwards
    (home / "fake" / "uv.off").unlink()
    rc, out = run(text, env)
    assert rc == 1 and "downloading uv" in out and "uv can't be found" in out and "open a new terminal" in out and "ran:" not in out


OURS = "echo 'usage: mentat setup [--skip-vscode]'"
OTHER = "echo 'usage: mentat [paths ...]'"


@pytest.mark.parametrize("have, help_text, kept", [
    ("0.2.10", OURS, True), ("0.2.9", OURS, False), ("0.2.8", OURS, False),
    ("1.0.5", OTHER, False), ("1.0.5", OTHER + "; exit 2", False)])
def test_only_a_newer_mentat_of_ours_is_kept(box, have, help_text, kept):
    home, text, env = box
    mentat = home / ".local" / "bin" / "mentat"
    mentat.parent.mkdir(parents=True)
    mentat.write_text(f'#!/bin/sh\ncase "$*" in\n--version) echo {have} ;;\n"setup --help") {help_text} ;;\n*) echo "own: $*" ;;\nesac\n')
    mentat.chmod(0o755)
    rc, out = run(text, env, "--yes")
    assert rc == 0 and ("own: setup --yes" in out) == kept and ("ran:" in out) != kept
    assert ("a different program" in out) == (help_text != OURS)


def test_our_setup_has_the_option_the_installers_know_it_by(capsys):
    """Installers already out there look for it: without it they would replace a newer mentat with their older one."""
    with pytest.raises(SystemExit):
        cli.main(["setup", "--help"])
    assert "--skip-vscode" in capsys.readouterr().out


def test_a_cut_off_download_runs_nothing(box):
    _, text, env = box
    start = text.index("install_mentat() {")
    for cut in [*range(start, len(text) - 2, 97), *range(len(text) - 30, len(text) - 2)]:
        out = run(text[:cut], env)[1]
        assert "Installing" not in out and "ran:" not in out, f"cut at {cut}"


def test_setup_can_ask_questions_when_piped(box):
    """`curl | sh` in a terminal: stdin is the script, so the answer must come from the terminal."""
    home, text, env = box
    (home / "install.sh").write_text(text)
    master, slave = pty.openpty()
    # A new session whose first opened terminal becomes its own: what a terminal window does
    p = subprocess.Popen([f"{env['FAKE']}/sh", "-c", 'exec <"$0" >"$0" 2>&1; cat install.sh | sh', os.ttyname(slave)],
                         cwd=home, env=env, start_new_session=True)
    os.write(master, b"typed\n")
    out, end = b"", time.monotonic() + 30
    while b"answer=" not in out and time.monotonic() < end:
        if select.select([master], [], [], 0.2)[0]:
            out += os.read(master, 4096)
    if b"answer=" not in out:
        p.kill()
    p.wait(timeout=30)
    os.close(slave)
    os.close(master)
    assert b"answer=typed" in out


def test_the_offline_bundle_carries_every_wheel_mentat_needs():
    """Issue 950: the wheel's own needs were missing, so a clean computer without internet could not install it."""
    bundle = runpy.run_path(str(ROOT / "scripts" / "build_offline_bundle.py"))
    wheels = bundle["needed_wheels"](tomllib.loads((ROOT / "uv.lock").read_text()))
    assert {w["url"].rsplit("/", 1)[1].split("-")[0] for w in wheels} == {"jeepney", "prompt_toolkit", "wcwidth"}
    assert all(w["url"].endswith("-none-any.whl") and w["hash"].startswith("sha256:") for w in wheels)
    with pytest.raises(ValueError, match="no wheel that fits every computer"):
        bundle["needed_wheels"]({"package": [{"name": "mentat", "dependencies": [{"name": "a"}]}, {"name": "a", "wheels": []}]})
    assert bundle["INSTALL_SH"].count('--no-index --find-links "$DIR"') == 1 and "--no-deps" not in bundle["INSTALL_SH"]
