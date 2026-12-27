"""Shared test setup."""

from __future__ import annotations

import itertools
import os
import shutil
import sys
from pathlib import Path

import pytest

_COUNT = itertools.count()
_OWN = [Path.home() / x for x in (".config/mentat", ".local/share/mentat")]
_REAL = tuple({f(p) + os.sep for p in _OWN for f in (os.path.abspath, os.path.realpath)})
_CHANGES = {"os.remove": 1, "os.rename": 2, "os.mkdir": 1, "os.rmdir": 1, "os.truncate": 1, "os.symlink": 2, "os.link": 2, "shutil.rmtree": 1, "os.chmod": 1}  # how many paths


def _stop_real_writes(event: str, args: tuple) -> None:
    """A test that changes this person's own mentat settings or chats fails. Not seen: a program that the test starts."""
    if event == "open":
        path, mode, flags = args
        changes = isinstance(mode, str) and set(mode) & set("wax+") or isinstance(flags, int) and flags & (
            os.O_WRONLY | os.O_RDWR | os.O_TRUNC | os.O_CREAT)
        paths = (path,) if changes else ()
    else:
        paths = args[:_CHANGES.get(event, 0)]
    for p in paths:
        if isinstance(p, (str, bytes, os.PathLike)):
            for at in {f(os.fsdecode(p)) + os.sep for f in (os.path.abspath, os.path.realpath)}:
                above = event in ("os.rename", "shutil.rmtree", "os.rmdir") and any(real.startswith(at) for real in _REAL)
                if above or at.startswith(_REAL):
                    raise RuntimeError(f"a test tried to change this person's own {os.fsdecode(p)}")


sys.addaudithook(_stop_real_writes)


def pytest_configure(config):
    """The sandbox keeps a list per project, already while the tests are collected. For a made-up home it stays there."""
    import tempfile

    from mentat import sietch

    real, store, own = Path.home().resolve(), sietch._store, Path(tempfile.mkdtemp(prefix="mentat-tests-"))
    config.add_cleanup(lambda: shutil.rmtree(own, ignore_errors=True))
    sietch._store = lambda home: own if home == real else store(home)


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
        newfolders,
        offline,
        ollama,
        ownfolders,
        presets,
        settings,
    )
    from mentat.erg import duck
    monkeypatch.setattr(boxsetup, "install", lambda r, asked=True, question=True: "")
    if sys.platform.startswith("linux"):  # not the person's own app menu, service or running page (tests/test_starter.py makes them up)
        from mentat import starter, takeout, webnotify
        monkeypatch.setattr(webnotify, "send", lambda *a: False)  # nor their notifications
        monkeypatch.setattr(takeout, "_sides", lambda wsl: [])  # nor the real VS Code (tests/test_takeout.py has its own)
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
    monkeypatch.setattr(offline, "FLAG", none / "offline")
    monkeypatch.setattr(demo, "DEFAULT_PATH", none / "mentat-demo")
    monkeypatch.setattr(demo, "_prefill_file", lambda: none / "prefill.json")  # the message typed into the person's panel
    monkeypatch.setattr(presets, "path", lambda: none / "auto-presets.json")  # not the person's own presets
    monkeypatch.setattr(settings, "folder", lambda: none / "config")  # nor their settings, here and in VS Code
    monkeypatch.setattr(settings, "vscode_file", lambda: None)
    shutil.rmtree(none / "config", ignore_errors=True)
    monkeypatch.setattr(gpuqueue, "LOCK", str(none / "gpu.lock"))  # not this machine's real GPU queue
    monkeypatch.setattr(ownfolders, "close", lambda: None)  # nor close this person's folders: a program that a test starts does
    monkeypatch.setattr(newfolders, "STEP", 1e-6)  # no VS Code watches the tests' folders
    monkeypatch.setattr(dockerhub, "token", no_download)
    monkeypatch.setattr(enginebuild, "URL", "http://127.0.0.1:9/")
    monkeypatch.setattr(duck, "URL", "http://127.0.0.1:9/")
    # The extension's activate() (node tests) and `mentat models ensure` never start a real download (#437)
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
    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path_factory.getbasetemp() / "no-engine" / "models"))
    monkeypatch.setenv("MENTAT_MODEL_ENSURE", "off")
    monkeypatch.setenv("MENTAT_TRACE", "0")
    monkeypatch.setenv("MENTAT_SETTINGS", "off")  # the extension (node tests) must not write this person's settings
    yield
    for k in list(os.environ):
        if (k.startswith(("MENTAT_", "OLLAMA_", "GIT_"))) and k not in keep:
            os.environ.pop(k, None)
