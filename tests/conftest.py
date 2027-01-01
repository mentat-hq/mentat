"""Shared test setup."""

from __future__ import annotations

import itertools
import os
import re
import runpy
import shlex
import shutil
import signal
import sys
import tempfile
import zlib
from pathlib import Path

import pytest

# A script that starts us with `&`, as scripts/prepush.sh does, has Ctrl+C (and Ctrl+\) ignored in us, in every worker and in
# every program that a test starts. The tests about Ctrl+C could only fail then, so both work again before anything starts.
for _sign, _usual in ((signal.SIGINT, signal.default_int_handler), (getattr(signal, "SIGQUIT", None), signal.SIG_DFL)):
    if _sign and signal.getsignal(_sign) is signal.SIG_IGN:
        signal.signal(_sign, _usual)

_COUNT = itertools.count()
# All of it stays in the usual place, also where that is memory: it is small, and some tests are about a project in /tmp.
_TEMP = os.environ.setdefault("PYTEST_DEBUG_TEMPROOT", tempfile.gettempdir())
_which = shutil.which  # tests put their own in its place
# Programs that show something on the person's screen, or change the computer. A test makes up its own, in a folder of its own.
_SHOWS = {"code", "code-insiders", "codium", "cursor", "xdg-open", "gio", "gtk-launch", "wslview", "open", "notify-send", "firefox", "explorer.exe", "cmd.exe", "powershell.exe"}
_CHANGE = {"sudo", "pkexec", "systemctl", "loginctl", "tailscale", "crontab", "apt-get", "apt", "dnf", "snap", "vastai"}
_LOOKS = {"show", "status", "is-active", "is-enabled", "cat", "list-units"}


def _made_up_home() -> tuple[Path, Path | None]:
    """The person's home, and the empty one that every test and every program it starts gets instead (HOME), before mentat is
    imported. There is no screen, no session bus and no sign-in either: nothing can show a window or change a service."""
    real = Path(os.environ.setdefault("MENTAT_TESTS_REAL_HOME", str(Path.home())))
    if os.environ.get("MENTAT_TESTS_HOME") == str(Path.home()):  # a worker of pytest-xdist: the first process made it
        return real, None
    folder = runpy.run_path(str(Path(__file__).resolve().parents[1] / "bench/selfhost/scratch.py"))["folder"]
    made, tmp = (folder(f"mentat-tests-{x}-", Path(_TEMP)) for x in ("run", "tmp"))  # apart: mentat's sandbox shows `made` to every command
    home, bin_, run = (made / x for x in ("home", "bin", "run"))  # `run` is empty: mentat names the real one itself where the variable is missing
    home.mkdir(), bin_.mkdir(), run.mkdir(0o700)
    for name in _SHOWS | _CHANGE:  # for the shells and programs that a test starts, where the guard below doesn't see it
        if at := _which(name):
            looks = "|".join(f'*" {w} "*' for w in sorted(_LOOKS))
            look = f'case " $* " in {looks}) exec {shlex.quote(at)} "$@";; esac\n' if name == "systemctl" else ""
            (bin_ / name).write_text(f'#!/bin/sh\n{look}echo "start a program of this computer: {name} $*" >> "${{TESTS_TRIED:-/dev/null}}"\necho "a test tried to start {name}" >&2\nexit 97\n')
            (bin_ / name).chmod(0o755)
    os.environ.setdefault("UV_CACHE_DIR", str(real / ".cache/uv"))
    os.environ.setdefault("UV_PYTHON_INSTALL_DIR", str(real / ".local/share/uv/python"))
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(real / ".cache/ms-playwright"))
    for name in list(os.environ):
        if name in ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "BROWSER", "DBUS_SESSION_BUS_ADDRESS", "SSH_AUTH_SOCK") or name.startswith(("XDG_", "VSCODE_")):
            del os.environ[name]
    os.environ["HOME"] = os.environ["USERPROFILE"] = os.environ["MENTAT_TESTS_HOME"] = str(home)
    os.environ.update(XDG_RUNTIME_DIR=str(run), PATH=f"{bin_}{os.pathsep}{os.environ['PATH']}")
    os.environ["TMPDIR"] = tempfile.tempdir = str(tmp)  # what a test or its programs leave in there goes with it
    return real, made


