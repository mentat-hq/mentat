"""mentat's model list (model_sources.json). Every model comes from Docker Hub, from a copy pinned by digest (engine.get)."""

from __future__ import annotations

import json
from importlib import resources


def catalog() -> dict[str, dict]:
    return json.loads(resources.files("mentat").joinpath("model_sources.json").read_text())["models"]


def worker_effort(model: str) -> str:
    """The thinking level a worker with this model is asked for, or "" for the model's own."""
    return (catalog().get(model) or {}).get("worker_effort", "")
