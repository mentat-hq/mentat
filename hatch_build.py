"""Build hook (hatchling): mentat's version is made at build time, not committed (src/mentat/version.py)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from hatchling.metadata.plugin.interface import MetadataHookInterface

ROOT = Path(__file__).resolve().parent


class CustomMetadataHook(MetadataHookInterface):
    def update(self, metadata: dict) -> None:
        spec = importlib.util.spec_from_file_location("_mentat_version", ROOT / "src" / "mentat" / "version.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        metadata["version"] = mod.build_version(ROOT)