REAL_HOME, _MADE = _made_up_home()
_REPO = Path(__file__).resolve().parents[1]
_BIN = str(Path(os.environ["HOME"]).parent / "bin")
_SAID = Path(_BIN).parent / f"tried-{os.getpid()}"  # by the programs in there
os.environ["TESTS_TRIED"] = str(_SAID)


def _may_change() -> tuple[str, ...]:
    """What tests may change in the person's home: this checkout, with its own git folder when it is a worktree, and uv's cache."""
    git = _REPO / ".git"
    own = git.read_text().split("gitdir:")[-1].strip() if git.is_file() else git
    return tuple({f(p) + os.sep for p in (_REPO, own, os.environ["UV_CACHE_DIR"], _TEMP) for f in (os.path.abspath, os.path.realpath)})


_REAL, _FREE = tuple({f(REAL_HOME) + os.sep for f in (os.path.abspath, os.path.realpath)}), _may_change()
_CHANGES = {"os.remove": 1, "os.rename": 2, "os.mkdir": 1, "os.rmdir": 1, "os.truncate": 1, "os.symlink": 2, "os.link": 2, "shutil.rmtree": 1, "os.chmod": 1}  # how many paths
TRIED: list[str] = []  # also when the code under test caught the error


def _stop(what: str) -> None:
    TRIED.append(what)
    raise RuntimeError(f"a test tried to {what}")


def _program(words, env) -> None:
    words = [os.fsdecode(w) for w in words] if isinstance(words, (list, tuple)) else os.fsdecode(words).split()
    name = os.path.basename(words[0]) if words else ""
    tool = name == "uv" and "tool" in words[1:4] and not {"list", "dir"} & set(words)
    if not (name in _SHOWS or name in _CHANGE and not (name == "systemctl" and _LOOKS & set(words)) or tool):
        return
    env = os.environ if env is None else {os.fsdecode(k): os.fsdecode(v) for k, v in env.items()}
    if tool and all(os.path.realpath(env.get(k, "/")).startswith(os.path.realpath(_TEMP) + os.sep) for k in ("HOME", "UV_TOOL_DIR", "UV_TOOL_BIN_DIR")):
        return  # the real uv, but all that it installs goes into the test's own folder
    at = _which(words[0], path=env.get("PATH", os.defpath))
    if at and (os.path.dirname(at) == _BIN or not os.path.realpath(at).startswith(os.path.realpath(_TEMP) + os.sep)):
        _stop(f"start a program of this computer: {' '.join(words)[:200]}")


def _here() -> bool:
    try:
        return bool(os.getcwd())
    except FileNotFoundError:
        return False


def _guard(event: str, args: tuple) -> None:
    """A test that would change the person's own files, services or screen fails. HOME covers what the programs do that a test starts."""
    if event == "subprocess.Popen":
        return _program(args[1], args[3])
    if event in ("os.system", "os.posix_spawn", "os.exec"):
        return _program(args[0] if event == "os.system" else args[1], None if event == "os.system" else args[2])
    if event == "urllib.Request" and args[0].startswith("https://github.com/"):
        _stop(f"ask GitHub: {args[0]}")
    if event == "open":
        path, mode, flags = args
        changes = isinstance(mode, str) and set(mode) & set("wax+") or isinstance(flags, int) and flags & (
            os.O_WRONLY | os.O_RDWR | os.O_TRUNC | os.O_CREAT)
        paths = (path,) if changes else ()
    else:
        paths = args[1:2] if event == "os.symlink" else args[:_CHANGES.get(event, 0)]  # what a symlink leads to isn't changed
    for p in paths:
        if isinstance(p, (str, bytes, os.PathLike)):
            if not os.path.isabs(os.fsdecode(p)) and not _here():
                continue  # pytest deletes a folder step by step, by names alone, while the working folder is gone
            for at in {f(os.fsdecode(p)) + os.sep for f in (os.path.abspath, os.path.realpath)}:
                above = event in ("os.rename", "shutil.rmtree", "os.rmdir") and any(real.startswith(at) for real in _REAL)
                if above or at.startswith(_REAL) and not at.startswith(_FREE) and "/__pycache__/" not in at:
                    _stop(f"change this person's own {os.fsdecode(p)}")


