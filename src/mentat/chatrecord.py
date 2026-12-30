"""What belongs to one chat, kept with it: an id that lasts, its worktree and branch, pull request, jobs, the items it
saved, its pictures and the project files it worked with.

The open chat's record is `<session>.chat.json`, next to its messages. A filed chat carries its record in its own file,
`<session>.history/<id>.json`, so deleting the chat deletes the record. A ghost chat's record stays in memory.
"""
from __future__ import annotations

import errno
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

from . import facts, outside, rewind

MAX_FILES = 500  # that a chat remembers; the oldest go first
TRIES = (0.05, 0.1, 0.2)  # seconds to wait after each failed try to read a file
WORKS_ON = ("read_file", "outline", "replace_in_file", "replace_lines", "write_file", "append_file")

_last_id = 0


def is_id(sid: str) -> bool:
    """A chat's id: ms as mentat writes them, so its file has the name that the list of chats gives it."""
    return bool(re.fullmatch(r"0|[1-9][0-9]{0,19}", sid))


def _new(sid: str = "") -> dict:
    """An empty record. The id is the time the chat began, in ms."""
    global _last_id
    if not is_id(sid):
        _last_id = max(_last_id + 1, int(time.time() * 1000))
        sid = str(_last_id)
    return {"id": sid, "title": "", "worktree": None, "pr": "", "request": None, "jobs": [], "saved": [], "pictures": [],
            "files": [], "outside": ""}


# What an entry must have and what else is read of it. An id may be a number: the terminal counts its messages.
_ENTRY = {
    "jobs": {"n": int, "title": str, "mid": str, "state": str, "started": int, "ended": int, "branch": str, "pr": str, "logs": list},
    "pictures": {"file": str, "mid": str},
    "request": {"text": str, "mid": str, "added": list, "end": str, "pr": str, "asked": str},
    "added": {"id": (str, int), "text": str},
}


def _entries(kind: str, got: list) -> list[dict]:
    """These entries without those that mentat can't have written, and without fields of a wrong type."""
    want = _ENTRY[kind]
    out = [{k: v for k, v in x.items() if isinstance(v, want.get(k, object))} for x in got if isinstance(x, dict)]
    must = {"jobs": ("n",), "pictures": ("file",), "request": ("text",), "added": ("id", "text")}[kind]
    return [x for x in out if all(k in x for k in must)]


def _sound(record: dict) -> dict:
    """A record without what would keep the chat from opening, or fail later."""
    req = next(iter(_entries("request", [record["request"]])), None)
    if req and req.get("asked") not in facts._FAR:
        req.pop("asked", None)
    return {**record, "jobs": _entries("jobs", record["jobs"]), "pictures": _entries("pictures", record["pictures"]),
            "saved": [n for n in record["saved"] if isinstance(n, str)],
            "files": [n for n in record["files"] if _in_project(n)][-MAX_FILES:],
            "request": req and {**req, "added": _entries("added", req.get("added") or [])}}


def title(record: dict, messages: list) -> str:
    """The chat's name: the one it has, or the person's first message. "" for a chat without a message."""
    said = [m for m in messages if isinstance(m, dict) and m.get("role") == "user" and m.get("content")]
    own = record.get("title")
    first = next((m for m in said if rewind._is_bubble(m)), said[0] if said else {})     # not a summary or a note of mentat's
    if not said and not any(isinstance(m, dict) and m.get("damaged") for m in messages):
        return ""
    if own and isinstance(own, str):
        return own
    if not said:
        return "Unreadable chat" if unread(messages) else "Damaged chat"
    return " ".join(str(first["content"]).split())[:80] or "Untitled chat"


def _read(path: Path | None):
    try:
        return json.loads(path.read_text()) if path else None
    except (OSError, ValueError):
        return None


def _bytes(path: Path) -> bytes:
    """What is in the file. Another program can hold it for a moment, so an error counts only after a few tries."""
    for wait in TRIES:
        try:
            return path.read_bytes()
        except FileNotFoundError:
            raise
        except OSError:
            time.sleep(wait)
    return path.read_bytes()


