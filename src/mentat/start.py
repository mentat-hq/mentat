"""Where the `mentat` command starts. It only passes on to cli.py, but two things also work when that is broken: `mentat update
--back`, and the click on mentat's icon (`web --app`), which has no terminal to say why nothing opens: lost.py's window does.
Nothing but the standard library is loaded here, and release.py and lost.py need no more than that."""

from __future__ import annotations

import contextlib
import json
import os
import sys

TOLD = "MENTAT_LOST"  # set by lost.py, which starts mentat again: tell it how that went, in a line that starts with this
_now = {"why": "", "other": False, "open": False, "told": ""}


def main() -> int:
    words = sys.argv[1:]
    if words == ["web", "--app"]:
        return _app()
    if words != ["update", "--back"]:
        from .cli import main as run
        return run()
    try:
        from .cli import main as run
        return run()
    except Exception as e:  # noqa: BLE001 - whatever it is, this is the way out of it
        print(f"  This mentat is broken ({type(e).__name__}: {e})", flush=True)
        return _back()


def offline() -> bool:
    from pathlib import Path
    on = (Path.home() / ".config" / "mentat" / "offline").exists()  # offline.FLAG
    with contextlib.suppress(Exception):  # that file may be broken too
        from .offline import is_on
        on = on or is_on()  # also by its older sign
    return on


def _back() -> int:
    from pathlib import Path

    from . import __version__, release
    if offline():
        flag = Path.home() / ".config" / "mentat" / "offline"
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


# ---------- the click on mentat's icon ----------

def failed(why: str, other: bool = False) -> None:
    """cli.py: no window opens, for this reason. other: it isn't this version's fault."""
    _now.update(why=why, other=other)


def opened() -> None:
    """cli.py: a browser shows mentat's page."""
    _now["open"] = True
    if _now["told"]:
        print(TOLD, "{}", flush=True)


def _app() -> int:
    _now.update(why="", other=False, open=False, told=os.environ.pop(TOLD, ""))
    error = None
    try:
        from .cli import main as run
        code = run()
        if not _now["why"]:
            return code
    except Exception as e:  # noqa: BLE001 - as above
        if _now["open"]:
            raise
        error, code = e, 1
        failed(f"{type(e).__name__}: {e}")
        print(f"  This mentat is broken ({_now['why']})", flush=True)
    if _now["told"]:
        print(TOLD, json.dumps({"why": _now["why"], "other": _now["other"]}), flush=True)
        return code
    with contextlib.suppress(Exception):  # what is broken may be needed for that window too: then the first error counts
        from . import lost
        return lost.show(_now["why"], _now["other"])
    if error:
        raise error
    return code
