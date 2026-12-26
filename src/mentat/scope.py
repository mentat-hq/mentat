"""Keeps a sandboxed command apart from the abstract sockets of the programs outside: those have no file that the sandbox
could hide. Linux does it from 6.12 on (Landlock). With its own network (MENTAT_NETGATE) a command is apart already.
"""
from __future__ import annotations

import functools
import os
import re
import subprocess
import sys

from . import switches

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
def words() -> tuple[str, ...]:
    """What stands before bwrap. (): this Linux can't do it."""
    start = (sys.executable, "-ISc", _START)
    try:
        return start if subprocess.run([*start, "/usr/bin/env", "true"], capture_output=True, timeout=20).returncode == 0 else ()
    except (OSError, subprocess.SubprocessError):
        return ()


@functools.cache
def _bus() -> bool:
    """Whether the session's bus, which knows the saved passwords, has an abstract address. Rare: most have a file."""
    if "unix:abstract=" in os.environ.get("DBUS_SESSION_BUS_ADDRESS", ""):
        return True
    try:
        with open("/proc/net/unix", errors="replace") as f:
            return bool(re.search(r"(?m)\s@/tmp/dbus-\S+$", f.read()))
    except OSError:
        return False


def open_bus() -> bool:
    """A command in the sandbox could reach the session's bus, so the sandbox isn't good enough here."""
    from .sietch import ROOM
    return sys.platform.startswith("linux") and _bus() and not words() and (ROOM.failed or not switches.on("NETGATE"))
