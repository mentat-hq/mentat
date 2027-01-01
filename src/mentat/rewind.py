"""Edit a sent message: stop the work, rewind the chat to before that message, roll the code back, rerun.

Every message the person sends is stamped with an id from the panel (`mid`) and with the code state at that
moment (`cp`): the worker worktree's HEAD, or "" when the chat had no worktree yet (the start). One sent while a worker
runs gets the state at that run's end: the run belongs to an earlier message, which stays. Editing message k
then means: stop any running worker, drop message k and everything after it from the session and from the
conductor's memory (so the wrong turn can't keep steering the model), and put the worktree's files back to `cp`
with worktree.restore, which records the rollback as a new commit, so it can itself be undone. Then the panel
sends the edited text as a new message. No branches: the old turns are gone from the chat, their code stays in
the branch history.

Rolling the files back is not done silently when something besides mentat changed them since: uncommitted edits
in the worktree, commits that aren't mentat checkpoints, or a branch that was pushed. Then `plan` lists those
risks and the panel asks first (Roll back / Keep files / Cancel).
"""
from __future__ import annotations

import time

from . import chartchip, runsteps
from . import worktree as worktree_mod

SUMMARY = "Summary of earlier work"


def code_mark(orchestrator) -> str | None:
    """The code state to remember on a new message. None when there's nothing to roll back to (no worktrees)."""
    if orchestrator is None or not getattr(orchestrator, "worktrees", False):
        return None
    wt = getattr(orchestrator, "worktree", None)
    if wt is None:
        return ""  # before the chat's worktree existed: rolling back means back to where it started
    if not isinstance(wt, worktree_mod.Worktree):
        sha = wt.mark()
        orchestrator._save_worktree()
        return sha
    code, sha = worktree_mod.git(wt.path, "rev-parse", "HEAD")
    return sha if code == 0 else None


def _is_bubble(m: dict) -> bool:
    """A user message the panel shows as a bubble (the same rule as its "restored" handler)."""
    return (m.get("role") == "user" and bool(m.get("content")) and not str(m["content"]).startswith(SUMMARY)
            and not str(m["content"]).startswith("(Automatic note from mentat"))


def find(messages: list[dict], mid: str | None, index: int | None) -> int | None:
    """Position in `messages` of the message to edit: by its id, else the index-th user bubble (older chats)."""
    if mid:
        for i, m in enumerate(messages):
            if m.get("role") == "user" and m.get("mid") == mid:
                return i
    if isinstance(index, int) and index >= 0:
        bubbles = [i for i, m in enumerate(messages) if i > 0 and _is_bubble(m)]
        if index < len(bubbles):
            return bubbles[index]
    return None


def stop(orchestrator, agent, timeout: float = 60.0) -> bool:
    """Stop the running worker and wait until its run has wound down (its report is in the chat). False on timeout."""
    if orchestrator is None:
        return True
    t = getattr(orchestrator, "bg_thread", None)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if not getattr(orchestrator, "busy", False) and (t is None or not t.is_alive()):
            return True
        agent.cancel.set()  # again each time: a run that is just starting, or restarting its worker, clears it
        time.sleep(0.05)
    return False


