"""`mentat update` installs the newest published release, and only the wheel whose SHA256 that release names."""
import argparse
import hashlib
import importlib.metadata
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from mentat import cli, release, windows, starter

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
    monkeypatch.setenv("UV_TOOL_BIN_DIR", str(tmp_path / "bin"))
    monkeypatch.setenv("PATH", "/bin")
    monkeypatch.setattr(release, "RELEASES", tmp_path.as_uri())
    monkeypatch.setattr(cli, "__version__", "0.2.9")
    monkeypatch.setattr("shutil.which", lambda name, path="/bin": f"{path}/{name}")

    def run(cmd, env, **kw):  # uv and the new mentat's answer. The try in a scratch folder isn't in `ran`
        if cmd[-1] == "--version":
            return f"mentat {at[-1].name.split('-')[1]}"
        at.append(Path(cmd[-1]))
        if "--offline" in cmd:
            ran.append((cmd[:-1], at[-1].name, at[-1].read_bytes()))
            assert {k: env.get(k) for k in release.own_python()} == (release.own_python() if release.PYTHON[1] in cmd else dict.fromkeys(release.own_python()))
        return ""
    at = []
    monkeypatch.setattr(release, "_run", run)
    monkeypatch.setattr(cli.windows, "own_source", lambda: f"{release.RELEASES}/download/v{cli.__version__}/mentat-{cli.__version__}-py3-none-any.whl")

    def new_half(cmd, env, **kw):  # what the new version notes about the one that it replaced
        ran.append(cmd)
        monkeypatch.setattr(cli, "__version__", ran[-2][1].split("-")[1])
        monkeypatch.setattr(cli.os, "environ", dict(env))
        cli._replaced()
        return argparse.Namespace(returncode=0)
    monkeypatch.setattr(cli.subprocess, "run", new_half)
    monkeypatch.setattr(cli.daemons, "read_installed_stamp", lambda: None)
    monkeypatch.setattr(release, "OLDEST", "0.2.8")
    return tmp_path, ran


def update(back=False, dry_run=False):
    return cli.cmd_update(argparse.Namespace(dry_run=dry_run, ext_only=False, back=back))


def test_update_installs_the_newest_release(github):
    _, ran = github
    assert update() == 0
    assert ran == [(["/bin/uv", "tool", "install", "--offline", "--force", "--link-mode=copy", *release.PYTHON], NAME, WHEEL), ["/bin/mentat", "update", "--ext-only"]]


