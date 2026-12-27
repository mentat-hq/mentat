"""Keeps a sandboxed command apart from the abstract sockets of the programs outside: those have no file that the sandbox
could hide. Linux does it from 6.12 on (Landlock). With its own network (MENTAT_NETGATE) a command is apart already.
"""
from __future__ import annotations

import contextlib
import ctypes
import functools
import os
import re
import sys


# Runs right before bwrap, never before nsenter: a scoped program can't enter another namespace. 444 and 446 are the same
# on every processor. The three numbers: no files, no ports, abstract sockets.
_START = """import ctypes, os, sys
call, num = ctypes.CDLL(None, use_errno=True), ctypes.c_long
rules = (ctypes.c_uint64 * 3)(0, 0, 1)
fd = call.syscall(num(444), rules, num(24), num(0))
if fd < 0 or call.prctl(38, num(1), num(0), num(0), num(0)) or call.syscall(num(446), num(fd), num(0)):
    sys.exit("mentat: the sandbox couldn't start: " + os.strerror(ctypes.get_errno()))
os.close(fd)
os.execv(sys.argv[1], sys.argv[1:])"""


@functools.cache
def _known() -> bool:
    """Whether this Linux has it."""
    try:
        return sys.platform.startswith("linux") and ctypes.CDLL(None).syscall(ctypes.c_long(444), None, ctypes.c_long(0), ctypes.c_long(1)) >= 6
    except (OSError, AttributeError):
        return False


def words() -> tuple[str, ...]:
    """What stands before bwrap. (): this Linux can't do it. When it can and the launcher fails, the command doesn't start."""
    return (sys.executable, "-ISc", _START) if _known() else ()


def _bus() -> bool:
    """Whether the session's bus, which knows the saved passwords, has an abstract address. Rare: most have a file."""
    if "unix:abstract=" in os.environ.get("DBUS_SESSION_BUS_ADDRESS", ""):
        return True
    try:
        with open("/proc/net/unix", errors="replace") as f:
            return bool(re.search(r"(?m)\s@/tmp/dbus-\S+$", f.read()))
    except OSError:
        return False


def others() -> bool:
    """A command in the sandbox could reach a socket of the person's own programs: the screen's (X11), an input method's, the bus.
    A service of the system doesn't count: any user's program may talk to it."""
    from .sietch import ROOM
    if not sys.platform.startswith("linux") or words() or ROOM.cut() and not ROOM.failed:
        return False
    try:
        with open("/proc/net/unix", errors="replace") as f:
            lines = [w for w in map(str.split, f) if len(w) > 7 and w[7].startswith("@") and int(w[3], 16) & 0x10000]  # it listens
        here = os.readlink("/proc/self/ns/pid")
    except OSError:
        return _bus()
    wsl = "microsoft" in os.uname().release.lower()  # its screen is Windows' own program, and only a pre-release of WSL has Linux 6.18
    if not wsl and any(re.fullmatch(r"@/tmp/\.X11-unix/X\d+", w[7]) for w in lines):  # the screen, also when root started it
        return True
    found = {f"socket:[{w[6]}]" for w in lines}
    return _bus() or bool(found) and any(found & _open_files(p, here) for p in os.listdir("/proc") if p.isdigit())


def _open_files(pid: str, here: str) -> set[str]:
    """What a program of this user has open. Not one in a room of its own, such as a command's server."""
    out = set()
    try:
        if os.stat(f"/proc/{pid}").st_uid != os.getuid() or os.readlink(f"/proc/{pid}/ns/pid") != here:
            return set()
        for n in os.listdir(f"/proc/{pid}/fd"):
            with contextlib.suppress(OSError):  # closed since
                out.add(os.readlink(f"/proc/{pid}/fd/{n}"))
    except OSError:
        pass  # it ended, or it isn't to be seen
    return out


def open_bus() -> bool:
    """A command in the sandbox could reach the session's bus, so the sandbox isn't good enough here."""
    from .sietch import ROOM
    return sys.platform.startswith("linux") and not words() and (ROOM.failed or not ROOM.cut()) and _bus()
