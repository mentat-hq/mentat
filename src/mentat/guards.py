"""What a run keeps straight after its chat is compacted, and the guard on re-reading the same lines (#382, #160)."""

from __future__ import annotations

from . import churn

COMPACT_HEAD = ("\n\n(Context was compacted. Summary of your work on this task so far; "
                "it may be stale, verify git/files for the current state:)\n")


def compacted_task(content: str, summary: str) -> str:
    """Attach the latest compaction summary to the protected task message, replacing any prior one."""
    orig = content.split(COMPACT_HEAD, 1)[0]
    return f"{orig}{COMPACT_HEAD}{summary or '(no summary)'}\n\nContinue the task."


def after_compaction(agent) -> None:
    """An in-run compaction dropped every message: forget per-message bookkeeping."""
    rr = getattr(agent, "rereads", None)
    if rr is not None:
        rr.forget_messages()
    rd = getattr(agent, "reads", None)
    if rd is not None:
        rd.forget_messages()
    wm = getattr(agent, "wm", None)
    if wm is not None:
        wm.by_msg.clear()


def reread_guard() -> churn.RereadGuard:
    return churn.RereadGuard()
