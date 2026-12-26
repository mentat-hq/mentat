"""What belongs to one chat, kept with it: an id that lasts, its worktree and branch, pull request, jobs, the items it
saved and its pictures.

The open chat's record is `<session>.chat.json`, next to its messages. A filed chat carries its record in its own file,
`<session>.history/<id>.json`, so deleting the chat deletes the record. A ghost chat's record stays in memory.
"""
from __future__ import annotations

import json
import os
import shutil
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
    return {"id": sid, "worktree": None, "pr": "", "request": None, "jobs": [], "saved": [], "pictures": []}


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


def empty(folder: Path | None) -> None:
    for f in folder.glob("*") if folder else ():
        try:
            shutil.rmtree(f) if f.is_dir() else f.unlink()
        except OSError:
            pass


def _gathered(record) -> dict:
    """What a record has that would be missed: its pull request, saved items and jobs."""
    got = record if isinstance(record, dict) else {}
    lists = {k: got[k] if isinstance(got.get(k), list) else [] for k in ("saved", "jobs")}
    return {"pr": got.get("pr") or "", "saved": list(lists["saved"]),
            "jobs": [j.get("n") for j in lists["jobs"] if isinstance(j, dict)]}


def _holds(record: dict, messages: list[dict], old) -> bool:
    """This chat has everything that the other version has, so it can take its place."""
    if not isinstance(old, dict) or not isinstance(old.get("messages"), list):
        return True  # not a chat
    then, said = ([(m.get("role"), m.get("content")) for m in ms if isinstance(m, dict)] for ms in (old["messages"], messages))
    was, now = _gathered(old.get("chat")), _gathered(record)
    return said[:len(then)] == then and was["pr"] in ("", now["pr"]) \
        and all(x in now[k] for k in ("saved", "jobs") for x in was[k])


