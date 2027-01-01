"""Stop, pressed or typed: which words mean it, and which messages it leaves unanswered.

Plain code decides, never the model: a model takes seconds to answer, and the run goes on meanwhile. Each Stop raises a
counter (`stops`, on the orchestrator or, without one, on the agent). A message carries the count from when it was sent,
so one that a later Stop overtook in the queue starts nothing. From its turn on a message counts as running, also in the
moment before its run begins (`starting`): a Stop then ends that run before it asks the model."""
from __future__ import annotations

import re
import subprocess
import threading
import time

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


def _live(agent, orchestrator) -> bool:
    return orchestrator.live if orchestrator is not None else getattr(agent, "busy", False) or getattr(agent, "starting", False)


def press(agent, orchestrator) -> bool:
    """The person's Stop. False when nothing was running."""
    if orchestrator is not None:
        return orchestrator.stop_pressed()
    with agent.steer_lock:
        agent.stops += 1
        if live := _live(agent, None):
            agent.cancel.set()
    return live


def begins(agent) -> None:
    """Agent.run starts. A Stop since its message's turn came holds; an older one is over."""
    with agent.steer_lock:
        if agent.owns_cancel and not agent.starting:
            agent.cancel.clear()
        agent.busy, agent.starting = True, False
        if agent.claims_pending:
            agent.runs_pending = max(0, agent.runs_pending - 1)
            agent.claims_pending = False


def failed(agent) -> None:
    """An error ended a message's turn. Before its run began, nothing else takes back that it was about to."""
    with agent.steer_lock:
        if not agent.starting:
            return
        agent.cancel.clear()
        agent.starting = False
        if agent.claims_pending:
            agent.runs_pending = max(0, agent.runs_pending - 1)
            agent.claims_pending = False


def leave(agent, orchestrator, session: threading.Thread | None, within: float = 5) -> None:
    """The chat closes: a run under way is stopped, and gets a moment to end its command and save. Its threads would end
    with the program, and the command go on without it."""
    if session is None or not _live(agent, orchestrator):
        return
    print("Stopping the run…", flush=True)
    press(agent, orchestrator)
    end = time.monotonic() + within
    while _live(agent, orchestrator) and time.monotonic() < end:
        time.sleep(0.02)
    for t in (getattr(orchestrator, "bg_thread", None), session):   # the last words are saved after the run's end
        if t is not None:
            t.join(max(0.0, end - time.monotonic()))


def typed(msg: dict, ui, agent, orchestrator) -> bool:
    """A message as it arrives, before it waits for its turn. True: it is a typed Stop, and the run was stopped."""
    msg["_stops"] = getattr(_target(agent, orchestrator), "stops", 0)
    if msg.get("images") or not WORDS.match(str(msg.get("text") or "")):
        return False
    if not _live(agent, orchestrator):
        return False
    if msg.get("type") == "steer":
        ui.steered([msg.get("id")])  # before the run's end: the panel takes it for the start of a run after that
    if orchestrator is not None:
        msg["_stopped"] = orchestrator.typed_stop(msg)
    else:
        msg["_stopped"] = press(agent, None)
    return msg["_stopped"]


def unanswered(msg: dict, entry: dict, agent) -> None:
    """Without an orchestrator: keep a message that starts nothing in the chat."""
    if msg.get("_counted"):
        with agent.steer_lock:
            agent.runs_pending = max(0, agent.runs_pending - 1)
    last = agent.messages[-1] if agent.messages else {}
    if msg.get("_answered") and last.get("role") == "assistant" and not last.get("tool_calls"):
        agent.messages.insert(-1, entry)  # it answered a card: after the final reply it would read as a yes to that
    else:
        agent.messages.append(entry)
    agent.save_session()


def overtaken(msg: dict, agent, orchestrator) -> bool:
    """A message whose turn has come. True: the person pressed Stop after sending it, so it starts nothing."""
    if msg.get("_stopped"):
        return False
    if orchestrator is None:
        with agent.steer_lock:  # with the count compared and `starting` set in one step, no Stop falls in between
            if msg.get("_stops") in (None, agent.stops):
                agent.cancel.clear()
                agent.starting = True
                return False
        msg["_stopped"] = True
        return True
    orchestrator.wind_down(msg.get("_stops"))
    if msg.get("_stops") in (None, getattr(orchestrator, "stops", 0)):
        return False
    msg["_stopped"] = True
    orchestrator.remember(str(msg.get("text") or ""), msg.get("images"))
    return True


class Stopped(subprocess.SubprocessError):
    """The person pressed Stop while a command ran; it and everything it started was killed."""


def _feed(pipe, text: str) -> None:
    try:
        with pipe:
            pipe.write(text)
    except OSError:
        pass  # it ended without reading all of it


def run(cmd: list[str], *, timeout: float, cancel: threading.Event | None = None, input: str | None = None,
        **kw) -> subprocess.CompletedProcess:
    """subprocess.run with text output captured, ended by Stop too. Never on mentat's own terminal: what it starts can be the project's program."""
    feed = {"stdin": subprocess.DEVNULL} if input is None else {"input": input}
    if cancel is None:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, start_new_session=True, **feed, **kw)
    if cancel.is_set():
        raise Stopped("stopped by the person")
    from .workspace import _kill_tree
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL if input is None else subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, start_new_session=True, **kw)
    if input is not None:  # a second communicate() sends no more input, so a thread does it
        threading.Thread(target=_feed, args=(proc.stdin, input), daemon=True).start()
        proc.stdin = None
    end = time.monotonic() + timeout
    try:
        while True:
            if cancel.is_set():
                raise Stopped("stopped by the person")
            left = end - time.monotonic()
            try:
                out, err = proc.communicate(timeout=max(0.0, min(0.2, left)))
                return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
            except subprocess.TimeoutExpired:
                if left <= 0.2:
                    raise subprocess.TimeoutExpired(cmd, timeout) from None
    except BaseException:
        _kill_tree(proc)
        proc.wait()
        for pipe in (proc.stdout, proc.stderr):
            if pipe:
                pipe.close()
        raise
