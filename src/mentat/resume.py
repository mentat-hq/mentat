"""The terminal's /resume: the same past chats as the page's, newest first, and what the open chat holds."""
from __future__ import annotations

import time

from . import chatdates, chatswitch, context, rewind
from .chatrecord import _read, read_chat, title


def _when(ts: int) -> str:
    then, now = time.localtime(ts), time.localtime()
    if then[:3] == now[:3]:
        return time.strftime("%I:%M %p", then).lstrip("0")
    return f"{time.strftime('%b', then)} {then.tm_mday}" + (f" {then.tm_year}" if then.tm_year != now.tm_year else "")


def _title(text) -> str:
    return "".join(c for c in " ".join(str(text).split()) if c.isprintable())[:80] or "Untitled chat"


class Chats:
    def __init__(self, agent, conductor=None):
        self.agent, self.conductor = agent, conductor

    def _last(self) -> dict | None:
        """The chat this folder was left in: it goes in the history only once another chat takes its place."""
        a = self.agent
        saved = [] if a.chat_record.on_disk() else read_chat(a.session_file)[0]
        ms, record = chatdates.last_active_ms(a.session_file), _read(a.session_file.with_suffix(".chat.json"))
        record = record if isinstance(record, dict) else {"id": ms}
        name = title(record, saved)
        return {"id": str(record.get("id")), "ts": ms // 1000, "title": name} if name else None

    def rows(self) -> list[dict]:
        """Every chat that can be opened: the one the folder was left in, then newest first."""
        last = self._last()
        every = ([last] if last else []) + [c for c in self.agent.list_sessions() if not last or c["id"] != last["id"]]
        return [{"id": c["id"], "title": _title(c["title"]), "when": _when(c["ts"])} for c in every]

    def find(self, words: str, rows: list[dict] | None = None) -> list[dict]:
        """The chats with these words in the title. One with exactly this title comes first."""
        want = " ".join(words.lower().split())
        hits = [c for c in (self.rows() if rows is None else rows) if want in c["title"].lower()]
        return sorted(hits, key=lambda c: bool(want) and c["title"].lower() != want)

    def open(self, sid: str) -> bool:
        """Leave the open chat, which is kept unless it is a ghost chat, for this one. False: it is gone."""
        a, last, conductor = self.agent, self._last(), self.conductor
        if not (last and last["id"] == sid) and a.filed_chat(sid) is None:
            return False   # a ghost chat stays open too
        chatswitch.mark(a, conductor)
        if a.incognito:
            chatswitch.leave_ghost(a, conductor)  # this files the folder's last chat too
            chatswitch.forget(a, conductor)
            last = None
        if last and last["id"] == sid:
            a.archive_session()  # a turn cut off before it was saved
            done = a.load_session() > 0
        else:
            done = a.load_history_session(sid) is not None
        if done:
            info = a.chat_record.data["worktree"]  # forget() clears it
            chatswitch.forget(a, conductor)
            a._system()
            if conductor is not None:
                conductor.load_history(a._visible_messages())
                chatswitch.attach(a, conductor, info)
        elif conductor is not None:
            conductor._save_worktree()  # as it was before mark()
        return done

    def _end(self) -> str:
        """The last question and the end of its answer, to see where the chat stood."""
        said = [m for m in self.agent.messages[1:] if m.get("role") in ("user", "assistant") and not m.get("undone") and str(m.get("content") or "").strip()]
        at = max((i for i, m in enumerate(said) if m["role"] == "user"), default=len(said))
        if at == len(said):
            return f"\n\n{said[-1]['content']}" if said and said[-1].get("damaged") else ""
        reply = str(said[-1]["content"]).strip().splitlines() if at < len(said) - 1 else []
        return f"\n\n┃ {_title(said[at]['content'])}" + "".join(f"\n{line}" for line in (["…"] if len(reply) > 12 else []) + reply[-12:])

    def command(self, words: str = "", sid: str | None = None) -> str:
        """`/resume [words]`: the chat picked in the menu, else the first in the list whose title has the words."""
        rows = self.rows()
        hits = [c for c in rows if c["id"] == sid] if sid else self.find(words, rows)
        if not hits:
            return f"no saved chat has {words!r} in its title" if rows and words else "no saved chat for this folder"
        if rewind.running(self.conductor):
            return rewind.RUNS
        ghost = "The ghost chat is over: this chat is saved.\n" if self.agent.incognito else ""
        if not self.open(hits[0]["id"]):
            return ghost + "that chat could not be opened"
        return f"{ghost}resumed: {hits[0]['title']} ({hits[0]['when']}){self._end()}\n"

    def holds(self) -> str:
        """A line for /status with what the open chat's record has, or nothing."""
        r = self.agent.chat_record.view()
        kept = [s["name"] for s in context.Store(self.agent.ws.root).load()["saved"]] if r["saved"] else []
        has = [(r["worktree"] or {}).get("branch"), r["pr"], *[n for n in r["saved"] if n in kept][:3]]
        has += [f"{len(r[k])} {k if len(r[k]) > 1 else k[:-1]}" for k in ("jobs", "pictures") if r[k]]
        return "\nchat " + " · ".join(x for x in has if x) if any(has) else ""
