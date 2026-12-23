"""mentat's model list (model_sources.json). Every model comes from Docker Hub, from a copy pinned by digest (engine.get)."""

from __future__ import annotations

import json
from importlib import resources


def catalog() -> dict[str, dict]:
    return json.loads(resources.files("mentat").joinpath("model_sources.json").read_text())["models"]
