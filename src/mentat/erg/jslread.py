"""What a JMP script does, read without running it: its database and query, and what it asks. Steps on tables and charts are listed as unread so far.

The names are those of the mentat file: `inputs`, `tables` with `from`, `left_out`, `open`. It is no such file yet: what only a person knows is a
question in `open`. A statement that isn't understood is listed in `unread` and nothing is guessed from it: a variable that it sets counts as
unknown from there on."""
from __future__ import annotations

from .jsl import JslError, Script
from .jslbase import Found, Reader

__all__ = ["JslError", "Found", "read"]


def read(script: str) -> Found:
    """Raises JslError when the script can't be read at all."""
    return Reader(Script(script)).go()
