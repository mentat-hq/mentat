"""What the terminal can suggest while a command is typed: the subcommands, options and arguments of about 700 tools. The data
(completions.zip) is made by scripts/dev/completions.py, extended with what newer tools say about themselves by
scripts/dev/completions_help.py, and holds no code and no command to run.

A tool, a subcommand and an option is a dict, and a key that would be empty is left out:
  n      its names, all but the first are other ways to write it
  d      what it does
  s, o, a  its subcommands, options, arguments, in the order to show them
  u      goes on as this other tool, which may be the tool itself
  w      -abc is one option here, not three
  danger the lists call it dangerous. Most don't: `git reset --hard` and `rm` have no mark, so a missing one says nothing
An option also has: r it is required, p it also counts for the subcommands, m it may repeat (1: as often as you like, else how
often at most), q what stands between it and its value when that isn't a space, x the options it excludes, known here or not.
An argument has: n what it is called, d, v the values it takes as [name] or [name, what it does], t "filepaths" and "folders",
opt it may be left out, many it may repeat, c a command of its own follows, danger, and l the values that have to be looked up:
names such as "git.branch" (a list, `git checkout` takes branches and tags), and "?" for one that only the tool knows.

The texts are strangers' words: show them as plain text, never as HTML, Markdown or terminal output. Names can hold spaces and
characters that the shell reads. Whoever types one for the person quotes a value; a subcommand of several words
(`stripe logs tail`) goes in as it stands, and one with other such characters is better not offered."""
from __future__ import annotations

import functools
import json
import struct
import zipfile
import zlib
from pathlib import Path

FORM = 1
DATA = Path(__file__).with_name("completions.zip")


@functools.lru_cache(maxsize=1)
def index() -> dict[str, list[str]]:
    """{a tool's name: [its member of the zip, what it does or ""]}, {} when the data can't be read."""
    got = _read("index.json") or {}
    return got.get("tools", {}) if got.get("version") == FORM else {}


@functools.lru_cache(maxsize=64)
def tool(name: str) -> dict | None:
    """What is known about this tool, by its name. Shared between callers: only to read."""
    return _read(index()[name][0]) if name in index() else None


def _read(member: str) -> dict | None:
    try:
        with zipfile.ZipFile(DATA) as z:
            return json.loads(z.read(member))
    except (OSError, EOFError, KeyError, ValueError, RuntimeError, struct.error, zipfile.BadZipFile, zlib.error):
        return None   # no suggestions, and the terminal works as before
