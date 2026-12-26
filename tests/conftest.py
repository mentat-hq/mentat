"""Shared test setup."""

from __future__ import annotations

import shutil

import pytest


@pytest.fixture(autouse=True)
def _no_real_engine(monkeypatch, tmp_path_factory):
    """Tests must never reach, start or download into this machine's own engine."""
    from mentat import demo, dockerhub, engine, enginebuild, gpuqueue, llamacpp, newfolders, offline, ollama, presets, settings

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
    monkeypatch.setattr(settings, "folder", lambda: none / "config")  # nor their settings, here and in VS Code
    monkeypatch.setattr(settings, "vscode_file", lambda: None)
    shutil.rmtree(none / "config", ignore_errors=True)
    monkeypatch.setattr(gpuqueue, "LOCK", str(none / "gpu.lock"))  # not this machine's real GPU queue
    monkeypatch.setattr(newfolders, "STEP", 1e-6)  # no VS Code watches the tests' folders
    monkeypatch.setattr(dockerhub, "token", no_download)
    monkeypatch.setattr(enginebuild, "URL", "http://127.0.0.1:9/")
    # The extension's activate() (node tests) and `mentat models ensure` never start a real download (#437)
    monkeypatch.setenv("MENTAT_MODEL_ENSURE", "off")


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
