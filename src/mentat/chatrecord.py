"""The past chats of a folder: one file each in `<session>.history/`."""
from __future__ import annotations

import json
import os
from pathlib import Path


def _read(path: Path | None):
    try:
        return json.loads(path.read_text()) if path else None
    except (OSError, ValueError):
        return None


def put(path: Path, data) -> None:
    """Whole or not at all, also with another window writing the same file."""
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(path)


_rows: dict[Path, tuple[tuple[int, int], dict | None]] = {}  # each file is read again only when it changed


def _row(sid: str, data, size) -> dict | None:
    try:
        msgs, ts = data["messages"], int(data.get("ts") or 0)
        return {"id": str(int(sid)), "ts": ts, "ms": int(data.get("ms") or sid), "title": str(data.get("title") or "Untitled chat"),
                "turns": sum(1 for m in msgs if isinstance(m, dict) and m.get("role") == "user"), "tokens": size(msgs)} if msgs else None
    except (TypeError, ValueError, KeyError, AttributeError):
        return None  # not a chat


def filed(hdir: Path | None, size) -> list[dict]:
    """Every filed chat, newest first. size(messages): its rough tokens."""
    out = []
    for f in hdir.glob("*.json") if hdir and hdir.is_dir() else ():
        try:
            st = f.stat()
        except OSError:
            continue
        stamp = (st.st_mtime_ns, st.st_size)
        if f not in _rows or _rows[f][0] != stamp:
            _rows[f] = (stamp, _row(f.stem, _read(f), size))
        if row := _rows[f][1]:
            out.append(row)
    return sorted(out, key=lambda r: (r["ms"], int(r["id"])), reverse=True)
