"""What the chat shows about one request while the conductor's worker has it: the mark on the person's message, trouble notes
and the worker's report. The conductor calls these from its own threads."""
from __future__ import annotations

import os
from pathlib import Path

from . import chartpage, links, rewind, runcommits, runsteps, worktree


def _plain_edited(orchestrator) -> list[str]:
    """Plain folders of a linked workspace that this run edited: they have no worktree, so commits don't hold them."""
    wt = getattr(orchestrator, "worktree", None)
    trees = {} if wt is None or isinstance(wt, worktree.Worktree) else wt.trees
    home = wt.home if wt is not None and not isinstance(wt, worktree.Worktree) else getattr(orchestrator, "root", None)
    linked = links.of(home) if home is not None else {}
    undo = getattr(orchestrator, "_undo_all", ())
    if not linked or not undo:
        return []
    edited = [Path(os.path.realpath(p)) for p, _ in undo]
    return [n for n, real in linked.items()
            if n not in trees and any(p == (r := Path(os.path.realpath(real))) or r in p.parents for p in edited)]


def keep_leftovers(orchestrator, text: str = "") -> None:
    """What a run that was cut off left uncommitted gets an undo point, and is that run's."""
    if orchestrator.keep_leftovers(text) and (run := orchestrator.last_run):
        run["cp_end"] = rewind.code_mark(orchestrator)
        run.pop("cp_left", None)
        _only_saved(orchestrator, run)


def _only_saved(orchestrator, run: dict) -> None:
    """A run that saved what was there before it, and changed nothing, begins where it ended."""
    if runcommits.only_before(orchestrator.worktree, run):
        run["cp"] = run["cp_end"]
        del run["before"]


def saved_message(msg: dict, text: str, images: list[str] | None, orchestrator=None) -> dict:
    """The person's message as the chat keeps it."""
    entry: dict = {"role": "user", "content": text}
    if images:
        entry["images"] = images
    if isinstance(msg.get("mid"), str) and msg["mid"]:
        entry["mid"] = msg["mid"][:64]
    busy = orchestrator is not None and orchestrator.busy   # read first: a run that ends in between has made its last commit by then
    if not busy and getattr(orchestrator, "worktrees", False):
        keep_leftovers(orchestrator, text)
    if (cp := rewind.code_mark(orchestrator)) is not None:
        entry["cp"] = cp  # the code as it was: editing this message rolls back to here
        if busy:
            entry["mid_run"] = True  # the running request stays when this one is edited, so its work must too: done()
    return entry


def ask(agent, orchestrator, msg: dict, text: str, images: list[str] | None) -> dict:
    """The person's message goes in the chat. One that no worker is running for begins a turn, which /rollback takes back."""
    begins = not orchestrator.busy      # read once: a run may end in between
    if begins:
        agent.checkpoints.append((len(agent.messages), len(agent.ws.undo)))
        orchestrator.steps = None
    entry = saved_message(msg, text, images, orchestrator)
    if begins:
        orchestrator.last_run = entry
    if begins and agent.session_file and not agent.incognito:     # a ghost chat keeps nothing
        orchestrator.steps = runsteps.Steps(entry.setdefault("steps", []), agent.save_session)
    agent.messages.append(entry)
    return entry


def no_model(agent, text: str, images: list[str] | None, terminal: bool) -> dict:
    """What a run or the conductor gets to answer a message that needs no model. The terminal chat does those itself."""
    from . import commands  # it needs parts of agent.py
    code = None if terminal or images else commands.on_page(agent, text)
    return {"code": code} if code else {}


def by_code(agent, task: str, code) -> str:
    """Without a conductor: a turn of the chat that `code` answers in place of the model."""
    from .agent import Cancelled
    agent.checkpoints.append((len(agent.messages), len(agent.ws.undo)))
    mid, agent.next_mid, agent.actions = agent.next_mid, None, []
    agent.messages.append({"role": "user", "content": task, **({"mid": mid} if mid else {})})
    if agent.cancel.is_set():  # stopped as it began: what a command does can't be taken back
        raise Cancelled()
    out = code(agent.cancel.is_set)
    if agent.cancel.is_set():
        raise Cancelled()
    agent.messages.append({"role": "assistant", "content": out})
    agent.save_session()
    return out


