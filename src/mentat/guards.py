"""What a run keeps straight after its chat is compacted, and the guard on re-reading the same lines (#382, #160)."""

from __future__ import annotations

from . import churn, plan

COMPACT_HEAD = ("\n\n(Context was compacted. Summary of your work on this task so far; "
                "it may be stale, verify git/files for the current state:)\n")


def condense(agent, mid_run: bool) -> None:
    """Empty the chat for its summary. It is still the same chat, so its approvals and the undo of its turns stay (#686).
    A turn whose messages are gone has message 0: undoing it puts its files back and cuts nothing. mid_run: the turn
    that is going starts at the task, which comes right after the system message."""
    rules, turns = getattr(agent.ui, "chat_rules", None), agent.checkpoints
    allowed = list(rules or [])
    agent.chat_record.across(agent.reset)
    if allowed:
        rules[:] = allowed
    agent.checkpoints = [(0, undo) for _, undo in turns]
    if mid_run and turns:
        agent.checkpoints[-1] = (1, turns[-1][1])


def compacted_task(content: str, summary: str) -> str:
    """Attach the latest compaction summary to the protected task message, replacing any prior one."""
    orig = content.split(COMPACT_HEAD, 1)[0]
    return f"{orig}{COMPACT_HEAD}{summary or '(no summary)'}\n\nContinue the task."


def after_compaction(agent) -> None:
    """An in-run compaction dropped every message: forget per-message bookkeeping, and
    repeat the plan to a worker that is doing the rest of it."""
    rr = getattr(agent, "rereads", None)
    if rr is not None:
        rr.forget_messages()
    rd = getattr(agent, "reads", None)
    if rd is not None:
        rd.forget_messages()
    if note := plan.rest_note(agent):
        agent.messages.append({"role": "user", "content": note})  # the summary may have dropped the steps


def reread_guard() -> churn.RereadGuard:
    return churn.RereadGuard()
