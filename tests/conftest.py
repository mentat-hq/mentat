"""Shared test setup."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _no_real_ollama_models(monkeypatch):
    """Tests must never reach a real Ollama (e.g. the cross-family reviewer on a dev machine)."""
    from mentat import ollama

    monkeypatch.setattr(ollama, "local_models", lambda: [])
