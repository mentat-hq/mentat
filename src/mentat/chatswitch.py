"""Leaving one chat for another: New chat, a ghost chat, opening a saved chat, and the terminal's /clear and /resume.

What belongs to a chat goes with it: the conductor's memory, the worktree, and everything allowed "for this chat"
(commands, ssh commands, files outside the project). A running worker is stopped first, so its report is filed in the
chat that asked for it. The chat is filed with its worktree, and gets it back when it is opened again.
"""
from __future__ import annotations

from . import rewind
from . import worktree as worktree_mod


def forget(agent, orchestrator=None) -> None:
    """Drop what the chat being left allowed and, with a conductor, what it remembers."""
    if hasattr(agent.ui, "chat_rules"):
        agent.ui.chat_rules.clear()
    agent.ssh.clear_session()
    agent.access.session_ok.clear()
    agent.checkpoints = []
    if orchestrator is not None:
        orchestrator.clear()


def _mark(agent, orchestrator) -> None:
    """Note the worktree on the chat's last message before it is filed (None: it has none)."""
    if orchestrator is None or not getattr(orchestrator, "worktrees", False) or len(agent.messages) < 2:
        return
    wt = orchestrator.worktree
    if wt is None or worktree_mod.unused(wt):  # an unused one is removed, and a later chat may get its name
        agent.messages[-1]["worktree"] = None
    else:
        agent.messages[-1]["worktree"] = {**wt.to_dict(), "head": worktree_mod.git(wt.path, "rev-parse", "HEAD")[1]}


def _marked(messages: list[dict]) -> worktree_mod.Worktree | None:
    """The worktree the chat was filed with, if it is still there and still holds the chat's work."""
    info = next((m["worktree"] for m in reversed(messages) if "worktree" in m), None)
    wt = worktree_mod.adopt(info) if info else None
    if wt is None:
        return None
    on = worktree_mod.git(wt.path, "symbolic-ref", "--short", "-q", "HEAD")[1]
    if not wt.detached and on != wt.branch:
        return None
    ours = worktree_mod.git(wt.path, "merge-base", "--is-ancestor", str(info.get("head")), "HEAD")[0] == 0
    return wt if ours else None


def _stop(agent, orchestrator) -> bool:
    """Stop the running worker, before the chat is filed. If it won't stop, stay in its chat and show it again
    (the panel has emptied itself)."""
    if rewind.stop(orchestrator, agent):
        if orchestrator is not None:
            agent.cancel.clear()
            _mark(agent, orchestrator)
        return True
    agent.ui.emit({"type": "cleared"})
    agent.ui.emit({"type": "restored", "messages": agent._visible_messages()})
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


def _leave_ghost(agent, orchestrator) -> bool:
    if not agent.set_incognito(False):
        return False
    _ghost(agent, orchestrator, False)
    return True


def new_chat(agent, orchestrator=None) -> None:
    """New chat is a normal chat; incognito is picked when a chat starts (New ghost chat)."""
    if not _stop(agent, orchestrator):
        return
    was_ghost = _leave_ghost(agent, orchestrator)
    if not was_ghost:
        agent.reset()
    forget(agent, orchestrator)
    agent.ui.emit({"type": "cleared"})
    if was_ghost:
        agent.ui.emit({"type": "incognito", "on": False})


def set_ghost(agent, orchestrator, on: bool) -> None:
    if on or agent.incognito:
        if not _stop(agent, orchestrator):
            agent.ui.emit({"type": "incognito", "on": agent.incognito})
            return
        if not on:
            _leave_ghost(agent, orchestrator)
            forget(agent, orchestrator)
        elif agent.incognito:
            agent.reset()  # New ghost chat while in one: a fresh ghost chat
            forget(agent, orchestrator)
        else:
            agent.set_incognito(True)
            forget(agent, orchestrator)  # before saving goes off: it also deletes the saved worktree.json
            _ghost(agent, orchestrator, True)
        agent.ui.emit({"type": "cleared"})
    agent.ui.emit({"type": "incognito", "on": agent.incognito})


def open_chat(agent, orchestrator, sid: str) -> None:
    if not _stop(agent, orchestrator):
        return
    if _leave_ghost(agent, orchestrator):  # the ghost chat is dropped, as on New chat
        forget(agent, orchestrator)
        agent.ui.emit({"type": "incognito", "on": False})
    visible = agent.load_history_session(sid)
    if visible is None:
        agent.ui.emit({"type": "error", "text": "Could not load selected session."})
        return
    forget(agent, orchestrator)
    if orchestrator is not None:
        orchestrator.load_history(visible)
        if getattr(orchestrator, "worktrees", False) and (wt := _marked(agent.messages)) is not None:
            orchestrator._remember_worktree(wt)
    agent.ui.emit({"type": "cleared"})
    agent.ui.emit({"type": "restored", "messages": visible})