def plan(orchestrator, entry: dict) -> dict:
    """What rolling the code back to `entry` would do: {"target": sha or None, "risks": [...], "label": ...}.
    target None = nothing to roll back (no worktree, or the files are already there)."""
    if orchestrator is None or not getattr(orchestrator, "worktrees", False):
        return {"target": None, "risks": [], "note": "files kept (worker worktrees are off)"}
    wt = orchestrator.worktree
    if wt is None:
        return {"target": None, "risks": [], "note": ""}
    cp = entry.get("cp")
    if cp is None:
        # Sent before messages remembered their code state: the files can't be matched to it.
        return {"target": None, "risks": ["This message has no saved code state, so files can't be rolled back."],
                "note": "", "keep_only": True}
    one = isinstance(wt, worktree_mod.Worktree)
    heads = {"": cp or wt.base} if one else wt.at(cp)
    each = {"": wt} if one else wt.each()
    if heads is None or not one and wt.lost(heads) or any(n in each and worktree_mod.git(each[n].path, "cat-file", "-e", f"{sha}^{{commit}}")[0] for n, sha in heads.items()):
        return {"target": None, "risks": ["Its code state is gone from the branch, so files can't be rolled back."],
                "note": "", "keep_only": True}
    there = {n: _risks(t, heads.get(n) or t.base) for n, t in each.items()}
    if all(r is None for r in there.values()):
        return {"target": None, "risks": [], "note": ""}
    risks = [f"{n}: {r}" if n else r for n, found in there.items() for r in found or []]
    risks += ["It was sent while mentat worked, so what that run changed after it goes too."] if entry.get("mid_run") else []
    risks += [] if one else [f"{n}'s files stay as they are: it has no worktree." for n in wt.plain]
    return {"target": heads[""] if one else cp, "risks": risks, "note": ""}


def _risks(wt: worktree_mod.Worktree, target: str) -> list[str] | None:
    """What going back to `target` would undo beside mentat's own work. None: it is there already."""
    risks: list[str] = []
    _, head = worktree_mod.git(wt.path, "rev-parse", "HEAD")
    dirty = worktree_mod.dirty(wt)
    if head == target and not dirty:
        return None
    if dirty:
        _, out = worktree_mod.git(wt.path, "status", "--porcelain", "--ignore-submodules=dirty")
        n = len([ln for ln in out.splitlines() if ln.strip()])
        risks.append(f"{n} file{'s' if n != 1 else ''} changed outside mentat since its last step.")
    _, out = worktree_mod.git(wt.path, "diff", "--name-only", "--no-renames", "-z", target)
    if yours := sorted(wt.person & set(out.split("\0"))):
        risks.append(f"What you changed yourself in {', '.join(yours[:3])}{' and more' if len(yours) > 3 else ''} goes too.")
    elif worktree_mod.unsaved_since(wt, target):
        risks.append("What was changed by hand between two runs goes too.")
    _, log = worktree_mod.git(wt.path, "log", "--format=%s", f"{target}..HEAD")
    own = [s for s in log.splitlines() if s and not s.startswith(worktree_mod.CHECKPOINT_PREFIX)]
    if own:
        risks.append(f"{len(own)} commit{'s' if len(own) != 1 else ''} since then {'are' if len(own) != 1 else 'is'}"
                     f" not mentat's: {own[0][:60]}")
    code, pushed = worktree_mod.git(wt.path, "rev-list", "--count", f"{target}..@{{u}}")
    if code == 0 and pushed.strip() not in ("", "0"):
        risks.append(f"{wt.branch} was pushed after this message.")
    return risks