def test_an_update_in_a_terminal_without_uvs_folder_on_its_path(github, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("shutil.which", lambda name, path="": None)
    assert update() == 1 and github[1] == [] and "uv not found" in "".join(capsys.readouterr())
    (tmp_path / "bin").mkdir()
    for name in ("uv", "mentat"):
        (tmp_path / "bin" / name).write_text("#!/bin/sh\n")
        (tmp_path / "bin" / name).chmod(0o755)
    assert update() == 0
    assert github[1][0][0][0] == str(tmp_path / "bin/uv") and github[1][-1] == [str(tmp_path / "bin/mentat"), "update", "--ext-only"]


def test_a_new_mentat_that_does_not_start_is_said_without_a_traceback(github, monkeypatch, capsys):
    monkeypatch.setattr(cli.subprocess, "run", lambda cmd, **kw: (_ for _ in ()).throw(FileNotFoundError(cmd[0])))
    assert update() == 1 and "mentat 0.2.10 is installed, but it didn't start" in "".join(capsys.readouterr())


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
    out = "".join(capsys.readouterr())
    assert "Nothing was changed" in out and ("internet connection" in out) == (sums is None) and ("report it" in out) == (sums is not None)


def test_a_failed_install_says_so_without_a_traceback(github, monkeypatch, capsys):
    monkeypatch.setattr(release, "_run", lambda cmd, env, **kw: (_ for _ in ()).throw(RuntimeError("error: disk full")))
    assert update() == 1 and github[1] == []
    said = "".join(capsys.readouterr())
    assert "disk full" in said and "mentat 0.2.9 stays" in said and release.before("0.2.10") is None


def test_an_update_that_cannot_get_mentats_python_says_what_to_copy(github, monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    at = Path(release.own_python()["UV_PYTHON_INSTALL_DIR"])
    monkeypatch.setattr(release, "_run", lambda cmd, env, **kw: (_ for _ in ()).throw(RuntimeError("error: Failed to download it\n  cause: refused")))
    assert update() == 1
    last = "".join(capsys.readouterr()).strip().splitlines()[-1]  # all that the page shows
    assert f"Copy the folder {at} from a computer that has it" in last and "mentat 0.2.9 stays" in last
    (at / "cpython-3.14.11-linux-x86_64-gnu/bin").mkdir(parents=True)
    (at / "cpython-3.14.11-linux-x86_64-gnu/bin/python3.14").write_text("")
    assert update() == 1 and "Copy the folder" not in "".join(capsys.readouterr())  # something else failed


@pytest.mark.parametrize("there, why, asked", [(True, "", True), (True, "error: no internet", True), (False, "", False)])
def test_an_update_renews_mentats_python_and_goes_on_without(github, monkeypatch, capsys, tmp_path, there, why, asked):
    monkeypatch.setenv("HOME", str(tmp_path))
    if there:
        _python(tmp_path, "3.14.6")
    run, renewed = release._run, []

    def uv(cmd, env, **kw):
        if cmd[1:3] != ["python", "install"]:
            return run(cmd, env, **kw)
        renewed.append((cmd[3:], env, kw))
        if why:
            raise RuntimeError(f"said before\n{why}")
    monkeypatch.setattr(release, "_run", uv)
    publish(github[0], "0.2.9", b"PK the one before")
    assert update() == 0 and len(github[1]) == 2
    assert renewed == ([(["--no-bin", "--upgrade", ">=3.14.5,<3.15"], release.own_python(), {"cwd": "/"})] if asked else [])
    assert ("keeps the one it has: error: no internet" in "".join(capsys.readouterr())) == bool(why)
    del renewed[:]
    assert update(back=True) == 0 and not renewed  # a step back needs no internet


def _python(home, version):
    at = home / f".local/share/mentat/python/cpython-{version}-linux-x86_64-gnu/bin/python3.14"
    at.parent.mkdir(parents=True)
    at.write_text("")
    return at


def test_pythons_that_nothing_runs_on_go(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    gone, runs, new = (_python(tmp_path, v) for v in ("3.14.5", "3.14.6", "3.14.8"))
    short = new.parents[2] / "cpython-3.14-linux-x86_64-gnu"
    short.symlink_to(new.parents[1])
    runs.unlink()
    shutil.copy(shutil.which("sh"), runs)  # not sleep: on Ubuntu 26.04 that one runs under no other name
    tool = tmp_path / "tools/mentat/bin"
    tool.mkdir(parents=True)
    (tool / "mentat").write_text("")
    (tool / "python").symlink_to(shutil.which("sh"))  # the computer's own
    monkeypatch.setattr(release, "command", lambda: tool / "mentat")
    with subprocess.Popen([runs, "-c", "read x"], stdin=subprocess.PIPE) as busy:
        try:
            release._drop_pythons()
            assert gone.exists()  # the new mentat isn't on one of its own: nothing is known
            (tool / "python").unlink()
            (tool / "python").symlink_to(short / "bin/python3.14")
            release._drop_pythons()
            assert not gone.parents[1].exists() and runs.exists() and new.exists() and short.is_symlink()
        finally:
            busy.kill()


def test_a_real_step_that_fails_twice_says_how_to_finish_it(github, monkeypatch, capsys):
    run, tries = release._run, []

    def breaks(cmd, env, **kw):
        if "--offline" in cmd:
            tries.append(cmd)
            raise RuntimeError("killed")
        return run(cmd, env, **kw)
    monkeypatch.setattr(release, "_run", breaks)
    assert update() == 1 and len(tries) == 2
    said = "".join(capsys.readouterr())
    assert f"UV_PYTHON_PREFERENCE=only-managed uv tool install --force --no-cache --link-mode=copy --python '>=3.14.5,<3.15' {release.folder() / NAME} && mentat update --ext-only" in said and "stays" not in said
    assert release.before("0.2.10") is None and not list(release.folder().glob("try-*"))


def test_a_real_step_that_fails_before_it_changed_anything(github, monkeypatch, capsys):
    run = release._run

    def refuses(cmd, env, **kw):
        if "--offline" in cmd:
            raise RuntimeError("no room")
        return "mentat 0.2.9" if cmd == ["/bin/mentat", "--version"] else run(cmd, env, **kw)
    monkeypatch.setattr(release, "_run", refuses)
    assert update() == 1
    said = "".join(capsys.readouterr())
    assert "no room" in said and "mentat 0.2.9 stays" in said and "To finish it" not in said


def test_a_step_back_is_finished_and_noted_whatever_breaks_after_it(github, monkeypatch):
    page, ran = github
    publish(page, "0.2.9", b"PK the one before")
    release.replaced("0.2.9", "0.2.10")
    monkeypatch.setattr(cli, "__version__", "0.2.10")
    monkeypatch.setattr("mentat.starter.forget", lambda: (_ for _ in ()).throw(ValueError("broken")))
    left = release.left
    monkeypatch.setattr(release, "left", lambda running: (left(running), (_ for _ in ()).throw(OSError("disk full"))))
    assert update(back=True) == 0 and ran[-1] == ["/bin/mentat", "update", "--ext-only"]
    assert json.loads(release._note().read_text()) == {"left": "0.2.10"}  # the older one, that finds no sign of an update, doesn't guess


def test_a_disk_without_locks_still_updates(github, monkeypatch):
    monkeypatch.setattr("fcntl.flock", lambda *a: (_ for _ in ()).throw(OSError(37, "No locks available")))
    assert update() == 0


def test_one_that_does_not_start_in_the_scratch_folder_is_not_installed(github, monkeypatch, capsys):
    run = release._run
    monkeypatch.setattr(release, "_run", lambda cmd, env, **kw: "Traceback" if cmd[-1] == "--version" else run(cmd, env, **kw))
    assert update() == 1 and github[1] == [] and "doesn't start as 0.2.10" in "".join(capsys.readouterr())


def test_two_updates_at_once(github, capsys):
    with release._alone():
        assert update() == 1 and github[1] == [] and "another update of mentat is running" in "".join(capsys.readouterr())
    assert update() == 0


def test_an_endless_answer_is_refused(github, monkeypatch, capsys):
    monkeypatch.setattr(release, "_MOST", len(WHEEL) - 1)
    assert update() == 1 and github[1] == [] and "too large to be a release" in "".join(capsys.readouterr())


def test_an_updated_mentat_names_its_release_as_its_source(monkeypatch, tmp_path):
    """Setup inside WSL installs from there: the same build, not today's main."""
    monkeypatch.setenv("MENTAT_CACHE_DIR", str(tmp_path))
    for at, want in ((tmp_path / "release", f"https://github.com/mentat-hq/mentat/releases/download/v0.2.10/{NAME}"), (tmp_path, None)):  # any other file: not known
        monkeypatch.setattr(importlib.metadata, "distribution", lambda name, at=at: argparse.Namespace(read_text=lambda f: json.dumps({"url": (at / NAME).as_uri(), "archive_info": {}})))
        assert windows.own_source() == want


def test_versions_are_compared_as_numbers():
    assert release.newer("0.2.1000", "0.2.999") and release.newer("0.3", "0.2.999") and not release.newer("0.2.9", "0.2.9") and not release.newer("0.2.9", "0.2.10")


# ---------- the way back ----------

def publish(page: Path, version: str, wheel: bytes, newest: bool = False) -> None:
    name = f"mentat-{version}-py3-none-any.whl"
    for at in [f"download/v{version}", *(["latest/download"] if newest else [])]:
        (page / at).mkdir(parents=True, exist_ok=True)
        (page / at / "SHA256SUMS").write_text(f"{hashlib.sha256(wheel).hexdigest()}  {name}\n")
    (page / f"download/v{version}" / name).write_bytes(wheel)


def test_back_installs_the_release_that_was_here_before(github, monkeypatch, capsys):
    page, ran = github
    monkeypatch.setenv("XDG_DATA_HOME", str(page / "data"))
    publish(page, "0.2.9", b"PK the one before")
    assert update() == 0 and release.before("0.2.10") == ("0.2.9", "")  # installed by install.sh: its SHA256 isn't known
    del ran[:]
    (entry := starter._file(starter.X11)).parent.mkdir(parents=True)
    entry.write_text(starter.MARK)
    assert update(back=True) == 0 and not entry.exists()  # an older mentat doesn't know this one
    assert ran == [(["/bin/uv", "tool", "install", "--offline", "--force", "--link-mode=copy", "--python", os.path.realpath(sys.executable)], "mentat-0.2.9-py3-none-any.whl", b"PK the one before"),
                   ["/bin/mentat", "update", "--ext-only"]]
    assert json.loads((release.folder() / "before.json").read_text()) == {"left": "0.2.10"}  # so nothing offers it again
    del ran[:]
    assert update(back=True) == 1 and ran == [] and "doesn't know of a version before it" in "".join(capsys.readouterr())


def test_going_back_loads_nothing_from_the_older_version(github, monkeypatch):
    """Once uv has replaced the files, a module that isn't loaded yet would come from the older mentat."""
    publish(github[0], "0.2.9", b"PK the one before")
    monkeypatch.setenv("XDG_DATA_HOME", str(github[0] / "data"))
    release.replaced("0.2.9", "0.2.10")
    monkeypatch.setattr(cli, "__version__", "0.2.10")
    monkeypatch.delitem(sys.modules, "mentat.starter")
    monkeypatch.delattr("mentat.starter")
    install = release._run

    def swapped(cmd, env, **kw):
        if "--offline" in cmd:
            monkeypatch.setitem(sys.modules, "mentat.starter", None)  # an import from here on fails
            monkeypatch.delattr("mentat.starter", raising=False)
        return install(cmd, env, **kw)
    monkeypatch.setattr(release, "_run", swapped)
    assert update(back=True) == 0


def test_a_new_mentat_that_breaks_in_its_setup_can_be_left_again(github, monkeypatch, capsys):
    page, ran = github
    publish(page, "0.2.9", b"PK the one before")
    monkeypatch.setattr(cli.subprocess, "run", lambda cmd, **kw: argparse.Namespace(returncode=1))  # it notes nothing
    assert update() == 1 and "To go back to 0.2.9: mentat update --back" in "".join(capsys.readouterr())
    monkeypatch.setattr(cli, "__version__", "0.2.10")
    monkeypatch.setitem(sys.modules, "mentat.starter", None)  # its page can't be loaded
    monkeypatch.delattr("mentat.starter", raising=False)
    monkeypatch.setattr(cli.subprocess, "run", lambda cmd, **kw: argparse.Namespace(returncode=0))
    assert update(back=True) == 0 and ran[-1][1:] == ("mentat-0.2.9-py3-none-any.whl", b"PK the one before")


def test_a_release_that_changed_since_is_not_gone_back_to(github, capsys):
    page, ran = github
    publish(page, "0.2.10", WHEEL, newest=True)
    assert update() == 0
    publish(page, "0.2.11", b"PK newer", newest=True)
    assert update() == 0 and release.before("0.2.11") == ("0.2.10", hashlib.sha256(WHEEL).hexdigest())
    assert release.published("0.2.10", hashlib.sha256(WHEEL).hexdigest()) and (release.folder() / NAME).is_file()  # kept for the way back
    publish(page, "0.2.10", b"PK another one under the same version")
    (release.folder() / NAME).unlink()
    del ran[:]
    assert update(back=True) == 1 and ran == [] and "is not the one you had" in "".join(capsys.readouterr())
    publish(page, "0.2.10", WHEEL)
    assert update(back=True) == 0 and ran[0][1:] == (NAME, WHEEL)


@pytest.mark.parametrize("said, stamp, want", [
    ("0.2.9", None, "0.2.9"), (None, {"version": "0.2.9", "commit": "", "channel": "prod"}, "0.2.9"),  # the second: from a version that doesn't say it
    ("-", {"version": "0.2.9", "commit": "", "channel": "prod"}, None), (None, {"version": "0.2.9", "commit": "abc", "channel": "prod"}, None),
    (None, {"version": "0.2.9", "commit": "", "channel": "editable"}, None),
    ("0.2.10", None, None), ("0.2.11", None, None), (None, None, None), ("0.2.7", None, None)])  # nothing older is known, or it is too old
def test_what_an_update_replaced(github, monkeypatch, said, stamp, want):
    release.replaced("0.2.8", "0.2.9")  # 0.2.9's note says nothing about 0.2.10
    monkeypatch.setattr(cli, "__version__", "0.2.10")
    monkeypatch.setattr(cli.daemons, "read_installed_stamp", lambda: stamp)
    if said:
        monkeypatch.setenv(release.FROM, said)
    cli._replaced()
    assert (release.before("0.2.10") or [None])[0] == want and release.FROM not in cli.os.environ


def test_the_first_update_of_0_2_1184_knows_the_way_back(github, monkeypatch):
    """Its installer left no stamp, so all that tells of it is the wheel that its update downloaded."""
    monkeypatch.setattr(cli, "__version__", "0.2.1300")
    cli._replaced()
    assert release.before("0.2.1300") is None  # `mentat update --ext-only` by hand, after a new install
    release.folder().mkdir(parents=True)
    (release.folder() / "mentat-0.2.1300-py3-none-any.whl").write_bytes(WHEEL)
    cli._replaced()
    assert release.before("0.2.1300") == ("0.2.1184", "")


def test_the_same_version_again_keeps_what_is_known(github):
    release.replaced(f"0.2.9 {'a' * 64}", "0.2.10")
    for again in ("0.2.10", "0.2.11", "0.2.9"):  # itself, a step back, and the stamp after a killed update
        release.replaced(again, "0.2.10")
        assert release.before("0.2.10") == ("0.2.9", "a" * 64)


@pytest.mark.parametrize("note", ["", "[]", "{}", '{"now": "0.2.10", "back": 9}', '{"now": "0.2.10", "back": "../0.2.9"}', '{"now": "0.2.10", "back": "0.2.10"}'])
def test_a_broken_note_is_no_way_back(github, note):
    release.folder().mkdir(parents=True)
    (release.folder() / "before.json").write_text(note)
    assert release.before("0.2.10") is None


def test_a_dry_run_changes_nothing(github, monkeypatch):
    release.replaced("0.2.9", "0.2.10")
    note, would = (release.folder() / "before.json").read_text(), []
    monkeypatch.setattr(cli, "__version__", "0.2.10")
    monkeypatch.setattr(cli, "detect", lambda: argparse.Namespace(os="other"))
    monkeypatch.setattr(cli, "setup_app", lambda r, m, quiet: None)
    monkeypatch.setattr(cli.Runner, "run", lambda self, cmd, **kw: would.append(cmd[-1]))
    monkeypatch.setattr(release, "_get", lambda *a: pytest.fail("a request left"))
    assert update(back=True, dry_run=True) == 0 and would == ["mentat-0.2.9-py3-none-any.whl"]
    assert (release.folder() / "before.json").read_text() == note


@pytest.mark.parametrize("stamp, ext_only, asked", [(None, False, 0), ("old", False, 1), (None, True, 1), ("same", False, 0)])
def test_an_update_that_finds_nothing_newer_leaves_a_page_of_this_version_alone(monkeypatch, stamp, ext_only, asked):
    rung = []
    monkeypatch.setattr(cli, "__version__", "0.2.10")
    monkeypatch.setattr(release, "newest", lambda: ("0.2.10", ""))
    monkeypatch.setattr(cli.daemons, "current_build", lambda: "same")
    monkeypatch.setattr(cli.daemons, "read_installed_stamp", lambda: stamp)
    monkeypatch.setattr(cli, "_where", lambda m: "")
    for name in ("detect", "setup_app", "_replaced", "_warn_stale_daemons", "_models_after_update", "_news"):
        monkeypatch.setattr(cli, name, lambda *a, **k: None)
    monkeypatch.setattr("mentat.starter.renew", lambda: rung.append(1))
    assert cli.cmd_update(argparse.Namespace(dry_run=False, ext_only=ext_only, back=False)) == 0
    assert len(rung) == asked


@pytest.mark.parametrize("stamp, was, told", [("old", "0.2.9", True), ("same", "0.2.9", False), ("old", "", False)])
def test_an_update_ends_with_what_is_new(github, monkeypatch, tmp_path, capsys, stamp, was, told):
    (tmp_path / "news.txt").write_text("What's new:\n  - Tabs\n")
    monkeypatch.setattr(cli, "__file__", str(tmp_path / "cli.py"))
    monkeypatch.setattr(cli, "__version__", "0.2.10")
    monkeypatch.setattr(cli.daemons, "current_build", lambda: "same")
    monkeypatch.setattr(cli.daemons, "read_installed_stamp", lambda: stamp)
    monkeypatch.setattr(cli, "_where", lambda m: "")
    for name in ("detect", "setup_app", "_replaced", "_warn_stale_daemons"):
        monkeypatch.setattr(cli, name, lambda *a, **k: None)
    monkeypatch.setattr(cli, "_models_after_update", lambda r: print("models"))
    monkeypatch.setattr("mentat.starter.renew", lambda: None)
    if was:
        release.replaced(was, "0.2.10")
    assert cli.cmd_update(argparse.Namespace(dry_run=False, ext_only=True, back=False)) == 0
    got = capsys.readouterr().out
    assert got.endswith(f"models\n\n  What's new:\n    - Tabs\n  More: {release.NOTES}/0.2.10/\n\n") is told
    for raw in (b"", b"\xff\xfe", b"\x1b[2J\n", None):  # nothing, not text, only an order to the terminal, not a release
        (tmp_path / "news.txt").unlink()
        if raw is not None:
            (tmp_path / "news.txt").write_bytes(raw)
        cli._news()
        assert capsys.readouterr().out == ""


def test_uv_is_never_a_projects_own(monkeypatch, tmp_path):
    for name in ("project/.venv/bin", "elsewhere/venv/bin", "tools"):
        (tmp_path / name).mkdir(parents=True)
        (tmp_path / name / "uv").write_text("#!/bin/sh\n")
        (tmp_path / name / "uv").chmod(0o755)
    monkeypatch.chdir(tmp_path / "project")
    monkeypatch.setenv("VIRTUAL_ENV", str(tmp_path / "elsewhere/venv"))
    monkeypatch.setenv("PATH", os.pathsep.join([".venv/bin", *(str(tmp_path / p) for p in ("project/.venv/bin", "elsewhere/venv/bin", "tools"))]))
    assert release.uv() == str(tmp_path / "tools/uv")
    monkeypatch.chdir("/")  # no project, though everything lies in it
    monkeypatch.setenv("PATH", os.pathsep.join(str(tmp_path / p) for p in ("elsewhere/venv/bin", "tools")))
    assert release.uv() == str(tmp_path / "tools/uv")


def test_uninstall_takes_mentats_python_along(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    own, other = Path(release.own_python()["UV_PYTHON_INSTALL_DIR"]), tmp_path / ".local/share/uv/python"
    tool = tmp_path / "tools/mentat"
    for d in (own / "cpython-3.14", other, tool):
        d.mkdir(parents=True)
    (tool / "uv-receipt.toml").write_text("")
    monkeypatch.setattr(cli.sys, "prefix", str(tool))
    answer = argparse.Namespace(returncode=1, stderr="busy")
    monkeypatch.setattr(cli.subprocess, "run", lambda *a, **k: answer)
    with pytest.raises(RuntimeError):
        cli._remove_program(cli.Runner())
    assert own.is_dir()  # mentat is still there and needs it
    answer.returncode = 0
    assert cli._remove_program(cli.Runner()) and not own.exists() and other.is_dir()


def test_an_update_ends_well_on_windows_own_python(tmp_path):
    """It has no fcntl, which the app entry and the page need. The new version does this part of each update, after it is in place."""
    script = """if True:
        import sys
        for name in ("fcntl", "termios", "pty", "tty", "resource", "pwd", "grp"):
            sys.modules[name] = None
        from mentat import cli, daemons, release
        cli.detect = lambda: cli.Machine(os="windows", gpu_name=None, vram_gb=0, ram_gb=16)
        cli.__version__ = daemons.__version__ = "0.2.1200"
        sys.platform = "win32"
        done = cli.cmd_update(cli.build_parser().parse_args(["update", "--ext-only"]))
        sys.platform = "linux"
        assert not done and daemons.read_installed_stamp()["version"] == "0.2.1200" and release.before("0.2.1200")[0] == "0.2.1199"
    """
    env = {**os.environ, "HOME": str(tmp_path), "MENTAT_CACHE_DIR": str(tmp_path / "cache"), release.FROM: "0.2.1199"}
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, env=env)
    assert done.returncode == 0 and "0.2.1200 is installed." in done.stdout and "Sandbox" not in done.stdout, done.stdout + done.stderr
