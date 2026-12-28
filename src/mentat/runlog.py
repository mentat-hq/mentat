"""What a view that opens during a run needs to show it: the chat before the run, then the run's own events.

The agent keeps the run, not the view, so a closed or moved panel neither stops nor loses it (RunLog.heard).
"""
from __future__ import annotations

import threading
import time

# The events the panel draws a run from. The rest (lists, settings, hosts) it asks for itself when it opens.
CARDS = {"approve_edit", "approve_command", "approve_access", "ask", "ssh_prompt"}
DRAWN = {"say", "think", "info", "tool_start", "tool_end", "tool_output", "run_start", "job_start", "checklist", "plan",
         "worktree", "checkpoint", "orch_reply", "reaction", "secret_found", "note", "open_preview"}
STREAMED = {"say", "think", "tool_output"}
LATEST = {"usage", "progress"}  # only the newest counts, and they come between the pieces of one text
ENDS = {"done", "cancelled", "error", "cleared", "rewound"}
KEPT = {"asked", "job_start", "checklist", "plan", "worktree", "checkpoint", "orch_reply", "note"}  # a long run drops others first
MAX_TEXT = 50_000  # of one streamed piece; its end is what the person was reading
MAX_EVENTS = 4000  # what the panel keeps of one job


class RunLog:
    def __init__(self) -> None:
        self.lock = threading.RLock()  # orders the events going out, so a view that opens misses none
        self.before: list[dict] | None = None  # the chat as it was when the run started; None: nothing runs
        self._events: list[dict] = []
        self._latest: dict[str, dict] = {}
        self._cards: dict = {}  # by id, for as long as someone waits on one: an error can end the log before that
        self._failed: dict | None = None  # why the last run ended: nothing else keeps that
        self._steers: dict = {}  # sent during a run and not yet taken in
        self._waited = self._since = 0  # ms this run waited on cards, and when the cards open now began to wait

    def begin(self, before: list[dict] | None) -> None:
        self.before, self._events, self._latest, self._failed = before, [], {}, None
        self._waited, self._since = 0, _now()

    def run(self) -> list[dict]:
        return [*([self._failed] if self._failed else self._events), *self._latest.values(), *self._cards.values()]

    def asked(self, msg: dict, **more) -> None:
        """A message of the person, which the panel drew itself."""
        if self.before is not None:
            self._keep({"type": "asked", "text": str(msg.get("text") or ""), "images": msg.get("images") or [],
                        "mid": msg.get("mid") or "", **more})

    def heard(self, msg: dict, ui, agent) -> bool:
        """A message from the panel, before the agent acts on it. True: a view opened, and this answered it."""
        kind = msg.get("type")
        with self.lock:
            if kind == "attach":
                ui.emit({"type": "restored", "messages": agent._visible_messages() if self.before is None else self.before,
                         "chat": agent.chat_record.view(), "run": self.run(), "now": _now()})
            elif kind == "task":
                self.asked(msg)  # drawn already, also when it waits for its turn
            elif kind == "steer" and msg.get("via") != "worker":  # the worker's own view shows those
                self._steers[msg.get("id")] = {"text": msg.get("text"), "images": msg.get("images")}
            elif kind == "unsteer":
                self._steers.pop(msg.get("id"), None)
            elif kind in ("approval", "answer") and type(msg.get("id")) is int:
                self.answered(msg.get("id"))
        return kind == "attach"

    def started(self, msg: dict, ui, agent) -> None:
        """The agent takes up a message."""
        if msg.get("steer_id") is not None:
            ui.steered([msg.get("steer_id")])
        with self.lock:
            if self.before is None and not msg.get("_stopped"):  # a typed stop starts nothing
                self.begin(agent._visible_messages())
                self.asked(msg)

    def add(self, event: dict) -> None:
        kind = event.get("type")
        if kind in ENDS and not event.get("idle"):
            ran = self.before is not None
            waited = self._waited + (_now() - self._since if self._cards else 0)
            if ran and waited and kind in ("done", "cancelled", "error"):
                event["waited"] = waited  # goes out with it: the panel leaves it out of the time the run took
            self.begin(None)
            if kind == "error" and ran:
                self._failed = {**event, "at": _now()}
        elif kind in CARDS:
            if not self._cards:
                self._since = _now()
            self._cards[event.get("id")] = {**event, "at": _now()}
        elif kind == "steered":
            for item in (self._steers.pop(i, None) for i in event.get("ids") or []):
                if item:
                    self.asked(item, steered=True)
        elif self.before is None:
            return
        elif kind in LATEST:
            self._latest[kind] = {**event, "at": _now()}
        elif kind in DRAWN:
            last = self._events[-1] if self._events else {}
            if kind in STREAMED and last.get("type") == kind:
                last["text"] = (str(last.get("text") or "") + str(event.get("text") or ""))[-MAX_TEXT:]
            else:
                self._keep(event)
            if kind == "tool_start":
                self._latest.pop("progress", None)  # it was about the text before

    def cards(self) -> list[dict]:
        """What waits for the person now."""
        return list(self._cards.values())

    def answered(self, req_id) -> None:
        """Nobody waits on this card any more."""
        with self.lock:
            if self._cards.pop(req_id, None) and not self._cards:
                self._waited += _now() - self._since

    def _keep(self, event: dict) -> None:
        self._events.append({**event, "at": _now()})
        if len(self._events) > MAX_EVENTS:
            del self._events[next((i for i, e in enumerate(self._events) if e["type"] not in KEPT), 0)]


def _now() -> int:
    return int(time.time() * 1000)
