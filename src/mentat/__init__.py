"""mentat: one-command setup for local AI coding."""

from importlib.metadata import PackageNotFoundError, version as _version
from pathlib import Path


def _source_version() -> str | None:
    """In a source checkout (editable install, F5, CI) the extension runs from vscode-extension/ and reports
    package.json's version as-is, so the agent reports the same one and the two never look out of step."""
    import json
    pkg = Path(__file__).resolve().parent.parent.parent / "vscode-extension" / "package.json"
    try:
        return json.loads(pkg.read_text())["version"]
    except (OSError, ValueError, KeyError):
        return None


try:  # an installed wheel: set at build time from the commit count (src/mentat/vsix.py); never bumped in a PR
    __version__ = _source_version() or _version("mentat")
except PackageNotFoundError:
    __version__ = "0.0.0"
