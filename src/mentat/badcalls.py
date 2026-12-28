"""Asking the model again after a reply whose tool call can't be used: the worker, its summary and the conductor."""
from __future__ import annotations

from .llamacpp import OpenThoughtCall
from .nudges import BAD_CALL_NOTE, OPEN_THOUGHT_NOTE
from .toolfmt import _bad_tool_call


class BadCalls:
    """Counts them in a row: a long run may meet a few, far apart (#813)."""

    def __init__(self, tries: int) -> None:
        self.tries, self.asked, self.open = tries, 0, 0

    def note(self, e: Exception, ui, trace) -> dict | None:
        """The message to ask again with, or None: another error, or no try is left."""
        if self.asked >= self.tries or not _bad_tool_call(e):
            return None
        self.asked += 1
        if trace:
            trace.guard("bad_call")
        if not isinstance(e, OpenThoughtCall):
            ui.info("(the model's tool call had broken arguments; asking it again)")
            return {"role": "user", "content": BAD_CALL_NOTE.format(err=str(e)[:200])}
        self.open += 1
        if trace:
            trace.guard("open_thought_call")
        ui.info("(the model's tool call began inside its thinking; asking it again)")
        return {"role": "user", "content": OPEN_THOUGHT_NOTE}

    @property
    def think_off(self) -> bool:
        """Without a thought it can't happen again: after two in a row, or for the last try."""
        return self.open > 1 or bool(self.open) and self.asked == self.tries


def summary(agent) -> dict:
    """The reply to "summarize our work". During a run it waits for an engine that goes away, as for any other reply."""
    from . import agent as agent_mod  # agent imports this module
    for left in range(agent_mod.MAX_OLLAMA_OUTAGES, -1, -1):
        try:
            return _summary(agent)
        except (OSError, RuntimeError) as e:
            if not (left and agent.quiet and agent_mod._ollama_transient(e)):
                raise
            agent._wait_for_ollama(e)
    raise AssertionError("not reached")


def _summary(agent) -> dict:
    """Asked once more without a thought."""
    try:
        return agent.chat()
    except OpenThoughtCall:
        if agent.trace is not None:
            agent.trace.guard("open_thought_call")
        before, agent.think_off = agent.think_off, True
        try:
            return agent.chat()
        finally:
            agent.think_off = before
