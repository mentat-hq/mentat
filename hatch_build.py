"""Build hooks (hatchling): mentat's version and its VS Code extension are made at build time, not committed.

The version is <major>.<minor> from vscode-extension/package.json plus the commit count (src/mentat/vsix.py),
and the wheel gets mentat/ext/mentat-agent.vsix packed from vscode-extension/ with that same version. So a
PR changes neither, and `uv tool install git+https://github.com/mentat-hq/mentat` still installs both.
"""

from __future__ import annotations

import atexit
import importlib.util
import shutil
import tempfile
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface
from hatchling.metadata.plugin.interface import MetadataHookInterface

ROOT = Path(__file__).resolve().parent


def _vsix():
    spec = importlib.util.spec_from_file_location("_mentat_vsix", ROOT / "src" / "mentat" / "vsix.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class CustomMetadataHook(MetadataHookInterface):
    def update(self, metadata: dict) -> None:
        metadata["version"] = _vsix().build_version(ROOT)


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict) -> None:
        if self.target_name != "wheel" or version == "editable":
            return  # an editable install packs the vsix on demand from vscode-extension/ (vscode.bundled_vsix)
        vsix = _vsix()
        tmp_dir = tempfile.mkdtemp(prefix="mentat-vsix-")
        self._vsix_tmp_dir = tmp_dir
        atexit.register(shutil.rmtree, tmp_dir, True)
        out = Path(tmp_dir) / "mentat-agent.vsix"
        vsix.build(ROOT / "vscode-extension", out, self.metadata.version)
        build_data["force_include"][str(out)] = "mentat/ext/mentat-agent.vsix"

    def finalize(self, version: str, build_data: dict, artifact_path: str) -> None:
        tmp_dir = getattr(self, "_vsix_tmp_dir", None)
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            self._vsix_tmp_dir = None
