"""Shared test setup."""

from __future__ import annotations

import itertools
import os
import sys
from pathlib import Path

import pytest

_COUNT = itertools.count()
_REAL = tuple(str(Path.home() / x) + os.sep for x in (".config/mentat", ".local/share/mentat"))


def _stop_real_writes(event: str, args: tuple) -> None:
    """A test that would change this person's own mentat settings or chats fails instead."""
    if event == "open":
        path, mode, flags = args
        changes = isinstance(mode, str) and set(mode) & set("wax+") or isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR)
        paths = (path,) if changes else ()
    else:
        paths = args[:2] if event == "os.rename" else args[:1] if event in ("os.remove", "shutil.rmtree") else ()
    for p in paths:
        if isinstance(p, (str, bytes, os.PathLike)) and os.path.abspath(os.fsdecode(p)).startswith(_REAL):
            raise RuntimeError(f"a test tried to change this person's own {os.fsdecode(p)}")


sys.addaudithook(_stop_real_writes)


@pytest.fixture(autouse=True)
def _no_real_engine(monkeypatch, tmp_path_factory):
    """Tests must never reach, start or download into this machine's own engine."""
    from mentat import (
        demo,
        dockerhub,
        engine,
        enginebuild,
        gpuqueue,
        llamacpp,
        newfolders,
        offline,
        ollama,
        presets,
    )

    def no_download(repo):
        raise OSError(f"a test tried to download {repo}")

    none = tmp_path_factory.getbasetemp() / "no-engine"
    monkeypatch.setattr(ollama, "DROPIN", none / "ollama.conf")  # `mentat uninstall` removes the real one with sudo
    monkeypatch.setattr(engine, "DIR", none)
    monkeypatch.setattr(engine, "MODELS", none / "models")
    monkeypatch.setattr(llamacpp, "KEY_FILE", none / "key")
    monkeypatch.setattr(llamacpp, "CONFIG", none / "choice")
    monkeypatch.setattr(offline, "FLAG", none / "offline")
    monkeypatch.setattr(demo, "_prefill_file", lambda: none / "prefill.json")  # the message typed into the person's panel
    monkeypatch.setattr(presets, "path", lambda: none / "auto-presets.json")  # not the person's own presets
    monkeypatch.setattr(gpuqueue, "LOCK", str(none / "gpu.lock"))  # not this machine's real GPU queue
    monkeypatch.setattr(newfolders, "STEP", 1e-6)  # no VS Code watches the tests' folders
    monkeypatch.setattr(dockerhub, "token", no_download)
    monkeypatch.setattr(enginebuild, "URL", "http://127.0.0.1:9/")
    # The extension's activate() (node tests) and `mentat models ensure` never start a real download (#437)
    monkeypatch.setenv("MENTAT_MODEL_ENSURE", "off")


@pytest.fixture(autouse=True)
def _not_the_persons_own_settings(monkeypatch, tmp_path_factory):
    """Tests must never write to this person's own allowed commands, folders and SSH hosts. A home that a test makes up is fine."""
    from mentat import access, ssh

    real, own, start = Path.home().resolve(), tmp_path_factory.getbasetemp() / f"settings-{next(_COUNT)}", access.Access.__init__

    def init(self, *args, **kwargs):
        start(self, *args, **kwargs)
        if self.home == real:
            self.store = own / "access.json"
    monkeypatch.setattr(access.Access, "__init__", init)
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
    yield
    for k in list(os.environ):
        if (k.startswith(("MENTAT_", "OLLAMA_", "GIT_"))) and k not in keep:
            os.environ.pop(k, None)
