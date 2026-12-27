"""Bench only: the exact requests a run sent to the engine, so one moment of it can be sent again (bench/selfhost/moment.py).

`llm.wire` calls `record` in a bench run (MENTAT_TRACE_SOURCE=bench) when MENTAT_REQUESTS names a file; bench/selfhost/run.py sets both.
It is off for everyone else: the file holds the whole chat, and only its owner can read it. A chat is sent again and again and grows at its end, so every message is written once and a request only names
its messages:

    {"id": "3f2a...", "part": {"role": "user", "content": "..."}}
    {"t": 1798340000.1, "body": {"model": "...", "messages": ["3f2a...", "91bc..."], "tools": "77d0...", ...}}
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections.abc import Iterable, Iterator

_lock = threading.Lock()
_written: dict[str, set[str]] = {}  # file -> the ids this process wrote into it


def lines(body: dict, known: set[str], t: float) -> str:
    """The lines that add a request to a file which already holds the parts in `known`; adds the new ones to it."""
    out = []

    def name(part) -> str:
        text = json.dumps(part, sort_keys=True)
        key = hashlib.sha256(text.encode()).hexdigest()[:24]
        if key not in known:
            known.add(key)
            out.append(json.dumps({"id": key, "part": part}))
        return key

    short = {**body, "messages": [name(m) for m in body["messages"]], **({"tools": name(body["tools"])} if body.get("tools") else {})}
    return "\n".join([*out, json.dumps({"t": round(t, 2), "body": short})]) + "\n"


def record(path: str, body: dict) -> None:
    """A run never fails because its record can't be written."""
    with _lock:
        known = _written.setdefault(path, set())
        try:
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a", encoding="utf-8") as f:
                f.write(lines(body, known, time.time()))
        except OSError:
            known.clear()  # a part may be missing from the file: write them all again


def read(text: Iterable[str]) -> Iterator[dict]:
    """{"t": when, "body": the request as it was sent}, in order. A last line that a stop cut off is left out."""
    parts: dict = {}
    for line in text:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if "id" in row:
            parts[row["id"]] = row["part"]
        elif all(k in parts for k in row["body"]["messages"]):
            body = {**row["body"], "messages": [parts[k] for k in row["body"]["messages"]]}
            yield {"t": row["t"], "body": {**body, "tools": parts[body["tools"]]} if body.get("tools") else body}