def rewind(agent, orchestrator, i: int, code: str = "rollback") -> tuple[bool, str]:
    """Drop agent.messages[i:] (and the conductor's memory of them), and roll the files back unless code=="keep".
    Returns (ok, a short note on what happened to the files)."""
    entry = agent.messages[i]
    note, restored = "", False
    if code != "keep":
        p = plan(orchestrator, entry)
        note = p.get("note", "")
        if p["target"] is not None:
            ok, msg = worktree_mod.restore(orchestrator.worktree, p["target"])
            orchestrator._save_worktree()
            if not ok:
                return False, msg
            restored = True
            note = "files rolled back" if not msg.startswith("already") else ""
            emit = getattr(orchestrator.ui, "emit", None)
            cps = worktree_mod.list_checkpoints(orchestrator.worktree)
            if callable(emit) and cps:
                emit({"type": "checkpoint", "branch": orchestrator.worktree.branch, **cps[-1],
                      "restored": p["target"]})
        elif orchestrator is None or orchestrator.worktree is None:
            try:
                note = _undo_in_place(agent, i) or note
            except runsteps.NotAll as e:
                return False, f"Not everything is back yet, so do it again when this is solved: {e}"
    else:
        note = "files kept"
    if hasattr(agent, "chat_record"):
        agent.chat_record.cut(agent.messages[i:])
    # A message sent during a run stands before the report on it. That stays with its request, or the conductor would do it again.
    # So does the note on a run that the person undid (runundo.py), unless the worktree went back to before that.
    asked = {m["mid"] for m in agent.messages[:i] if m.get("mid")}
    chartchip.cut(agent, agent.messages[i:])
    agent.messages = agent.messages[:i] + [m for m in agent.messages[i:] if m.get("of") in asked and not (restored and m.get("undone"))]
    if hasattr(agent, "checkpoints"):
        agent.checkpoints = [c for c in agent.checkpoints if c[0] < i]
    if hasattr(agent, "clear_inflight"):
        agent.clear_inflight()
    agent.save_session()
    if orchestrator is not None:
        with orchestrator.lock:
            orchestrator.pending_steer = []
        orchestrator.reaction = None
        orchestrator.actions = []
        orchestrator.was_cancelled = False
        # The conductor forgets the rewound turns: its memory is rebuilt from what is left of the chat.
        orchestrator.load_history(agent._visible_messages())
    return True, note


def _undo_in_place(agent, i: int) -> str:
    """Without a worktree: undo what every turn from message i on did to the files."""
    # min: an /undo may have gone below a later turn's start
    undo_idx = min([len(agent.ws.undo), *(undo for at, undo in getattr(agent, "checkpoints", None) or [] if at >= i)])
    done, kept = runsteps.back(agent.ws, agent.messages[i:], undo_idx)
    return "; ".join(filter(None, ["files rolled back" if done else "", kept]))


RUNS = "a worker is running: stop it first"


def running(orchestrator) -> bool:
    """A worker is at it. One that has just ended files its report first."""
    if orchestrator is None:
        return False
    if not orchestrator.live and orchestrator.bg_thread is not None:
        orchestrator.bg_thread.join(5)
    return orchestrator.live or orchestrator.bg_thread is not None and orchestrator.bg_thread.is_alive()


def drop_failed(agent) -> None:
    """A message that could not be sent left the chat again: it began no turn."""
    agent.checkpoints = [c for c in agent.checkpoints if c[0] < len(agent.messages)]


def undo(agent, orchestrator=None) -> str:
    """/undo: take the last change to the files back, and say so. With a conductor the chat keeps it, for its memory."""
    if orchestrator is None:
        return agent.ws.undo_step()
    if running(orchestrator):
        return RUNS
    if orchestrator.worktree is not None:
        said = orchestrator.undo_step()
    else:
        said = agent.ws.undo_step()
        if said.startswith("reverted"):
            with orchestrator.lock:
                orchestrator.messages.append({"role": "assistant", "content": f"(the person undid the last edit: {said})"})
    if said.startswith(("reverted", "files are back")):
        agent.messages.append({**orchestrator.messages[-1], "undone": True})
        agent.save_session()
    return said


def rollback(agent, orchestrator=None) -> str:
    """/rollback: take back the last request, with what was said while it ran. In a worktree every state stays on its
    branch, so nothing has to be asked first."""
    if orchestrator is None:
        return agent.rollback_turn()
    if running(orchestrator):
        return RUNS
    drop_failed(agent)
    if not agent.checkpoints:
        return "no checkpoint to restore"
    i = agent.checkpoints[-1][0]
    if not i:
        return "that turn is only a summary now: /undo takes its changes back one by one"
    risks = plan(orchestrator, agent.messages[i])["risks"]
    ok, note = rewind(agent, orchestrator, i)
    if not ok:
        return note if note.startswith("Not everything") else f"nothing changed: {note}"
    note = "" if note.startswith("files kept") else note        # that there was no worktree says nothing here
    return " ".join([f"rolled back last turn ({note or 'no file edits to revert'})" if note or not risks else "rolled back last turn.", *risks])