class RequestInChat:
    def __init__(self, agent, orchestrator, entry: dict) -> None:
        self.agent, self.orchestrator = agent, orchestrator
        self.entry = entry  # the person's message, as saved
        self.notes: dict[str, dict] = {}

    def react(self, emoji: str) -> None:
        self.entry["reaction"] = emoji  # kept in the session JSON, shown under the bubble
        mid = {"mid": self.entry["mid"]} if "mid" in self.entry else {}
        self.agent.ui.emit({"type": "reaction", "emoji": emoji, **mid})
        self.agent.save_session()

    def note(self, nid: str, text: str, keep: bool) -> None:
        """A trouble note. Kept on the message it follows, not as a message, so no model ever reads it."""
        if keep and nid in self.notes:
            self.notes[nid]["text"] = text
        elif keep:
            self.notes[nid] = {"id": nid, "text": text}
            self.agent.messages[-1].setdefault("notes", []).append(self.notes[nid])
        self.agent.ui.emit({"type": "note", "id": nid, "text": text})
        if keep:
            self.agent.save_session()

    def stopped(self, text: str) -> None:
        """The person stopped the message before a worker had it. text: empty when it was one to a run, which says its
        own end."""
        if text:
            self.agent.messages.append({"role": "assistant", "content": text})
            self.agent.clear_inflight()
        self.agent.save_session()
        if text:
            self.agent.ui.emit({"type": "cancelled", "text": text, "actions": []})

    def done(self, summary: str, was_cancelled: bool, actions: list[dict]) -> None:
        # re/re_ask: what this report answers, so a reload still shows its "replying to" header
        # when the person wrote again before it landed (ui/src/panel/chat.ts, the "head" item).
        report = {"role": "assistant", "content": summary, "re_ask": self.entry["content"][:200]}
        title = getattr(self.orchestrator, "job_title", "")
        if isinstance(title, str) and title:
            report["re"] = title
        if charts := chartpage.shown(actions) if not was_cancelled else []:
            report["charts"] = charts
        for m in reversed(self.agent.messages):
            if m is self.entry:
                break
            if m.pop("mid_run", False):
                m["cp"] = rewind.code_mark(self.orchestrator)
        if self.entry.get("cp") is not None and (end := rewind.code_mark(self.orchestrator)) is not None:
            self.entry["cp_end"] = end      # with "cp" what this run changed, for runcommits.py
            if (wt := self.orchestrator.worktree) and worktree.dirty(wt):
                self.entry["cp_left"] = True    # it ended with changes that no undo point holds yet
            elif not self.entry["cp"] and end == getattr(wt, "base", None):
                self.entry["cp_end"] = ""       # a new worktree that it left as it was
            else:
                _only_saved(self.orchestrator, self.entry)
            if plain := _plain_edited(self.orchestrator):
                self.entry["plain"] = plain
        self.agent.messages.append(report)
        # By id only: without one the panel would mark the last message, maybe a newer one.
        # A run that didn't finish loses its "working on it".
        if mid := self.entry.get("mid"):
            report["of"] = mid  # stays as long as its request does (rewind)
            self.entry["reaction"] = "✅" if self.orchestrator.finished else ""
            self.agent.ui.emit({"type": "reaction", "emoji": self.entry["reaction"], "mid": mid})
        self.agent.save_session()
        self.agent.clear_inflight()
        # by: the conductor gave up on it, so the person doesn't know yet
        gave_up = {"by": "mentat"} if was_cancelled and self.orchestrator.stop_reason not in ("", "asked in chat") else {}
        self.agent.ui.emit({"type": "cancelled" if was_cancelled else "done", "text": summary, "actions": actions, **gave_up, **({"charts": charts} if charts else {})})
