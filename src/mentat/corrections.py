"""What the person sends while a run is going stays word for word next to the task when the chat is shortened (#1264)."""
from __future__ import annotations

from . import ctxguard
from .nudges import SENT_BEFORE, STEER_FROM

STEER = "steer"  # marks a message that was sent while the run was going: a correction to its task


def _title(m: dict) -> str:
    text = str(m.get("content") or "")
    for who in STEER_FROM.values():
        text = text.removeprefix(who)
    return " ".join(text.split())[:80]


def keep(agent, tools: list | None = None) -> list[dict]:
    """The messages sent during this run that stay whole. Together they get a third of the room beside the system prompt,
    the tools and the task, so that there is room to work: with more, the oldest go first, and the newest is cut if it
    doesn't fit alone. Says so for each one."""
    messages, cal = agent.messages, agent.ctx_cal
    sent = [m for m in messages[agent._task_idx + 1:] if m.get(STEER)]
    if not sent:
        return []
    last = messages[-1]
    fixed = [messages[0], messages[agent._task_idx], *([last] if last.get("role") != "tool" and not last.get(STEER) else [])]
    room = (ctxguard.budget(agent.context) - ctxguard.estimate(fixed, tools, cal)) // 3
    kept: list[dict] = []
    for m in reversed(sent):
        if ctxguard.estimate([m, *kept], None, cal) > room:
            break
        kept.insert(0, m)
    if not kept and room > 0:
        m, text = sent[-1], str(sent[-1].get("content") or "")
        if m.get("images") and ctxguard.estimate([{**m, "content": ""}], None, cal) > room // 2:
            m["images"] = []
            m["content"] = text = text + "\n(image removed to fit the context window)"
        over = ctxguard.estimate([m], None, cal) - room
        if over > 0:
            m["content"] = ctxguard.shorten(text, max(400, len(text) - cal.cut_chars(text, over) - 100))
        if m[STEER] is True:
            agent.ui.info(f"(this message \"{_title(m)}\" is too long to keep whole while mentat works, so its middle or its picture is left out)")
        m[STEER] = "cut"
        kept = [m]
    for m in sent[:len(sent) - len(kept)]:
        del m[STEER]   # from now on an old message like any other
        agent.ui.info(f"(no room to keep this message word for word any longer: \"{_title(m)}\". Send it again if it still matters)")
    return kept


def after_summary(agent, sent: list[dict]) -> None:
    """The chat is only the task and its summary now: what was sent during the run comes after it. The model has seen it,
    so a note follows that sends it back to the task."""
    agent.messages += sent
    kept = keep(agent, agent.tools())
    agent.messages = [m for m in agent.messages if not any(m is s for s in sent) or any(m is k for k in kept)]
    if kept:
        agent.messages.append({"role": "user", "content": SENT_BEFORE})


def fit(agent, tools: list | None = None) -> None:
    """The hard guard before every request (ctxguard): the system prompt, the task and its corrections are never dropped.
    Turns keep their place in the chat for /edit and /rollback (#1261); one whose message is gone gets 0, as in guards.condense."""
    messages = agent.messages
    task = messages[agent._task_idx] if 0 < agent._task_idx < len(messages) else None
    ctxguard.strip_dead_thinking(messages)
    full = ctxguard.estimate(messages, tools, agent.ctx_cal) > ctxguard.budget(agent.context)
    kept = keep(agent, tools) if task is not None and full else []
    before, done = list(messages), []
    try:
        while True:
            try:
                done += ctxguard.fit(messages, agent.context, tools, cal=agent.ctx_cal,
                                     protect={i for i, m in enumerate(messages) if m is task or any(m is k for k in kept)})
                break
            except ctxguard.ContextOverflow:
                if not agent.ctx_cal.spread(messages, tools):
                    raise
    finally:
        now = {id(m): i for i, m in enumerate(messages)}
        if len(messages) != len(before) or any(a is not b for a, b in zip(messages, before)):
            agent.checkpoints = [(now.get(id(before[at]), 0) if at < len(before) else len(messages), undo) for at, undo in agent.checkpoints]
            if task is not None:
                agent._task_idx = now[id(task)]
    if done:
        agent.ui.info("(fitting the context window: " + ", ".join(done) + ")")
