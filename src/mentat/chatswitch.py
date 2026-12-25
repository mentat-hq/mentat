"""Leaving one chat for another: New chat, a ghost chat, opening a saved chat, and the terminal's /clear and /resume.

What belongs to a chat goes with it: the conductor's memory, the worktree, and everything allowed "for this chat"
(commands, ssh commands, files outside the project). A running worker is stopped first, so its report is filed in the
chat that asked for it. The chat is filed with its worktree, and gets it back when it is opened again.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import rewind
from . import worktree as worktree_mod


def forget(agent, orchestrator=None) -> None:
    """Drop what the chat being left allowed and, with a conductor, what it remembers."""
    if hasattr(agent.ui, "chat_rules"):
        agent.ui.chat_rules.clear()
    agent.ssh.clear_session()
    agent.access.session_ok.clear()
    agent.ws.forget_edits()     # /undo in the next chat must not take back this one's
    agent.checkpoints = []
    if orchestrator is not None:
        orchestrator.clear()


def mark(agent, orchestrator) -> None:
    """Note where the worktree stands in the chat's record before it is filed (None: it has none)."""
    if orchestrator is None or not getattr(orchestrator, "worktrees", False) or len(agent.messages) < 2:
        return
    wt = orchestrator.worktree
    if wt is None or worktree_mod.unused(wt):  # an unused one is removed, and a later chat may get its name
        agent.chat_record.worktree(None)
    else:
        agent.chat_record.worktree({**wt.to_dict(), "head": worktree_mod.head(wt)})


def _marked(info: dict | None) -> worktree_mod.Worktree | None:
    """The worktree the chat was filed with, if it is still there and still holds the chat's work. A reloaded window's
    chat wasn't filed, so it has no "head" to compare."""
    wt = worktree_mod.adopt(info) if info else None
    if not isinstance(wt, worktree_mod.Worktree) or "head" not in info:   # several projects': adopt looked at each head
        return wt
    on = worktree_mod.git(wt.path, "symbolic-ref", "--short", "-q", "HEAD")[1]
    if not wt.detached and on != wt.branch:
        return None
    ours = worktree_mod.git(wt.path, "merge-base", "--is-ancestor", str(info.get("head")), "HEAD")[0] == 0
    return wt if ours else None


def old_note(agent, orchestrator) -> dict | None:
    """Until Jan 31 2027: where the open chat's worktree was noted before chats had records. Read once, at the start."""
    folder = getattr(orchestrator, "transcript_dir", None)
    try:
        f = Path(folder or "") / "worktree.json"
        info = json.loads(f.read_text()) if folder and len(agent.messages) > 1 else None
        if folder:
            f.unlink()
        return info
    except (OSError, ValueError):
        return None


def attach(agent, orchestrator, info: dict | None) -> None:
    """The conductor works for the chat that was just opened: it reports to its record and gets its worktree back."""
    if orchestrator is None:
        return
    orchestrator.record = record = agent.chat_record
    orchestrator.chat_ws = agent.ws
    orchestrator.jobs = max([getattr(orchestrator, "jobs", 0), *(j.get("n", 0) for j in record.data["jobs"])])
    if getattr(orchestrator, "worktrees", False):
        orchestrator._remember_worktree(_marked(info))


def _show(agent) -> None:
    """The panel draws the chat again as it is now."""
    agent.ui.emit({"type": "cleared"})
    agent.ui.emit({"type": "restored", "messages": agent._visible_messages(), "chat": agent.chat_record.view()})


def rolled_back(agent, said: str) -> None:
    """The panel's /rollback, and what it did."""
    if said.startswith("rolled back"):
        _show(agent)
    agent.ui.emit({"type": "info", "text": said})


def _stop(agent, orchestrator) -> bool:
    """Stop the running worker, before the chat is filed. If it won't stop, stay in its chat and show it again
    (the panel has emptied itself)."""
    if rewind.stop(orchestrator, agent):
        if orchestrator is not None:
            agent.cancel.clear()
            mark(agent, orchestrator)
        return True
    _show(agent)
    agent.ui.emit({"type": "error", "text": "Couldn't stop the running work, so this chat stays open. Try again."})
    return False


def _ghost(agent, orchestrator, on: bool) -> None:
    """A ghost chat saves no worker transcripts, and its workers save nothing either."""
    if orchestrator is None:
        return
    orchestrator.ghost = on
    if on:
        orchestrator.saved_transcript_dir = orchestrator.transcript_dir
        orchestrator.transcript_dir = None
        return
    from .agent import worker_log_dir
    orchestrator.transcript_dir = getattr(orchestrator, "saved_transcript_dir", None) \
        or worker_log_dir(agent.session_file)


def leave_ghost(agent, orchestrator) -> bool:
    if not agent.set_incognito(False):
        return False
    _ghost(agent, orchestrator, False)
    return True


def new_chat(agent, orchestrator=None) -> None:
    """New chat is a normal chat; incognito is picked when a chat starts (New ghost chat)."""
    if not _stop(agent, orchestrator):
        return
    was_ghost = leave_ghost(agent, orchestrator)
    if not was_ghost:
        agent.reset()
    forget(agent, orchestrator)
    agent.ui.emit({"type": "cleared"})
    if was_ghost:
        agent.ui.emit({"type": "incognito", "on": False})


def start_over(agent, orchestrator=None) -> str:
    """The terminal's /clear, while nothing runs. A ghost chat stays one."""
    if rewind.running(orchestrator):
        return rewind.RUNS
    mark(agent, orchestrator)
    agent.reset()
    forget(agent, orchestrator)
    return "new conversation"


def set_ghost(agent, orchestrator, on: bool) -> None:
    if on or agent.incognito:
        if not _stop(agent, orchestrator):
            agent.ui.emit({"type": "incognito", "on": agent.incognito})
            return
        if not on:
            leave_ghost(agent, orchestrator)
            forget(agent, orchestrator)
        elif agent.incognito:
            agent.reset()  # New ghost chat while in one: a fresh ghost chat
            forget(agent, orchestrator)
        else:
            agent.set_incognito(True)
            forget(agent, orchestrator)  # before the ghost chat: an empty worktree goes with its chat
            _ghost(agent, orchestrator, True)
        agent.ui.emit({"type": "cleared"})
    agent.ui.emit({"type": "incognito", "on": agent.incognito})


def open_chat(agent, orchestrator, sid: str) -> None:
    if not _stop(agent, orchestrator):
        return
    if leave_ghost(agent, orchestrator):  # the ghost chat is dropped, as on New chat
        forget(agent, orchestrator)
        agent.ui.emit({"type": "incognito", "on": False})
    visible = agent.load_history_session(sid)
    if visible is None:
        if orchestrator is not None and getattr(orchestrator, "worktrees", False):
            orchestrator._save_worktree()  # as it was before _stop noted it for filing
        agent.ui.emit({"type": "error", "text": "Could not load selected session."})
        return
    info = agent.chat_record.data["worktree"]  # forget() clears it
    forget(agent, orchestrator)
    if orchestrator is not None:
        orchestrator.load_history(visible)
    attach(agent, orchestrator, info)
    agent.ui.emit({"type": "cleared"})
    agent.ui.emit({"type": "restored", "messages": visible, "chat": agent.chat_record.view()})