sys.addaudithook(_guard)


def _part_of(name: str, parts: int) -> int:
    """Which part of the tests this one is in, from 1. By its name alone, so every process and every machine agrees (hash() differs
    per process), and a test with several cases stays together."""
    return zlib.crc32(name.split("[")[0].encode()) % parts + 1


def pytest_collection_modifyitems(config, items):
    """MENTAT_TESTS_PART=2/3 runs the second of three parts, as ci.yml does. Without it, everything runs."""
    said = os.environ.get("MENTAT_TESTS_PART", "")
    if not said:
        return
    m = re.fullmatch(r"([1-9])/([1-9])", said)
    if not m or int(m[1]) > int(m[2]):
        raise pytest.UsageError(f"MENTAT_TESTS_PART={said}: expected K/N, such as 2/3")
    kept, left = [], []
    for item in items:
        (kept if _part_of(item.nodeid, int(m[2])) == int(m[1]) else left).append(item)
    config.hook.pytest_deselected(items=left)
    items[:] = kept


@pytest.fixture(autouse=True)
def _nothing_real():
    TRIED.clear()
    _SAID.unlink(missing_ok=True)
    yield
    if _SAID.exists():
        TRIED.extend(_SAID.read_text().splitlines())
    assert not TRIED, f"a test tried to {TRIED[0]}"


def pytest_configure(config):
    """The sandbox keeps a list and downloads per project, already while the tests are collected. For a made-up home they stay there.
    The folder of `home` is looked through before each command, so what grows with each test is kept out of it."""
    from mentat import sietch

    real, store, boxes, own = Path.home().resolve(), sietch._store, sietch._boxes, Path(tempfile.mkdtemp(prefix="mentat-tests-"))
    config.add_cleanup(lambda: [shutil.rmtree(p, ignore_errors=True) for p in (own, _MADE) if p])
    sietch._store = lambda home: own if home == real else store(home)
    sietch._boxes = lambda: own / "box" if Path.home().resolve() == real else boxes()


@pytest.fixture(autouse=True)
def _no_real_engine(monkeypatch, tmp_path_factory):
    """Tests must never reach, start or download into this machine's own engine, or install a package."""
    from mentat import (
        boxsetup,
        demo,
        dockerhub,
        engine,
        enginebuild,
        gpuqueue,
        llamacpp,
        ollama,
        ownfolders,
        presets,
        settings,
    )
    from mentat.erg import duck
    monkeypatch.setattr(boxsetup, "install", lambda r, asked=True, question=True: "")
    if sys.platform.startswith("linux"):  # not the person's own app menu, service or running page (tests/test_starter.py makes them up)
        from mentat import starter, webnotify
        monkeypatch.setattr(webnotify, "send", lambda *a: False)  # nor their notifications
        for name, nothing in {"program": lambda: None, "ask": lambda folders=(): None, "remove": lambda wsl: [], "renew": lambda: None}.items():
            monkeypatch.setattr(starter, name, nothing)

    def no_download(repo):
        raise OSError(f"a test tried to download {repo}")

    none = tmp_path_factory.getbasetemp() / "no-engine"
    monkeypatch.setattr(ollama, "DROPIN", none / "ollama.conf")  # `mentat uninstall` removes the real one with sudo
    monkeypatch.setattr(engine, "DIR", none)
    monkeypatch.setattr(engine, "MODELS", none / "models")
    monkeypatch.setattr(llamacpp, "KEY_FILE", none / "key")
    monkeypatch.setattr(llamacpp, "CONFIG", none / "choice")
    monkeypatch.setattr(ollama, "RULE", none / "offline.nft")
    monkeypatch.setattr(ollama, "RULE_UNIT", none / "offline.service")
    monkeypatch.setattr(demo, "DEFAULT_PATH", none / "mentat-demo")
    monkeypatch.setattr(demo, "_prefill_file", lambda: none / "prefill.json")  # the message typed into the person's panel
    monkeypatch.setattr(presets, "path", lambda: none / "auto-presets.json")  # not the person's own presets
    monkeypatch.setattr(settings, "folder", lambda: none / "config")  # nor their settings
    shutil.rmtree(none / "config", ignore_errors=True)
    monkeypatch.setattr(gpuqueue, "LOCK", str(none / "gpu.lock"))  # not this machine's real GPU queue
    monkeypatch.setattr(ownfolders, "close", lambda: None)  # nor close this person's folders: a program that a test starts does
    monkeypatch.setattr(dockerhub, "token", no_download)
    monkeypatch.setattr(enginebuild, "URL", "http://127.0.0.1:9/")
    monkeypatch.setattr(duck, "URL", "http://127.0.0.1:9/")
    # `mentat models ensure` never starts a real download (#437)
    monkeypatch.setenv("MENTAT_MODEL_ENSURE", "off")


