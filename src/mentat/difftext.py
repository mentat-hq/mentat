"""A unified diff as git writes it."""

from __future__ import annotations

import difflib
import io


def unified(old: str, new: str, path: str, context: int = 3) -> str:
    """The diff of one file. A last line without a newline is followed by git's marker line, so it never runs together
    with the line after it (#884). Lines end at \\n only, as in git."""
    a, b = (list(io.StringIO(t, newline="\n")) for t in (old, new))
    return "".join(ln if ln.endswith("\n") else f"{ln}\n\\ No newline at end of file\n"
                   for ln in difflib.unified_diff(a, b, f"a/{path}", f"b/{path}", n=context))
