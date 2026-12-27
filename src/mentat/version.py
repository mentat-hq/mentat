"""mentat's one version, and the line that tells the model which version it is.

The version is made when the wheel is built, not committed: BASE and the number of commits on the built commit
(`git rev-list --count HEAD`), so every merge to main is a new, higher version and no pull request has to bump
anything. hatch_build.py and the release workflow load this file by itself, so it imports nothing of mentat at the top."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

BASE = "0.2"


def build_version(root: Path) -> str:
    """mentat's version for a build of the checkout at `root` (see the module docstring).

    MENTAT_VERSION overrides it. Without git history (no .git, or a shallow clone, whose count would be too
    low) the patch is 0, which reads as "unknown build", never as a newer one."""
    if os.environ.get("MENTAT_VERSION"):
        return os.environ["MENTAT_VERSION"].strip()
    patch = 0
    try:
        git = lambda *a: subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True, timeout=20)
        if git("rev-parse", "--is-shallow-repository").stdout.strip() == "false":
            out = git("rev-list", "--count", "HEAD").stdout.strip()
            patch = int(out) if out.isdigit() else 0
    except (OSError, subprocess.TimeoutExpired):
        pass
    return f"{BASE}.{patch}"


def version_note() -> str:
    """One line for the system prompt, so "what version are you?" gets one clear answer."""
    from . import __version__
    return f"You are mentat {__version__}. Asked your version, answer \"mentat {__version__}\"; don't read it from files."