def file_chat(hdir: Path, record: dict, messages: list[dict], ms: int) -> str | None:
    """Put a chat in the history under its own id, or under a new one if another window filed a version of it with
    something that this one doesn't have. ms: when it last changed."""
    users = [m["content"] for m in messages if m.get("role") == "user" and m.get("content")]
    if not users:
        return None
    hdir.mkdir(parents=True, exist_ok=True)
    title = " ".join(str(users[0]).split())[:80] or "Untitled chat"
    if not _holds(record, messages, _read(hdir / f"{record['id']}.json")):
        record = {**record, "id": _new()["id"]}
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
        self.stamp = None  # the messages file as this window last read or wrote it
        self.known = _gathered(None)  # and what the record next to it had then
        self.start()

    def start(self) -> None:
        self.data = _new()

    def seen(self) -> None:
        self.stamp = self._stamp()

    def _stamp(self) -> tuple[int, int] | None:
        try:
            st = self.agent.session_file.stat()
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size

    def open(self, saved, sid: str) -> None:
        """Take over a saved chat's record. A chat from before records has only its id."""
        blank = _new(sid)
        got = saved if isinstance(saved, dict) else {}
        self.data = {k: got[k] if isinstance(got.get(k), dict if v is None else type(v)) else v for k, v in blank.items()}
        self.data["id"] = blank["id"]
        for j in self.data["jobs"]:
            if j.get("state") == "running":  # mentat was closed under it
                j["state"] = "stopped"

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

    def _moved(self) -> bool:
        """Another window went on with the saved chat: it changed since this one last read or wrote it, and has something
        that this one doesn't. A file that was only touched, by a backup for one, is no other version.
        One that can't be read, half written for one, may be."""
        there = _read(self._file())
        if self._stamp() == self.stamp and _gathered(there) == self.known:
            return False
        said = _read(self.agent.session_file)
        return not isinstance(said, list) or not _holds(self.data, self.agent.messages[1:], {"messages": said, "chat": there})

    def leave(self) -> None:
        """Called before the open chat is filed. If another window went on with it, the saved chat is that window's: it
        stays as it is, and this window's version is filed as a chat of its own."""
        with self.lock:
            if self.on_disk() and self._moved():
                self.data["id"] = _new()["id"]

    def _write(self) -> None:
        with self.lock:
            put(self._file(), self.data)
            self.known = _gathered(self.data)

    def _changed(self) -> None:
        """Save a change made mid-run at once. A chat with nothing saved yet gets its record with its first message,
        and one that another window went on with gets its own when it is saved or filed."""
        try:
            if self.on_disk() and not self._moved():
                self._write()
        except OSError:
            pass

    def load(self) -> None:
        """The record of the saved chat that was just read."""
        f, got = self._file(), _read(self._file())
        ms = str(self.agent.session_file.stat().st_mtime_ns // 1_000_000)
        self.open(got, str(got.get("id")) if isinstance(got, dict) else ms)
        self.seen()
        self.known = _gathered(got)
        if f and not isinstance(got, dict):
            self._write()

    def take(self, saved, sid: str, messages: list[dict]) -> None:
        """A past chat becomes the open one; the chat that was open has just been filed."""
        if self.on_disk():
            self.agent.session_file.unlink(missing_ok=True)
        # Until Jan 31 2027: chats filed on Dec 24 2026 (#886) have their worktree on the last message.
        mark = next((m["worktree"] for m in reversed(messages) if "worktree" in m), None)
        self.open(saved or {"worktree": mark}, sid)

    def save(self, messages: list[dict]) -> None:
        """Called just before the open chat's messages are written. Another chat in that file goes in the history. So does
        this one if another window went on with it: what is said here is then a chat of its own."""
        f = self.agent.session_file
        ours = self.on_disk()
        if f.is_file() and (not ours or self._moved()):
            other, old = _read(self._file()), _read(f)
            ms = f.stat().st_mtime_ns // 1_000_000
            if isinstance(old, list):
                file_chat(self.agent._history_dir(), other if isinstance(other, dict) and str(other.get("id")).isdigit()
                          else _new(str(ms)), [m for m in old if isinstance(m, dict)], ms)
            if ours:
                self.data["id"] = _new()["id"]
        with self.lock:
            have = {p["file"] for p in self.data["pictures"]}
            for m in messages:
                for ref in m.get("images") or []:
                    if str(ref).startswith("file:") and ref[5:] not in have:
                        have.add(ref[5:])
                        self.data["pictures"].append({"file": ref[5:], "mid": m.get("mid") or ""})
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

    def pr(self, url: str) -> None:
        with self.lock:
            self.data["pr"] = url
            self._changed()

    def saved(self, name: str) -> None:
        with self.lock:
            self.data["saved"] = [name, *(n for n in self.data["saved"] if n != name)]
            self._changed()

    def request(self, req: dict | None) -> None:
        """The request that isn't finished yet, for "continue" (Orchestrator._start_job). None: it is."""
        with self.lock:
            self.data["request"] = req
            self._changed()

    def job_start(self, n: int, title: str) -> None:
        ask = next((m for m in reversed(self.agent.messages) if m.get("role") == "user"), {})
        with self.lock:
            self.data["jobs"].append({"n": n, "title": title, "mid": ask.get("mid") or "", "state": "running",
                                      "started": int(time.time()), "ended": 0, "branch": "", "pr": "", "logs": []})
            self._changed()

    def job_log(self, name: str) -> None:
        with self.lock:
            if self.data["jobs"]:
                self.data["jobs"][-1]["logs"].append(name)
                self._changed()

    def job_end(self, state: str, branch: str, actions: list[dict]) -> None:
        with self.lock:
            if not self.data["jobs"]:
                return
            url = next((a["url"] for a in reversed(actions) if a.get("url")), "")
            self.data["jobs"][-1].update(state=state, ended=int(time.time()), branch=branch, pr=url)
            self.data["pr"] = url or self.data["pr"]
            self._changed()

    def cut(self, messages: list[dict]) -> None:
        """These messages were taken back: so are their jobs and pictures."""
        gone = {m["mid"] for m in messages if m.get("mid")}
        with self.lock:
            for k in ("jobs", "pictures"):
                self.data[k] = [x for x in self.data[k] if x.get("mid") not in gone]
            if req := self.data["request"]:
                self.data["request"] = None if req.get("mid") in gone else \
                    {**req, "added": [a for a in req.get("added") or [] if a.get("id") not in gone]}
