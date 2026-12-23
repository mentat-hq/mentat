"""Shared test setup."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _no_real_ollama_models(monkeypatch):
    """Tests must never reach a real Ollama (e.g. the cross-family reviewer on a dev machine)."""
    from mentat import gpuqueue, ollama

    monkeypatch.setattr(ollama, "local_models", lambda: [])
    monkeypatch.setattr(gpuqueue, "LOCK", "/dev/null/none")  # not this machine's real GPU queue
    # The extension's activate() (node tests) and `mentat models ensure` never start a real download (#437)
    monkeypatch.setenv("MENTAT_MODEL_ENSURE", "off")


@pytest.fixture(autouse=True)
def _same_hardware_tier_everywhere(monkeypatch):
    """Tests must not depend on the machine's GPU or shell env: clear all MENTAT_* and OLLAMA_* vars
    around every test (keeping MENTAT_SSH_HOSTS for live SSH tests) and pin tier/trace defaults."""
    import os

    keep = {"MENTAT_SSH_HOSTS"}
    for k in list(os.environ):
        if (k.startswith(("MENTAT_", "OLLAMA_", "GIT_"))) and k not in keep:
            monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MENTAT_HW", "full")
    monkeypatch.setenv("MENTAT_ENGINE", "ollama")  # not whatever this machine's ~/.config/mentat/engine says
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
