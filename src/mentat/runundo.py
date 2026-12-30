"""The page looks at what one run changed, takes chosen files back, or brings them again. The chat's messages stay.

A run in the project's folder has its states (runsteps.py), one in a worktree its commits (runcommits.py). The page names the
run by the message that began it, and every answer is the whole list as it is then, so the page has nothing to keep."""
from __future__ import annotations

import contextlib
import os
from pathlib import Path

from . import access, requestchat, rewind, runcommits, runsteps
from .undostore import Refused

ASKED = 80      # characters of the request in what the model is told
TELLS = 6       # and of a line that gives a file with keys away


def answer(agent, conductor, msg: dict) -> None:
    """The page's run_changes {mid} and run_undo {mid, paths, forward}. Both get one run_changes back."""
    mid, said, seen = str(msg.get("mid") or ""), {}, {"files": [], "gap": False}
    entry = next((m for m in agent.messages if m.get("role") == "user" and mid and m.get("mid") == mid), None)
    try:
        if entry is None:
            raise Refused("That message isn't in this chat any more.")
        paths = [p for p in msg.get("paths") or [] if isinstance(p, str)]
        if msg.get("type") == "run_undo" and paths:
            said = _move(agent, conductor, entry, paths, msg.get("forward") is True)
        seen = _seen(agent, conductor, entry)
    except (Refused, OSError) as e:
        said.setdefault("why", str(e))
    except Exception as e:  # noqa: BLE001  (it would end mentat, and the page would wait for good)
        said.setdefault("why", f"mentat could not read what this run changed: {type(e).__name__}")
    agent.ui.emit({"type": "run_changes", "mid": mid, **seen, **said})


def _keep_leftovers(conductor, entry: dict) -> None:
    """What a run that was cut off left in its worktree is its work too, as long as no other run went on with it."""
    if entry.get("cp_left") and conductor is not None and conductor.last_run is entry and not rewind.running(conductor):
        requestchat.keep_leftovers(conductor)


def _seen(agent, conductor, entry: dict) -> dict:
    _keep_leftovers(conductor, entry)
    if entry.get("cp_end"):
        wt = conductor.worktree if conductor is not None else None
        got = runcommits.seen(wt, entry)
        base = wt.root
    else:
        got, base = runsteps.seen(agent.ws.root, [entry]), agent.ws.root
        if "steps" not in entry or "cp" in entry and "cp_end" not in entry:     # a ghost chat keeps nothing, and a run may still go on
            got["gap"] = True
    _hide(agent.access, Path(base), got["files"])
    return got


def _hide(rights, base: Path, files: list[dict]) -> None:
    """The page shows no file with keys, and a .env without its values, as in webfiles.py. Nor another file of the run with
    a line of one in it: the run may have given it that name."""
    from .webfiles import _hide_diff
    trusted, told, open_ = rights.env_trusted(), set(), []
    for f in files:
        at = Path(os.path.normpath(base / f["path"]))
        try:
            keys = rights.is_secret(at) or rights.is_secret(at.resolve())
        except (OSError, RuntimeError, ValueError):     # a link that leads to itself
            keys = True
        env = access.is_env_file(at) and not trusted
        if keys or env:
            told |= {ln for ln in _lines(f) if len(ln) >= TELLS and not ln.startswith("#")}
        else:
            open_.append(f)
        if keys:
            f.update(diff=None, hidden=True)
        elif env and f["diff"]:
            f["diff"] = _hide_diff(f["diff"])
    for f in open_:
        if told and not told.isdisjoint(_lines(f)):
            f.update(diff=None, hidden=True)


def _lines(f: dict) -> set[str]:
    return {ln[1:].strip() for ln in (f["diff"] or "").split("\n")[2:] if ln[:1] in ("+", "-", " ")}


def _move(agent, conductor, entry: dict, paths: list[str], forward: bool) -> dict:
    if rewind.running(conductor):
        return {"why": rewind.RUNS}
    _keep_leftovers(conductor, entry)
    try:
        if entry.get("cp_end"):
            try:
                got = runcommits.move(conductor.worktree if conductor is not None else None, entry, paths, forward)
            finally:
                if conductor is not None:
                    conductor._save_worktree()      # an undo over several projects is a new point
        else:
            got = runsteps.move(agent.ws.root, [entry], paths, forward)
    except runsteps.NotAll as e:
        return {"why": f"Not everything is {'there again' if forward else 'back'} yet, so do it again when this is solved: {e}"}
    except (Refused, OSError) as e:
        return {"why": str(e)}
    if got.done:
        _tell(agent, conductor, entry, got.done, forward)
    return {"done": got.done, "kept": got.kept, "unsaved": got.unsaved}


def _tell(agent, conductor, entry: dict, done: list[str], forward: bool) -> None:
    """The model has to know, or it goes on from files that aren't so any more."""
    asked = " ".join(str(entry.get("content") or "").split())[:ASKED]
    told = {"role": "assistant", "content": f"(the person {'brought back' if forward else 'undid'} what the run for \"{asked}\" did to {runsteps.named(done)})"}
    if conductor is not None:
        with conductor.lock:
            conductor.messages.append(told)
    agent.messages.append({**told, "undone": True, "of": entry["mid"]})
    with contextlib.suppress(OSError):      # a full disk: the files are back all the same
        agent.save_session()


def cut(messages: list[dict], i: int) -> list[dict]:
    """The chat without its messages from i on. The note on an earlier run stays: its files are still as the person put them."""
    asked = {m["mid"] for m in messages[:i] if m.get("mid")}
    return messages[:i] + [m for m in messages[i:] if m.get("undone") and m.get("of") in asked]
