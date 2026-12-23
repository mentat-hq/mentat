"""mentat's model list (model_sources.json), and the saved on/off choice of download sources.

Every model comes from Docker Hub, from a copy pinned by digest (engine.get). The Ollama library and Hugging Face are
left in the saved choice only because Settings > Model sources still shows all three: turning them on or off changes
nothing, turning Docker Hub off stops downloads (#706). MENTAT_MODEL_SOURCES (e.g. "docker") overrides the saved choice.
"""

from __future__ import annotations

import json
import os
from importlib import resources
from pathlib import Path

SOURCES = ("docker", "ollama", "hf")
CONFIG = Path(os.environ.get("MENTAT_SOURCES_FILE") or Path.home() / ".config" / "mentat" / "sources.json")


def catalog() -> dict[str, dict]:
    return json.loads(resources.files("mentat").joinpath("model_sources.json").read_text())["models"]


def _read_config() -> dict:
    try:
        cfg = json.loads(CONFIG.read_text())
    except (OSError, ValueError):
        return {}
    return cfg if isinstance(cfg, dict) else {}


def enabled() -> list[str]:
    """Sources to try, in order: MENTAT_MODEL_SOURCES, else docker, ollama, hf minus the ones turned off."""
    env = os.environ.get("MENTAT_MODEL_SOURCES", "").strip()
    if env:
        names = [p.strip() for p in env.split(",") if p.strip()]
        unknown = [n for n in names if n not in SOURCES]
        if unknown:
            raise ValueError(f"MENTAT_MODEL_SOURCES: unknown source {', '.join(unknown)}; use {', '.join(SOURCES)}")
        return names
    off = set(_read_config().get("off", []))
    return [s for s in SOURCES if s not in off]


def set_enabled(source: str, on: bool) -> list[str]:
    if source not in SOURCES:
        raise ValueError(f"unknown source {source!r}; choose from {', '.join(SOURCES)}")
    cfg = _read_config()
    off = [s for s in cfg.get("off", []) if s in SOURCES and s != source] + ([] if on else [source])
    if len(off) == len(SOURCES):
        raise ValueError("at least one source must stay on")
    cfg["off"] = off
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG.with_name(f"{CONFIG.name}.tmp-{os.getpid()}")  # write then rename: a reader never sees half a file
    tmp.write_text(json.dumps(cfg, indent=2) + "\n")
    tmp.replace(CONFIG)
    return enabled()


def describe() -> str:
    on = enabled()
    rows = [f"  {s:7s} {'on ' if s in on else 'off'}" for s in SOURCES]
    note = "  (MENTAT_MODEL_SOURCES overrides this run)" if os.environ.get("MENTAT_MODEL_SOURCES") else ""
    return "Model sources, tried in this order:\n" + "\n".join(rows) + ("\n" + note if note else "")
