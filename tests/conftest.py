"""Shared test setup."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _no_real_ollama_models(monkeypatch):
    """Tests must never reach a real Ollama (e.g. the cross-family reviewer on a dev machine)."""
    from mentat import ollama

    monkeypatch.setattr(ollama, "local_models", lambda: [])
    # The extension's activate() (node tests) and `mentat models ensure` never start a real download (#437)
    monkeypatch.setenv("MENTAT_MODEL_ENSURE", "off")


@pytest.fixture(autouse=True)
def _same_hardware_tier_everywhere(monkeypatch):
    """Tests must not depend on the machine's GPU (CI has none): the full tier unless a test picks another.
    hardware.apply_env writes the tier's limits into os.environ, so they are cleared around every test."""
    import os

    limits = ("MENTAT_MAX_CTX", "MENTAT_MAX_TURNS", "MENTAT_SLOW", "MENTAT_NUM_GPU", "MENTAT_VRAM_GB")
    for k in limits:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MENTAT_HW", "full")
    yield
    for k in limits:
        os.environ.pop(k, None)


@pytest.fixture(autouse=True)
def _no_trace_files(monkeypatch):
    """Test runs must not add trace records to the real ~/.local/share/mentat/traces (#384): QLoRA and the DOE read
    them as real use. tests/test_trace.py turns saving back on for its own checks."""
    monkeypatch.setenv("MENTAT_TRACE", "0")
    for k in ("MENTAT_TRACE_SOURCE", "MENTAT_EMPTY_DONE", "MENTAT_TRIMMED_REREAD", "MENTAT_AUTO_NOTES"):
        monkeypatch.delenv(k, raising=False)