def _read_surely(path: Path):
    """As _read, but None says for sure that there is nothing to lose. An OSError: it is there and can't be read."""
    try:
        return json.loads(_bytes(path))
    except (FileNotFoundError, ValueError):
        return None


def put(path: Path, data) -> None:
    """Whole or not at all, also with another window writing the same file, a crash, a power cut or a full disk."""
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    try:
        with tmp.open("w") as f:
            f.write(json.dumps(data))
            f.flush()
            os.fsync(f.fileno())  # else some file systems can have the new name on disk before the text
        tmp.replace(path)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise


def unread(messages: list) -> bool:
    """These messages are only the note that a chat's file can't be read: no chat of its own, and none to save."""
    return bool(messages) and all(isinstance(m, dict) and m.get("unread") for m in messages)


def _unread(e: OSError) -> list[dict]:
    return [{"role": "assistant", "damaged": True, "unread": True,
             "content": f"This chat's file can't be read ({e.strerror}), so its messages aren't shown."}]


def read_chat(path: Path) -> tuple[list[dict], bool]:
    """The open chat's messages, and whether its file is whole. Of a damaged one, the messages before the damage and a note
    that says so: it never looks like an empty chat. Of one that can't be read, only a note (see unread): it may be whole."""
    try:
        text = _bytes(path).decode("utf-8", "replace")
        got = json.loads(text)
        if isinstance(got, list):
            return [m for m in got if isinstance(m, dict) and "role" in m], True
    except FileNotFoundError:
        return [], True
    except OSError as e:
        return _unread(e), False
    except ValueError:
        got = _before_the_damage(text)
    said = [m for m in got if isinstance(m, dict) and "role" in m] if isinstance(got, list) else []
    asked = next((i for i, m in enumerate(said[::-1]) if m.get("tool_calls")), 0)  # tool results after the last calls
    for c in said[-1 - asked]["tool_calls"][asked:] if said and said[-1 - asked].get("tool_calls") else ():  # a model needs one for each
        said.append({"role": "tool", "tool_name": (c.get("function") or {}).get("name", ""), "content": "(lost: the chat's file was damaged)"})
    said.append({"role": "assistant", "damaged": True, "content": "This chat's file is damaged, probably by a crash while it was being saved. "
                 + ("What came after this point is lost." if said else "None of its messages could be read.")})
    return said, False


def _before_the_damage(text: str) -> list:
    out, at, one = [], 1, json.JSONDecoder()
    try:
        while text[at - 1:at] in ("[", " "):  # json.dumps writes [a, b, c]
            got, at = one.raw_decode(text, at)
            out.append(got)
            at += 2
    except ValueError:
        pass
    return out


def keep_damaged(path: Path, hdir: Path, sid: str, note: dict, move: bool = False) -> None:
    """Copy a damaged chat's file into the history folder before a save replaces it, and name the copy in the chat's note.
    move: a file that can't be read can't be copied either, so it is moved there. An OSError: it is not kept, so don't replace it."""
    copy = hdir / f"{sid}.{int(time.time() * 1000)}.damaged"
    hdir.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copyfile(path, copy)
    except OSError as e:
        copy.unlink(missing_ok=True)
        if not move or e.errno in (errno.ENOSPC, errno.EDQUOT):  # on a full disk the save fails too
            raise
        path.replace(copy)
    note["content"] += f" The {'' if note.pop('unread', False) else 'damaged '}file is kept as {copy}."


def sweep(path: Path | None) -> None:
    """Delete what a crash left of a save: half a copy of the chat, that nothing reads."""
    for folder, name in ((path.parent, f"{path.stem}.*.tmp"), (path.with_suffix(".history"), "*.tmp")) if path else ():
        for f in folder.glob(name):
            try:
                if f.stat().st_mtime < time.time() - 3600:  # not one that another window is writing now
                    f.unlink()
            except OSError:
                pass


