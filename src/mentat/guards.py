"""What a run keeps straight after its chat is compacted, and the guard on re-reading the same lines (#382, #160)."""

from __future__ import annotations

from . import churn, prtext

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


def did(a: dict, most: int = 500) -> str:
    """One action for a brief. `pytest | tail` with failed tests is no "ok"."""
    red = a.get("status") == "ok" and prtext.passed(a) is False
    return f"{a.get('kind')} {str(a.get('what'))[:most]} ({a.get('result') if red else a.get('status')})"


def own_record(summary: str, actions: list[dict]) -> str:
    """What stands in for a summary that the model left empty or that was cut off: its words so far, then what mentat
    itself saw the run do (Dec 28: a worker went on with "(no summary)" and began its task again)."""
    edited = dict.fromkeys(str(a.get("what")) for a in actions if a.get("kind") == "edit" and a.get("status") == "ok")
    checks = [a for a in actions if a.get("check")]
    lines = [f"- Files changed with the edit tools: {', '.join(edited) or 'none'} (files that commands wrote are not listed)"]
    if checks:
        lines.append(f"- Last check: {checks[-1].get('what')}: {checks[-1].get('result')}")
    if actions:
        lines.append(f"- Last steps: {'; '.join(did(a, 120) for a in actions[-12:])}")
    return "\n".join([*([summary, ""] if summary else []), "From mentat's own record of this task:", *lines])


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


def reread_guard() -> churn.RereadGuard:
    return churn.RereadGuard()


def written(ws, name: str, since: float) -> bool:
    """A command wrote this file in this run: `cat > a.py`, a script's report. A new worktree writes every file, so in a
    git project it must also differ from the last commit, or that commit is of this run."""
    try:
        p = ws.raw_path(name).resolve()
        if not p.is_file() or p.stat().st_mtime < since:
            return False
    except (OSError, ValueError, RuntimeError):
        return False
    code, out = ws._git("status", "--porcelain", "--ignored", "--", p.name, cwd=p.parent)  # its own folder: several projects, several gits
    if code or out.strip():
        return True
    code, at = ws._git("log", "-1", "--format=%ct", "--", p.name, cwd=p.parent)
    return code == 0 and at.strip().isdigit() and int(at) >= int(since)


def stands_still(agent, still: churn.StillGuard, stuck: str, trip) -> str:
    """Red tests and nothing changed for many replies: one note, later the message that the run stops with."""
    verdict = still.verdict()
    if verdict == "stop" and stuck != "stop":
        trip("still_stop")
        msg = still.text(churn.STILL_STOP)
        agent.messages.append({"role": "assistant", "content": msg})
        agent.save_session()
        return msg
    if verdict == "nudge" and not stuck:
        still.noted = True
        trip("still_nudge")
        agent.ui.info(f"(tests red and nothing changed in {still.still} replies; asking it to fix one or report)")
        agent.messages.append({"role": "user", "content": still.text(churn.STILL_NOTE)})
    return ""
