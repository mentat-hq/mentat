"""A chart that the person made in the Chart Builder, as a button at the end of the chat. It is kept as a note on the message that it follows
(requestchat.py), so no model ever reads it, and it goes where that message goes."""
from __future__ import annotations

import json
import time

from . import chartpage
from .erg import duck

LONGEST = 64_000  # letters of one chart's description
FIELDS = {"path": str, "what": dict, "head": str, "step": str, "made": bool, "long": dict}


def asked(m: dict) -> dict | None:
    """What the page's chart_made holds, without what no chart has."""
    chart = m.get("chart")
    if not isinstance(chart, dict):
        return None
    its = {k: chart[k] for k, kind in FIELDS.items() if isinstance(chart.get(k), kind)}
    return {"type": "chart_made", "chart": its} if its.get("path") and its.get("what") and len(json.dumps(its)) <= LONGEST else None


def seen(m: dict) -> bool:
    """Whether the chat shows this message."""
    return m.get("role") in ("user", "assistant") and bool(m.get("content")) and not str(m["content"]).startswith("(Automatic note from mentat")


def lines(notes: list | None) -> list[dict]:
    return [{"role": "assistant", "content": n["text"], "note": n["id"], **({"charts": n["charts"]} if n.get("charts") else {})} for n in notes or []]


def _waiting(agent) -> list[tuple[str, bool, dict]]:
    """(chat, whether it belongs above the first message, note) of those that hang on no message yet."""
    return vars(agent).setdefault("charts_waiting", [])


def _place(agent) -> None:
    """Hang what waits on its message: not in a chat without one, and not while the summary is written, which replaces them all."""
    with agent.save_lock, agent.chat_record.lock:  # the page's messages have a thread of their own
        waiting, shown = _waiting(agent), [m for m in agent.messages[1:] if seen(m)]
        waiting[:] = [w for w in waiting if w[0] == agent.chat_record.data["id"]]
        if shown and not agent.condensing:
            for _, early, note in waiting:
                shown[0 if early else -1].setdefault("early" if early else "notes", []).append(note)
            waiting.clear()


def first(agent) -> list[dict]:
    """Those that hang on no message of this chat yet."""
    _place(agent)
    return lines([note for _, _, note in _waiting(agent)])


def settled(agent) -> list[dict]:
    """The chat's messages to save."""
    _place(agent)
    return agent.messages[1:]


def cut(agent, gone: list[dict]) -> None:
    """These messages leave the chat. A chart from before the first one waits for the next first one."""
    if early := [n for m in gone for n in m.get("early") or []]:
        _waiting(agent).extend((agent.chat_record.data["id"], True, n) for n in early)


def made(ui, agent, msg: dict, conductor=None) -> None:
    """The page's chart_made {chart}. Also while a task runs."""
    chart = msg["chart"]
    try:
        file = chartpage._file(agent, conductor, chart["path"])
    except (duck.DataError, OSError, ValueError):
        file = None
    for old in (c for m in agent._visible_messages() for c in m.get("charts") or []):
        if {**old, "was": 0} == {**chart, "was": 0} and not (file and chartpage._changed(file, old.get("was"))):  # the same one again
            return
    if file:
        chart = chart | {"was": chartpage.mark(file)}  # so that it can say later that the file has changed
    note = {"id": f"chart{time.time_ns()}", "text": "", "charts": [chart]}
    with agent.save_lock, agent.chat_record.lock:
        _waiting(agent).append((agent.chat_record.data["id"], not any(map(seen, agent.messages[1:])), note))
        _place(agent)
    try:
        if any(map(seen, agent.messages[1:])):
            agent.save_session()
    except OSError:  # a full disk: the next save has it too
        pass
    ui.emit({"type": "note", **note})
