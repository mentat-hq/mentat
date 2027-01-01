"""Secrets of a database sign-in on this computer, each under a name: in the desktop's password store, never in a file of mentat's own.

The store, such as GNOME Keyring, is asked through its own program, secret-tool. Without one, as on most servers and in WSL, a secret is known until
mentat ends. A store that commands in the sandbox (sietch.py) could reach counts as none. It can wait for the person to unlock it."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import time

PHRASES = ("PRIVATE_KEY_PASSPHRASE", "SNOWSQL_PRIVATE_KEY_PASSPHRASE")  # where a job without a terminal can have the password of a Snowflake key file. The names of Snowflake's own `snow` and SnowSQL, so that one setup serves both
_PLACES = "/usr/bin:/usr/local/bin:/run/current-system/sw/bin"  # not the PATH: the project could have put a program of that name there
_WAIT = 25  # seconds for one of the three below. Snowflake's driver gives up after 30
PAUSE = 600  # seconds after a store that didn't answer, so that nobody waits for it again and again
_known: dict[str, str] = {}
_again = 0.0


def _bus() -> str:
    """The way to the store, or "" unless it is a file in /run, which the sandbox hides. It doesn't hide an abstract socket, as some remote desktops have."""
    bus = os.environ.get("DBUS_SESSION_BUS_ADDRESS") or f"unix:path={os.environ.get('XDG_RUNTIME_DIR', '')}/bus"
    return bus if bus.startswith("unix:path=/run/") and ";" not in bus and ".." not in bus else ""


def _store(verb: str, name: str, *more: str, text: str = "", wait: float | None = None) -> str | None:
    """What secret-tool answers, or None. The secret goes through its input and output only, and the name as a hash: others on the computer see its arguments."""
    global _again
    tool, bus = shutil.which("secret-tool", path=_PLACES), _bus()
    if not tool or not bus or time.monotonic() < _again:
        return None
    try:
        done = subprocess.run([tool, verb, *more, "application", "mentat", "secret", hashlib.sha256(name.encode()).hexdigest()], input=text.encode(), capture_output=True, check=False,
                              env={**os.environ, "DBUS_SESSION_BUS_ADDRESS": bus}, cwd="/", timeout=wait or _WAIT)
    except subprocess.TimeoutExpired:
        _again = time.monotonic() + PAUSE
        return None
    except (OSError, UnicodeError):
        return None
    return None if done.returncode else done.stdout.decode(errors="replace")


def lasts() -> bool:
    """Whether a secret stays here after mentat ends, as far as one can tell without asking the store."""
    return bool(shutil.which("secret-tool", path=_PLACES) and _bus())


def find(name: str) -> str | None:
    if name not in _known and (kept := _store("lookup", name)):
        _known.setdefault(name, kept)  # one that came in meanwhile is newer
    return _known.get(name)


def put(name: str, secret: str) -> None:
    _known[name] = secret
    _store("store", name, "--label=mentat: database sign-in", text=secret)


def drop(name: str, refused: str) -> None:
    """This secret was refused. One that another chat or window has kept since then stays, so ask `find` again before the person has to sign in.
    A store that doesn't answer keeps the refused one, until it is refused again."""
    if _known.get(name) == refused:
        _known.pop(name, None)
    end = time.monotonic() + _WAIT
    # Looking comes first, because only that asks to unlock the store: clearing a locked one does nothing, without a word
    if _store("lookup", name) == refused:
        _store("clear", name, wait=max(1, end - time.monotonic()))
