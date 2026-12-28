"""Where the `mentat` command starts. It only passes on to cli.py, but `mentat update --back` also works when that is broken:
nothing but the standard library is loaded here, and release.py needs no more than that."""

from __future__ import annotations

import contextlib
import sys


def main() -> int:
    if sys.argv[1:] != ["update", "--back"]:
        from .cli import main as run
        return run()
    try:
        from .cli import main as run
        return run()
    except Exception as e:  # noqa: BLE001 - whatever it is, this is the way out of it
        print(f"  This mentat is broken ({type(e).__name__}: {e})", flush=True)
        return _back()


def _back() -> int:
    from pathlib import Path

    from . import __version__, release
    flag = Path.home() / ".config" / "mentat" / "offline"  # offline.FLAG
    on = flag.exists()
    with contextlib.suppress(Exception):  # that file may be broken too
        from .offline import is_on
        on = on or is_on()  # also by its older sign
    if on:
        print("  [fail] offline mode is on, so nothing was changed. To allow it: "
              + (f"rm {flag}" if flag.exists() else "sudo systemctl disable mentat-offline.service"))  # the command for it may be broken too
        return 1
    if not (found := release.before(__version__)):
        print(f"  [fail] mentat {__version__} doesn't know of a version before it to go back to. Nothing was changed.")
        return 1
    print(f"  Going back from mentat {__version__} to {found[0]}", flush=True)
    try:
        release.put(found[0], release.published(*found), __version__)
        return release.settle(__version__)
    except (RuntimeError, OSError) as e:
        print(f"  [fail] {e}")
        return 1
