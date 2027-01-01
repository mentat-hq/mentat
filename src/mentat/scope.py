"""Keeps a sandboxed command apart from the abstract sockets of the programs outside: those have no file that the sandbox
could hide. Linux does it from 6.12 on (Landlock). With its own network (MENTAT_NETGATE) a command is apart already.
On every Linux it also turns off the kernel's key service for the command.
"""
from __future__ import annotations

import contextlib
import ctypes
import functools
import os
import re
import socket
import struct
import sys


# Runs right before bwrap, never before nsenter: a scoped program can't enter another namespace. Its first word says whether to
# scope: 444 and 446 are the same on every processor, and the three numbers are no files, no ports, abstract sockets.
# The filter after it turns the kernel's key service off, as Docker does: add_key, request_key and keyctl say "not
# implemented". They stand in a row, from another number for each kind of program. The mask is for x32 ones, and an unknown kind
# can do nothing. What the kernel looks up by itself, as for a network folder, still works.
_START = """import ctypes, os, struct, sys
call, num = ctypes.CDLL(None, use_errno=True), ctypes.c_long
def must(ok):
    if not ok:
        sys.exit("mentat: the sandbox couldn't start: " + os.strerror(ctypes.get_errno()) + ". For the cause, run: mentat doctor")
must(not call.prctl(38, num(1), num(0), num(0), num(0)))
if sys.argv[1] == "scope":
    rules = (ctypes.c_uint64 * 3)(0, 0, 1)
    fd = call.syscall(num(444), rules, num(24), num(0))
    must(fd >= 0 and not call.syscall(num(446), num(fd), num(0)))
    os.close(fd)
first = {0xC000003E: 248, 0x40000003: 286, 0xC00000B7: 217, 0x40000028: 309, 0xC00000F3: 217, 0xC0000102: 217, 0xC0000015: 269, 0x80000016: 278}
steps = [(0x20, 0, 0, 4)]
for kind, n in first.items():
    steps += [(0x15, 0, 6, kind), (0x20, 0, 0, 0), (0x54, 0, 0, 0xBFFFFFFF), (0x35, 0, 1, n), (0x35, 0, 1, n + 3), (6, 0, 0, 0x7FFF0000), (6, 0, 0, 0x50026)]
steps += [(6, 0, 0, 0x50026)]
code = ctypes.create_string_buffer(b"".join(struct.pack("HBBI", *x) for x in steps))
must(not call.prctl(22, num(2), struct.pack("HP", len(steps), ctypes.addressof(code)), num(0), num(0)))
os.execv(sys.argv[2], sys.argv[2:])"""


@functools.cache
def known() -> bool:
    """Whether this Linux can keep a command apart from them."""
    try:
        return sys.platform.startswith("linux") and ctypes.CDLL(None).syscall(ctypes.c_long(444), None, ctypes.c_long(0), ctypes.c_long(1)) >= 6
    except (OSError, AttributeError):
        return False


def words(apart: bool = False) -> tuple[str, ...]:
    """What stands before bwrap, with a full path to it. When this fails, the command doesn't start. `apart`: it has its own network."""
    return (sys.executable, "-ISc", _START, "scope" if known() and not apart else "") if sys.platform.startswith("linux") else ()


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
    if not sys.platform.startswith("linux") or known() or ROOM.cut() and not ROOM.failed:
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
    if _bus() or not found:
        return _bus()
    files: dict[bool, set[str]] = {True: set(), False: set()}
    for p in filter(str.isdigit, os.listdir("/proc")):
        _open_files(p, here, files)
    return bool(found & (files[True] | _own_sockets() - files[False]))


def _open_files(pid: str, here: str, files: dict[bool, set[str]]) -> None:
    """Adds what a program of this user has open. False: it is in a room of its own, such as a command's server."""
    with contextlib.suppress(OSError):  # it ended, or it isn't to be seen
        if os.stat(f"/proc/{pid}").st_uid == os.getuid():
            out = files[os.readlink(f"/proc/{pid}/ns/pid") == here]
            for n in os.listdir(f"/proc/{pid}/fd"):
                with contextlib.suppress(OSError):  # closed since
                    out.add(os.readlink(f"/proc/{pid}/fd/{n}"))


def _own_sockets() -> set[str]:
    """The listening sockets of this user, asked of Linux itself (sock_diag): a program can keep others from seeing what it
    has open. Empty: it can't say, as before Linux 5.3."""
    out: set[str] = set()
    with contextlib.suppress(OSError, struct.error), socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 4) as s:
        s.settimeout(2)
        s.sendto(struct.pack("=IHHII BBHIIIII", 40, 20, 0x301, 1, 0, 1, 0, 0, 1 << 10, 0, 0x40, 0, 0), (0, 0))  # all that listen, with owner
        while data := s.recv(1 << 18):
            while data:
                size, kind = struct.unpack_from("=IH", data)
                if kind != 20 or size < 32:  # the end, or an error
                    return out
                at = 32
                while at + 8 <= size:
                    length, what, value = struct.unpack_from("=HHI", data, at)
                    if what == 7 and value == os.getuid():
                        out.add(f"socket:[{struct.unpack_from('=I', data, 20)[0]}]")
                    at += max(length + 3 & ~3, 4)
                data = data[size + 3 & ~3:]
    return out


def open_bus() -> bool:
    """A command in the sandbox could reach the session's bus, so the sandbox isn't good enough here."""
    from .sietch import ROOM
    return sys.platform.startswith("linux") and not known() and (ROOM.failed or not ROOM.cut()) and _bus()
