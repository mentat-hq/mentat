"""mentat's one version, and the line that tells the model which version it is.

The VS Code extension and the Python package share one version (vscode-extension/package.json is the
source; scripts/build_vsix.py --bump copies it to pyproject.toml, __init__.py and uv.lock). At runtime the
installed extension and the installed agent can still differ, so the extension passes its own version in
MENTAT_EXT_VERSION and both go into the model's context and the "ready" event."""

from __future__ import annotations

import os

from . import __version__


def ext_version() -> str:
    """The VS Code extension's version, when the extension started this agent ("" from the CLI)."""
    return os.environ.get("MENTAT_EXT_VERSION", "").strip()[:40]


def versions() -> dict[str, str]:
    return {"version": __version__, "ext_version": ext_version()}


def version_note() -> str:
    """One line for the system prompt, so "what version are you?" gets one clear answer."""
    ext = ext_version()
    if not ext or ext == __version__:
        return (f"You are mentat {__version__} (the agent and the VS Code extension share this one version). "
                f"Asked your version, answer \"mentat {__version__}\"; don't read it from files.")
    return (f"You are mentat {__version__} (the agent); the VS Code extension running you is {ext}. "
            f"Asked your version, give both and say that Update mentat in the panel menu brings them in line.")
