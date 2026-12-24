"""Stop, pressed or typed: which words mean it, and which messages it leaves unanswered.

Plain code decides, never the model: a model takes seconds to answer, and the run goes on meanwhile. Each Stop raises a
counter (`stops`, on the orchestrator or, without one, on the agent). A message carries the count from when it was sent,
so one that a later Stop overtook in the queue starts nothing."""
from __future__ import annotations

import re

_SOFT = r"(?:wait|pause|hold\s+on)"
_HARD = r"(?:sto+p+|halt|abort|cancel)"
_VERB = rf"(?:{_HARD}|{_SOFT})"
_TARGET = (r"(?:it|this|that|now|right\s+(?:now|there)|here|immediately|for\s+now|please|pls|all|everything|mentat"
           r"|(?:the\s+)?(?:run|worker|task|job|agent)|what\s+you(?:['’]?re|\s+are)\s+doing|a\s+(?:sec(?:ond)?|minute|moment)"
           r"|(?:working(?:\s+on)?|doing)(?:\s+(?:it|this|that))?)")
_BEFORE = r"^\s*(?:(?:ok|okay|no|hey|just|mentat|please|pls)[\s,]+)*"
# A stop word, maybe a target, then the end or a break and anything: "stop, that's the wrong file". More words without a
# break go to the model: "stop using tabs", "wait for the tests". So do "stop?", file names ("stop.py is broken") and a
# question after a softer word ("wait, which branch is that?"), but not after a hard one ("wait, stop! what is that?").
WORDS = re.compile(
    rf"(?!{_BEFORE}{_SOFT}\b(?!(?:[\s,.!]+{_SOFT})*[\s,.!]+{_HARD}\b).*\?\s*\Z)"
    rf"{_BEFORE}{_VERB}(?:[\s,.!]+{_VERB})*(?:[^\S\n]+{_TARGET})*"
    r"[^\S\n]*(?:$|[\n,;!…—(]|\.{2,}|[.:](?:\s|$)|(?<=\s)[-–]+(?:\s|$))", re.I | re.S)


def _target(agent, orchestrator):
    return orchestrator if orchestrator is not None else agent


def press(agent, orchestrator) -> bool:
    """The person's Stop. False when nothing was running."""
    if orchestrator is not None:
        return orchestrator.stop_pressed()
    agent.stops = getattr(agent, "stops", 0) + 1
    if live := agent.busy:
        agent.cancel.set()
    return live


def typed(msg: dict, ui, agent, orchestrator) -> bool:
    """A message as it arrives, before it waits for its turn. True: it is a typed Stop, and the run was stopped."""
    msg["_stops"] = getattr(_target(agent, orchestrator), "stops", 0)
    if msg.get("images") or not WORDS.match(str(msg.get("text") or "")):
        return False
    if not (agent.busy if orchestrator is None else orchestrator.live):
        return False
    if msg.get("type") == "steer":
        ui.steered([msg.get("id")])  # before the run's end: the panel takes it for the start of a run after that
    if orchestrator is not None:
        msg["_stopped"] = orchestrator.typed_stop(msg)
    else:
        msg["_stopped"] = press(agent, None)
    return msg["_stopped"]


def unanswered(msg: dict, entry: dict, agent) -> None:
    """Without an orchestrator: keep a stopped message in the chat."""
    if msg.get("_counted"):
        with agent.steer_lock:
            agent.runs_pending = max(0, agent.runs_pending - 1)
    agent.messages.append(entry)
    agent.save_session()


def overtaken(msg: dict, agent, orchestrator) -> bool:
    """A message whose turn has come. True: the person pressed Stop after sending it, so it starts nothing."""
    if orchestrator is not None and not msg.get("_stopped"):
        orchestrator.wind_down(msg.get("_stops"))
    if msg.get("_stopped") or msg.get("_stops") is None \
            or msg["_stops"] == getattr(_target(agent, orchestrator), "stops", 0):
        return False
    msg["_stopped"] = True
    if orchestrator is not None:
        orchestrator.remember(str(msg.get("text") or ""), msg.get("images"))
    return True
