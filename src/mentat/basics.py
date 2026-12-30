"""What mentat's page shares with the window for when mentat can't start (lost.py): so nothing but the standard library here."""

from __future__ import annotations

import sys
from pathlib import Path

SNAP = Path("/snap/bin/chromium")  # Ubuntu's Chromium
BROWSERS = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "microsoft-edge", "microsoft-edge-stable")
# mentat's window asks for no keyring password (it saves none), shows no first questions and downloads nothing for itself.
QUIET = ("--password-store=basic", "--no-first-run", "--no-default-browser-check", "--disable-component-update", "--disable-background-networking", "--disable-sync")


NOBODY = -1  # no account has this number


def owner(peer: tuple[str, int], here: tuple[str, int], proc: Path = Path("/proc/net")) -> int | None:
    """The account that owns the other end of a connection on this computer: None when the kernel doesn't list it, NOBODY
    when it is closed already, also one way only. (One that its owner has closed is listed as root's.)"""
    def spell(address: tuple[str, int], six: bool) -> str:
        raw = bytes(int(n) for n in address[0].split("."))
        words = [b"\0" * 4, b"\0" * 4, b"\0\0\xff\xff", raw] if six else [raw]  # tcp6 lists it as ::ffff:127.0.0.1
        return "".join(f"{int.from_bytes(w, sys.byteorder):08X}" for w in words) + f":{address[1]:04X}"

    closed = None
    for name, six in (("tcp", False), ("tcp6", True)):
        want = [spell(peer, six), spell(here, six)]
        try:
            rows = (proc / name).read_text().splitlines()[1:]
        except OSError:
            continue
        for row in rows:
            cells = row.split()
            if cells[1:3] == want:
                if cells[3] == "01":
                    return int(cells[7])
                closed = NOBODY  # an older one can stand before the open one
    return closed
