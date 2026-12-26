"""The search and the charts as a tool the model calls. mentat puts the answer's own lines in front of the person, so no number
passes through the model on its way there."""
from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

from . import chart, duck, spec

SCHEMA = {"type": "function", "function": {
    "name": "chart",
    "description": "Answer a question about a data file (csv, tsv, txt or parquet) with tested statistics: why a number goes bad and which machine, step or "
                   "number is behind it, what is related to it, whether groups differ, how it moves over time. Use it before any script of your own. "
                   "Call it with only the path first: it lists the columns and says how to ask.",
    "parameters": {"type": "object", "properties": {
        "path": {"type": "string", "description": "the data file"},
        "what": {"type": "string", "description": 'the question as a JSON object, such as {"chart": "why", "y": "a column"}'}}, "required": ["path"]}}}
NAMED = re.compile(r"\.(?:csv|tsv|parquet)\b", re.I)
SKIPPED = {"node_modules", "__pycache__", "venv", "site-packages"}
LOOKED = 3_000  # files and folders at most, to see whether a project has data
ROOM = 7_000  # characters of an answer: a longer one would be cut on its way to the model
SHOWN = "The person sees these lines as they are, above your reply. Add at most two sentences, without numbers: what they mean for the question."
PASS_ON = "Give the person these lines as they are, and add at most two sentences without numbers."


def wanted(root: Path, said: str) -> bool:
    """Whether there is a data file to ask about: the person names one, or the project has one in its first two levels."""
    if NAMED.search(said):
        return True
    looked, folders = 0, [(root, 0)]
    for folder, deep in folders:
        try:
            inside = sorted(folder.iterdir())
        except OSError:
            continue
        for p in inside:
            if (looked := looked + 1) > LOOKED:
                return False
            if NAMED.search(p.suffix) and p.is_file():
                return True
            if deep < 2 and not p.name.startswith(".") and p.name not in SKIPPED and p.is_dir():
                folders.append((p, deep + 1))
    return False


def reply(path: Path, what: str | dict | None, home: Path | None, stopped: Callable[[], bool], say: Callable[[str], None], shown: bool) -> str:
    """The text for the model. `shown`: the person gets the lines from mentat itself."""
    try:
        found = chart.answer(path, what, home, stopped, say, room=ROOM - len(spec.PAGE))
    except duck.DataError as e:
        return f"error: [fix-arg] {e}"
    if not what:
        return f"{found.text()}\n\nNow call chart again with the same path and what. {spec.PAGE}"
    if found.head.startswith(chart.ASK):
        return found.text()
    return f"{found.text()}\n\n{SHOWN if shown else PASS_ON}"


def lines(result: str) -> str:
    """The part of a reply that the person sees, "" if it answered nothing."""
    answer, end, _ = result.partition(f"\n\n{SHOWN}")
    return answer if end else ""
