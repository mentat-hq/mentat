"""Stop, pressed or typed: which words mean it, and which messages it leaves unanswered.

Plain code decides, never the model: a model takes seconds to answer, and the run goes on meanwhile. Each Stop raises a
counter (`Orchestrator.stops`). A message carries the count from when it was sent,
so one that a later Stop overtook in the queue starts nothing."""
from __future__ import annotations

import re

# The whole message, so "stop the dev server first" still reaches the model. So does "cancel", which can mean one card.
WORDS = re.compile(r"^\s*(?:(?:ok|okay|no|hey|mentat|please|pls)[\s,]+)*stop"
                   r"(?:\s+(?:it|this|that|now|please|working|(?:the\s+)?(?:worker|run|task|job)))*[\s.!]*$", re.I)


def press(agent, orchestrator) -> bool:
    """The person's Stop. False when nothing was running."""
    if orchestrator is not None:
        return orchestrator.stop_pressed()
    if live := agent.busy:
        agent.cancel.set()
    return live


def typed(msg: dict, orchestrator) -> None:
    """A message as it arrives, before it waits for its turn: a typed Stop ends the run at once."""
    if orchestrator is not None:
        msg["_stops"] = getattr(orchestrator, "stops", 0)
        msg["_stopped"] = orchestrator.typed_stop(msg)


def overtaken(msg: dict, orchestrator) -> None:
    """A message whose turn has come. If the person pressed Stop after sending it, it starts nothing."""
    if msg.get("_stops") is None or msg.get("_stopped"):
        return
    orchestrator.wind_down(msg["_stops"])
    if msg["_stops"] != getattr(orchestrator, "stops", 0):
        msg["_stopped"] = True
        orchestrator.remember(str(msg.get("text") or ""), msg.get("images"))
