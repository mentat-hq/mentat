"""Shared test setup."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _no_real_engine(monkeypatch, tmp_path_factory):
    """Tests must never reach, start or download into this machine's own engine."""
    from mentat import dockerhub, engine, enginebuild, gpuqueue, llamacpp, offline, ollama

    def no_download(repo):
        raise OSError(f"a test tried to download {repo}")

    none = tmp_path_factory.getbasetemp() / "no-engine"
    monkeypatch.setattr(ollama, "local_models", lambda: [])
    monkeypatch.setattr(engine, "DIR", none)
    monkeypatch.setattr(engine, "MODELS", none / "models")
    monkeypatch.setattr(llamacpp, "KEY_FILE", none / "key")
    monkeypatch.setattr(llamacpp, "CONFIG", none / "choice")
    monkeypatch.setattr(offline, "FLAG", none / "offline")
    monkeypatch.setattr(gpuqueue, "LOCK", str(none / "gpu.lock"))  # not this machine's real GPU queue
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
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")  # not whatever this machine's ~/.config/mentat/engine says
    monkeypatch.setenv("MENTAT_LLAMACPP_API", "http://127.0.0.1:9")  # nothing listens: never this machine's own server
    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path_factory.getbasetemp() / "no-engine" / "models"))
    monkeypatch.setenv("MENTAT_MODEL_ENSURE", "off")
    monkeypatch.setenv("MENTAT_TRACE", "0")
    yield
    for k in list(os.environ):
        if (k.startswith(("MENTAT_", "OLLAMA_", "GIT_"))) and k not in keep:
            os.environ.pop(k, None)


@pytest.fixture
def on_ollama(monkeypatch):
    """For a test of the Ollama path itself. It goes away with that path (#706)."""
    monkeypatch.setenv("MENTAT_ENGINE", "ollama")
