"""Setup and update install what Sietch's sandbox needs (bubblewrap), so that it is on without anybody looking for it.

A password is asked for only when the package is missing, and an update asks once: a person who declined isn't asked by the
next one. What stops the sandbox apart from that, such as a limit of the system, is said and never changed here."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

from . import approvals, offline, sietch
from .system import Runner, sudo_prefix

ON = "Sandbox on: commands you haven't approved run in a closed box"


def _declined() -> Path:
    return Path.home() / ".local" / "share" / "mentat" / "no-bubblewrap"


def _commands(quiet: bool) -> list[list[str]]:
    """What installs it. `quiet`: nobody can type a password, so sudo gives up at once, and the lists aren't fetched first."""
    su = sudo_prefix(non_interactive=quiet)
    if shutil.which("apt-get"):
        return [*([] if quiet else [[*su, "apt-get", "update", "-q"]]), [*su, "apt-get", "install", "-y", "bubblewrap"]]
    return [[*su, "dnf", "install", "-y", "bubblewrap"]] if shutil.which("dnf") else []


def install(r: Runner, asked: bool = True) -> str:
    """Install bubblewrap if it is missing, then try the sandbox. Returns why it is off, or "". `asked`: the person ran setup
    or `mentat sietch on`, not an update. Never raises: mentat works without it."""
    why, mark = sietch.missing(), _declined()
    if why and sys.platform.startswith("linux") and not shutil.which("bwrap"):
        password = sudo_prefix()[:1] == ["sudo"]
        quiet = password and not sys.stdin.isatty()
        commands = [] if offline.is_on() else _commands(quiet)
        if not commands:
            return "Install the package bubblewrap to turn it on"
        if not asked and password and not quiet and mark.exists():
            return why
        try:
            if not quiet and not r.dry_run:
                print("  Sietch, the protection around commands, needs the package bubblewrap.")
            if password and not quiet and not r.dry_run:
                mark.parent.mkdir(parents=True, exist_ok=True)
                mark.touch()  # before the password: closing the window counts as a no too
            for cmd in commands:
                r.run(cmd, check=False)
        except (OSError, KeyboardInterrupt):
            print()
        if r.dry_run:
            return ""
        approvals._BWRAP_OK.clear()
        why = sietch.missing()
        if why and asked and not shutil.which("bwrap"):
            why = "The package bubblewrap wasn't installed, see above"
    if not why and not r.dry_run:
        mark.unlink(missing_ok=True)
    return why