def empty(folder: Path | None, but: list[str] = ()) -> None:
    for f in folder.glob("*") if folder else ():
        if f.name in but:
            continue
        try:
            shutil.rmtree(f) if f.is_dir() else f.unlink()
        except OSError:
            pass


def logs_of(record) -> list[str]:
    """The names of the transcripts of a chat's workers, oldest first. The record can come from a file."""
    jobs = _entries("jobs", record["jobs"]) if isinstance(record, dict) and isinstance(record.get("jobs"), list) else []
    return [n for j in jobs for n in j.get("logs") or [] if isinstance(n, str) and re.fullmatch(r"[\w-]+\.json", n)]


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
    name = title(record, messages)
    if not name or unread(messages):
        return None
    hdir.mkdir(parents=True, exist_ok=True)
    try:
        fits = _holds(record, messages, _read_surely(hdir / f"{record['id']}.json"))
    except OSError:
        fits = False  # nobody knows what is in there
    if not fits:
        record = {**record, "id": _new()["id"]}
    put(hdir / f"{record['id']}.json",
         {"id": record["id"], "ts": ms // 1000, "ms": ms, "title": name, "chat": record, "messages": messages})
    return record["id"]


def _in_project(path) -> bool:
    """A file of the project by its path from the top, and not one in a worktree of mentat's."""
    return isinstance(path, str) and path.isprintable() and not path.startswith(("/", ".mentat/")) \
        and not {"", "..", "node_modules"} & set(path.split("/"))


def touch(agent, tool: str, args: dict, result: str, ran: bool) -> None:
    """The agent's tool read or changed a file: the chat it works for remembers it, if it lies in the project."""
    if not ran or tool not in WORKS_ON or result.lower().startswith(("error", "not ")):
        return
    try:
        root, p = agent.ws.root, agent.ws.raw_path(str(args.get("path") or ""))
        rel = p.relative_to(root).as_posix() if p.is_relative_to(root) and p.is_file() else ""
        if _in_project(rel):
            if p.parent != root and (root / p.name).is_file():
                agent.on_touched(p.name)  # README.md is the one at the top as well as docs/README.md: no longer one file's name
            agent.on_touched(rel)
    except (OSError, ValueError, RuntimeError):
        pass


_rows: dict[Path, tuple[tuple[int, int], dict | None]] = {}  # each file is read again only when it changed


def _row(sid: str, data, size) -> dict | None:
    if not is_id(sid):
        return None  # 0123.json would be listed, opened and deleted as 123.json
    try:
        msgs, ts = data["messages"], int(data.get("ts") or 0)
        return {"id": sid, "ts": ts, "ms": int(data.get("ms") or sid), "title": str(data.get("title") or "Untitled chat"),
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
            try:
                _rows[f] = (stamp, _row(f.stem, _read_surely(f), size))
            except OSError:  # it may be there the next time
                _rows.pop(f, None)
                continue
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
        sweep(agent.session_file)
        it = outside.of(agent.ui)
        it.keep = it.keep or self.outside  # the chat's own agent comes before its workers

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
        self.data = _sound({k: got[k] if isinstance(got.get(k), dict if v is None else type(v)) else v for k, v in blank.items()})
        self.data["id"] = blank["id"]
        for j in self.data["jobs"]:
            if j.get("state") == "running":  # mentat was closed under it
                j["state"] = "stopped"
        outside.follow(self.agent)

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
        """The record of the saved chat that was just read. If one of the two files can't be read, this window has a new chat
        with only a note, and the saved one stays as it is: the next save finds it there and puts it in the history."""
        f, got = self._file(), None
        try:
            got = _read_surely(f) if f else None
        except OSError as e:
            self.agent.messages[1:] = _unread(e)
        if unread(self.agent.messages[1:]):
            self.agent.messages[-1]["content"] += " The file stays as it is. Open mentat again to try once more."
            self.stamp = None
            return self.start()
        ms = str(self.agent.session_file.stat().st_mtime_ns // 1_000_000)
        self.open(got, str(got.get("id")) if isinstance(got, dict) else ms)
        self.seen()
        self.known = _gathered(got)
        if f and (not isinstance(got, dict) or got.get("id") != self.data["id"] or self.known != _gathered(self.data)):
            try:
                self._write()  # with what is wrong still there, New chat or a save would take it for another window's chat
            except OSError:  # a full disk: it opens all the same
                pass

    def mend(self) -> None:
        """The chat that was just read has a damaged file: keep a copy of it, and save what could be read."""
        a = self.agent
        try:
            keep_damaged(a.session_file, a._history_dir(), self.data["id"], a.messages[-1])
            a.save_session()
        except OSError:  # it opens all the same; the next save finds a file that isn't this chat's, and keeps it
            self.stamp = None

    def save_at_start(self) -> None:
        """Save the open chat. On a full disk mentat starts all the same, and the next save has everything."""
        try:
            self.agent.save_session()
        except OSError:
            pass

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
            old, whole = read_chat(f)
            ms = f.stat().st_mtime_ns // 1_000_000
            try:
                other, held = _read_surely(self._file()), False
            except OSError:
                other, held = None, True
            other = other if isinstance(other, dict) and is_id(str(other.get("id"))) else _new(str(ms))
            if not whole:
                keep_damaged(f, self.agent._history_dir(), str(other["id"]), old[-1], move=True)
            file_chat(self.agent._history_dir(), other, old, ms)
            if held:  # as with the messages: out of the way, not replaced
                hdir = self.agent._history_dir()
                hdir.mkdir(parents=True, exist_ok=True)
                self._file().replace(hdir / f"{other['id']}.{int(time.time() * 1000)}.chat.damaged")
            if ours:
                self.data["id"] = _new()["id"]
        with self.lock:
            for m in messages:
                m.pop("unread", None)  # from here on the note is part of a saved chat
            self.data["title"] = title(self.data, messages)  # "" once every message was taken back: the next one names it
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

    def open_logs(self) -> list[str]:
        """The transcripts of the open chat, and of the chat that the folder was left in: another window can have that one open."""
        f = self.agent.session_file
        return logs_of(self.data) + logs_of(_read(f.with_suffix(".chat.json") if f else None))

    def remove(self, ids: list[str]) -> int:
        """Delete filed chats, and what their workers wrote down unless another chat names it too: a condensed one shares it."""
        folder, gone = self.agent._history_dir(), set()
        chats = [f for i in dict.fromkeys(ids) if is_id(i) and (f := folder / f"{i}.json").is_file()] if folder else []
        for f in chats:
            data = _read(f)
            gone.update(logs_of(data.get("chat") if isinstance(data, dict) else None))
            f.unlink(missing_ok=True)
            for copy in folder.glob(f"{f.stem}.*.damaged"):
                copy.unlink(missing_ok=True)
        if gone:
            for f in folder.glob("*.json"):
                data = _read(f)
                gone.difference_update(logs_of(data.get("chat") if isinstance(data, dict) else None))
        for name in gone.difference(self.open_logs()):
            (folder.with_suffix(".workers") / name).unlink(missing_ok=True)
        return len(chats)

    def across(self, reset) -> None:
        """Condensing a chat files a full copy of it and goes on in the same chat, with its title: the copy gets the new id."""
        with self.lock:
            self.data["title"] = title(self.data, self.agent.messages[1:])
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

    def outside(self, name: str) -> None:
        """What the chat read from outside first (outside.py): it stays so when the chat is opened again."""
        with self.lock:
            self.data["outside"] = name
            self._changed()

    def saved(self, name: str) -> None:
        with self.lock:
            self.data["saved"] = [name, *(n for n in self.data["saved"] if n != name)]
            self._changed()

    def touched(self, path: str) -> None:
        """A project file that mentat or a worker read or changed, so that its name alone in an answer can be a link."""
        with self.lock:
            if path in self.data["files"]:
                return
            self.data["files"] = [*self.data["files"], path][-MAX_FILES:]
            self._changed()
        emit = getattr(self.agent.ui, "emit", None)
        if callable(emit):  # the terminal has none
            emit({"type": "touched", "path": path})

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
