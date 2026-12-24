"""What belongs to one chat, kept with it: an id that lasts, its worktree and branch.

The open chat's record is `<session>.chat.json`, next to its messages. A filed chat carries its record in its own file,
`<session>.history/<id>.json`, so deleting the chat deletes the record. A ghost chat's record stays in memory.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

_last_id = 0


def _new(sid: str = "") -> dict:
    """An empty record. The id is the time the chat began, in ms."""
    global _last_id
    if not sid.isdigit():
        _last_id = max(_last_id + 1, int(time.time() * 1000))
        sid = str(_last_id)
    return {"id": sid, "worktree": None}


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


def file_chat(hdir: Path, record: dict, messages: list[dict], ms: int) -> str | None:
    """Put a chat in the history under its own id. ms: when it last changed."""
    users = [m["content"] for m in messages if m.get("role") == "user" and m.get("content")]
    if not users:
        return None
    hdir.mkdir(parents=True, exist_ok=True)
    title = " ".join(str(users[0]).split())[:80] or "Untitled chat"
    put(hdir / f"{record['id']}.json",
         {"id": record["id"], "ts": ms // 1000, "ms": ms, "title": title, "chat": record, "messages": messages})
    return record["id"]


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


class ChatRecord:
    def __init__(self, agent):
        self.agent = agent
        self.lock = threading.RLock()  # a run ends on its own thread
        self.start()

    def start(self) -> None:
        self.data = _new()

    def open(self, saved, sid: str) -> None:
        """Take over a saved chat's record. A chat from before records has only its id."""
        blank = _new(sid)
        got = saved if isinstance(saved, dict) else {}
        self.data = {k: got[k] if isinstance(got.get(k), dict if v is None else type(v)) else v for k, v in blank.items()}
        self.data["id"] = blank["id"]

    def view(self) -> dict:
        with self.lock:
            return json.loads(json.dumps(self.data))

    # ---- on disk
    def _file(self) -> Path | None:
        f = self.agent.session_file
        return f.with_suffix(".chat.json") if f and not self.agent.incognito else None

    def on_disk(self) -> bool:
        """The saved chat of this folder is this one, not one that another window or a later start left there."""
        got = _read(self._file())
        return isinstance(got, dict) and got.get("id") == self.data["id"]

    def _write(self) -> None:
        with self.lock:
            put(self._file(), self.data)

    def _changed(self) -> None:
        """Save a change made mid-run at once. A chat with nothing saved yet gets its record with its first message."""
        try:
            if self.on_disk():
                self._write()
        except OSError:
            pass

    def load(self) -> None:
        """The record of the saved chat that was just read."""
        f, got = self._file(), _read(self._file())
        ms = str(self.agent.session_file.stat().st_mtime_ns // 1_000_000)
        self.open(got, str(got.get("id")) if isinstance(got, dict) else ms)
        if f and not isinstance(got, dict):
            self._write()

    def take(self, saved, sid: str, messages: list[dict]) -> None:
        """A past chat becomes the open one; the chat that was open has just been filed."""
        if self.on_disk():
            self.agent.session_file.unlink(missing_ok=True)
        # Until Jan 31 2027: chats filed on Dec 24 2026 (#886) have their worktree on the last message.
        mark = next((m["worktree"] for m in reversed(messages) if "worktree" in m), None)
        self.open(saved or {"worktree": mark}, sid)

    def save(self) -> None:
        """Called just before the open chat's messages are written. Another chat in that file goes in the history."""
        f = self.agent.session_file
        if f.is_file() and not self.on_disk():
            other, old = _read(self._file()), _read(f)
            ms = f.stat().st_mtime_ns // 1_000_000
            if isinstance(old, list):
                file_chat(self.agent._history_dir(), other if isinstance(other, dict) and str(other.get("id")).isdigit()
                          else _new(str(ms)), [m for m in old if isinstance(m, dict)], ms)
        self._write()

    def forget_file(self) -> None:
        if f := self._file():
            f.unlink(missing_ok=True)

    def across(self, reset) -> None:
        """Condensing a chat files a full copy of it and goes on in the same chat: the copy gets the new id."""
        with self.lock:
            mine = self.data
            self.data = {**mine, "id": _new()["id"], "worktree": None}
            try:
                reset()
            finally:
                self.data = mine

    # ---- what the chat gathers
    def worktree(self, info: dict | None) -> None:
        with self.lock:
            self.data["worktree"] = info
            self._changed()
