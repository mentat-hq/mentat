"""Pushes a worker that keeps planning to make its first edit (result: docs/self-hosting-benchmark.md, "on by default").

In 48 of 59 saved runs that hit the time limit, the worker had thought for over 40,000 characters without changing a file,
against 9 of 60 runs that passed (Dec 25 2026). Characters and not minutes, so it means the same on any computer."""
from __future__ import annotations

from . import links
from .plan import EDIT_TOOLS

THOUGHT = 40_000  # characters of thinking, over all replies of one worker, without a saved edit
REPLIES = 5  # at most this many replies are held to TOOLS
TOOLS = (*EDIT_TOOLS, "submit_plan", "read_file", "outline")  # outline: an edit to a big file is sent back to it first
NOTE = ("(Automatic note from mentat, not the person.) You have planned long enough without an edit. Make your first edit now, with the best "
        "design you have: you can correct it afterwards. Until then you can only read, plan and edit; the other tools come back after it. "
        "If this task needs no edit, say so in one sentence: that brings them back too.")
BACK = ("(Automatic note from mentat, not the person.) All tools are back. Go on with the task. If it is done, reply with the whole answer, "
        "for a reader who hasn't seen your last reply.")
TAIL = 1500


class EditPush:
    """One worker's count. Nothing happens unless it is on, and it pushes once."""

    def __init__(self, on: bool, ws=None) -> None:
        self.on, self.ws, self.saved = on, ws, len(ws.undo) if ws else 0
        self.thought, self.tail, self.active, self.replies = 0, "", False, 0

    def think(self, text: str) -> None:
        self.thought, self.tail = self.thought + len(text), (self.tail + text)[-TAIL:]

    def edited(self) -> bool:
        """A file of the project was saved. A scratch file elsewhere is no first edit, and a task about a file outside waits out the push."""
        if not (new := self.ws.undo[self.saved:]):
            return False
        roots = [r.resolve() for r in links.projects(self.ws.root)]   # the root moves to the worktree with the first edit
        return any(p.resolve().is_relative_to(r) for p, _ in new for r in roots)

    def replied(self) -> None:
        """A whole reply came: one that failed or was asked again doesn't count."""
        self.replies += self.active

    def before_reply(self, messages: list[dict], ui, trip) -> None:
        """Starts the push, or ends it at the first saved edit or after REPLIES replies."""
        if not self.on:
            return
        edited = self.edited()
        if self.active and (edited or self.replies >= REPLIES):
            trip("edit_push_edited" if edited else "edit_push_ignored")
            ui.info("(the first edit is made; all tools are back)" if edited else "(still no edit; all tools are back)")
            self.stop()
        elif edited:
            self.on = False
        elif self.active:
            if not any(NOTE in str(m.get("content")) for m in messages):  # a compaction took it out
                self._ask(messages)
        elif self.thought > THOUGHT:
            self.active = True
            trip("edit_push")
            ui.info(f"(no edit after {self.thought} characters of thinking; asking for the first one)")
            self._ask(messages)

    def answered(self, messages: list[dict], ui, trip) -> bool:
        """A pushed worker answered in text: its task may need commands and no edit, so that isn't the end of the run."""
        if not self.active or self.edited():
            return False
        trip("edit_push_answered")
        ui.info("(no edit needed, it says; all tools are back)")
        self.stop()
        messages.append({"role": "user", "content": BACK})
        return True

    def stop(self) -> None:
        self.on = self.active = False

    def _ask(self, messages: list[dict]) -> None:
        last = messages[-1]
        if last.get("role") == "tool":  # a user message would make the thinking so far leave the prompt, and the design with it
            last["content"] = f"{last.get('content') or ''}\n\n{NOTE}"
        else:  # here it has left already
            messages.append({"role": "user", "content": f"{NOTE}\nThe end of your thinking so far:\n{self.tail}"})

    def tools(self, tools: list[dict]) -> list[dict]:
        return [t for t in tools if t["function"]["name"] in TOOLS] if self.active else tools