@pytest.fixture
def duckdb(monkeypatch, tmp_path_factory):
    """The real DuckDB, from the dev dependencies instead of the internet."""
    import duckdb_cli

    from mentat import engine
    from mentat.erg import duck
    monkeypatch.setattr(engine, "DIR", tmp_path_factory.mktemp("engine"))
    duck.program().parent.mkdir(parents=True)
    duck.program().symlink_to(Path(duckdb_cli.__file__).parent / "duckdb")
    return duck.program()


@pytest.fixture(autouse=True)
def _not_the_persons_own_settings(monkeypatch, tmp_path_factory):
    """Tests must never write to this person's own allowed commands, folders and SSH hosts. A home that a test
    makes up is fine. Other files of mentat's in the real home have no place of their own here: changing one fails, see above."""
    from mentat import access, ssh, tui

    real, own, start = Path.home().resolve(), tmp_path_factory.getbasetemp() / f"settings-{next(_COUNT)}", access.Access.__init__

    def init(self, *args, **kwargs):
        start(self, *args, **kwargs)
        if self.home == real:
            self.store = own / "access.json"
    monkeypatch.setattr(access.Access, "__init__", init)
    store = tui._store
    monkeypatch.setattr(tui, "_store", lambda: own / "access.json" if Path.home().resolve() == real else store())
    monkeypatch.setattr(ssh, "DEFAULT_SSH_USERS_PATH", own / "ssh_users.json")
    monkeypatch.setattr(ssh, "DEFAULT_HOST_RULES_PATH", own / "hosts.json")
    monkeypatch.setattr(ssh, "DEFAULT_KNOWN_HOSTS_PATH", own / "known_hosts")


@pytest.fixture(autouse=True)
def _same_hardware_tier_everywhere(monkeypatch, tmp_path_factory):
    """Tests must not depend on the machine's GPU or shell env: clear all MENTAT_* and OLLAMA_* vars
    around every test (keeping MENTAT_SSH_HOSTS for live SSH tests) and pin tier/trace defaults."""
    import os

    keep = {"MENTAT_SSH_HOSTS"}
    for k in list(os.environ):
        if (k.startswith(("MENTAT_", "OLLAMA_", "GIT_"))) and k not in keep:
            monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MENTAT_HW", "full")
    monkeypatch.setenv("MENTAT_VRAM_GB", "16")  # the full tier has two models, by the card's memory
    monkeypatch.setenv("MENTAT_LLAMACPP_API", "http://127.0.0.1:9")  # nothing listens: never this machine's own server
    models = tmp_path_factory.getbasetemp() / "no-engine" / "models"
    models.mkdir(parents=True, exist_ok=True)  # else the sandbox opens the folder above: every test's, each secret in it hidden by itself
    monkeypatch.setenv("MENTAT_MODELS_DIR", str(models))
    monkeypatch.setenv("MENTAT_MODEL_ENSURE", "off")
    monkeypatch.setenv("MENTAT_TRACE", "0")
    monkeypatch.setenv("MENTAT_SETTINGS", "off")  # the extension (node tests) must not write this person's settings
    yield
    for k in list(os.environ):
        if (k.startswith(("MENTAT_", "OLLAMA_", "GIT_"))) and k not in keep:
            os.environ.pop(k, None)
