"""What one run changed, to look at, to take chosen files back, or to bring them again. The chat's messages stay.

A run in the project's folder has its states (runsteps.py), one in a worktree its commits (runcommits.py). The page names the
run by the message that began it, and every answer is the whole list as it is then, so the page has nothing to keep. `typed` is the terminal chat's /undo run."""
from __future__ import annotations

import contextlib
import os
import uuid
from pathlib import Path

from . import access, requestchat, rewind, runcommits, runsteps, worktree
from .undostore import Refused

ASKED = 80      # characters of the request in what the model is told
TELLS = 6       # and of a line that gives a file with keys away


def changed(m: dict) -> bool:
    """This message began a run that changed files, as far as it says itself: nothing is read for it."""
    return bool(m.get("steps") or m.get("plain")) or "cp_end" in m and (m["cp_end"] != m.get("cp") or bool(m.get("cp_left") or m.get("before")))


def marked(shown: dict, m: dict) -> dict:
    """A message for the page, with what it needs to put the button under a run of an opened chat."""
    if m.get("mid") and changed(m):
        shown["changed"] = True
    if m.get("of") and not m.get("undone"):
        shown["of"] = m["of"]
    return shown


def answer(agent, conductor, msg: dict) -> None:
    """The page's run_changes {mid, brief} and run_undo {mid, paths, forward}. Both get one run_changes back, a brief one
    without the lines: for the button, which needs no more."""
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
        if entry is not None or not msg.get("brief"):
            said.setdefault("why", str(e))
    except Exception as e:  # noqa: BLE001  (it would end mentat, and the page would wait for good)
        said.setdefault("why", f"mentat could not read what this run changed: {type(e).__name__}")
    if msg.get("brief"):
        said["brief"], seen["files"] = True, [{k: v for k, v in f.items() if k != "diff"} for f in seen["files"]]
    agent.ui.emit({"type": "run_changes", "mid": mid, **seen, **said})


def _leftovers(conductor, entry: dict) -> bool:
    """What a run that was cut off left in its worktree is its work too, as long as no other run went on with it."""
    return bool(entry.get("cp_left")) and conductor is not None and conductor.last_run is entry and not rewind.running(conductor) and conductor.only_leftovers()


def _seen(agent, conductor, entry: dict) -> dict:
    unsaved = _leftovers(conductor, entry)      # only looked at: a "continue" has to find it unsaved
    if entry.get("cp_end") or unsaved:
        wt = conductor.worktree if conductor is not None else None
        got = runcommits.seen(wt, entry, unsaved)
        base = wt.root
    else:
        got, base = runsteps.seen(agent.ws.root, [entry]), agent.ws.root
        if "steps" not in entry or "cp" in entry and "cp_end" not in entry:     # a ghost chat keeps nothing, and a run may still go on
            got["gap"] = True
    if entry.get("plain"):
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
    try:
        if _leftovers(conductor, entry):
            runcommits.on_branch(conductor.worktree)
            requestchat.keep_leftovers(conductor)
            with contextlib.suppress(OSError):
                agent.save_session()
        if entry.get("cp_end"):
            try:
                got = runcommits.move(conductor.worktree if conductor is not None else None, entry, paths, forward)
            finally:
                if conductor is not None:
                    conductor._save_worktree()      # an undo over several projects is a new point
            if got.done and (wt := conductor.worktree) and (cps := worktree.list_checkpoints(wt)):
                agent.ui.emit({"type": "checkpoint", "branch": wt.branch, **cps[-1]})     # the page's list of steps has it too
        else:
            try:
                got = runsteps.move(agent.ws.root, [entry], paths, forward)
            except runsteps.NotAll:
                agent.ws.forget_passes()
                raise
            if got.done:
                agent.ws.forget_passes()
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
    agent.messages.append({**told, "undone": True, "of": entry.setdefault("mid", "t" + uuid.uuid4().hex[:12])})      # the terminal gives none
    with contextlib.suppress(OSError):      # a full disk: the files are back all the same
        agent.save_session()


def cut(messages: list[dict], i: int) -> list[dict]:
    """The chat without its messages from i on. The note on an earlier run stays: its files are still as the person put them."""
    asked = {m["mid"] for m in messages[:i] if m.get("mid")}
    return messages[:i] + [m for m in messages[i:] if m.get("undone") and m.get("of") in asked]


# ---- The terminal chat ----

USAGE = "/undo run [@2] [back | show] [all | 1 3 ...]"
STANDS = {"was": "undone", "other": "changed after the run, stays", "big": "too big, stays"}


def _plain(line: str) -> str:
    """One line for the terminal. A name or a line of a file could hold codes that hide text there or draw a row of their own."""
    return "".join(c if c == "\t" or c.isprintable() else c.encode("unicode_escape", "surrogatepass").decode() for c in line.removesuffix("\r"))


def typed(agent, conductor, words: list[str]) -> str:
    """/undo run: the files of the last run that changed some, by number. With numbers or "all" they go back, after "back" they
    come again, after "show" their changed lines come. @2 is the run before. The same as the page's button behind "Done"."""
    return "\n".join(map(_plain, _typed(agent, conductor, words).split("\n")))


def _names(paths: list[str]) -> str:
    return _plain(runsteps.named(paths))


def _typed(agent, conductor, words: list[str]) -> str:
    runs = [m for m in reversed(agent.messages) if m.get("role") == "user" and changed(m)]
    nth = next((int(w[1:]) for w in words if w[:1] == "@" and w[1:].isdecimal()), 1)
    picks = [w for w in words if w[:1] != "@" and w not in ("back", "show")]
    if any(w != "all" and not w.isdecimal() for w in picks) or any(w[:1] == "@" and not w[1:].isdecimal() for w in words) or {"back", "show"} <= {*words}:
        return USAGE
    if not runs:
        return "no run in this chat changed files"
    if not 0 < nth <= len(runs):
        return f"this chat has {len(runs)} run{'s' * (len(runs) > 1)} that changed files: @1 is the last one"
    entry, forward = runs[nth - 1], "back" in words
    try:
        seen = _seen(agent, conductor, entry)
        files = seen["files"]
        if not picks:
            return _list(entry, seen, nth, len(runs))
        chosen = files if "all" in picks else [files[int(w) - 1] for w in picks if 0 < int(w) <= len(files)]
        if "show" in words:
            return "\n".join(f["diff"] or f"{_names([f['path']])}: {'holds keys, so it is not shown' if f.get('hidden') else 'no lines to show'}" for f in chosen)
        free = [f["path"] for f in chosen if f["at"] == ("was" if forward else "now")]
        if not free:
            return f"nothing to {'bring back' if forward else 'undo'} there: /undo run lists the files"
        said = _move(agent, conductor, entry, free, forward)
    except (Refused, OSError) as e:
        return str(e)
    if "why" in said:
        return said["why"]
    left = [f["path"] for f in chosen if f["path"] not in said["done"]]
    done = f"{'brought back' if forward else 'undid'} {_names(said['done'])}" if said["done"] else "nothing changed"
    return done + (f"; {_names(left)} stay{'s' * (len(left) == 1)} as {'it is' if len(left) == 1 else 'they are'}" if left else "")


def _list(entry: dict, seen: dict, nth: int, runs: int) -> str:
    asked, files = " ".join(str(entry.get("content") or "").split()), seen["files"]
    names = [_names([f["path"]]) for f in files]
    wide = min(50, max(map(len, names), default=0))
    which = f"/undo run {'' if nth == 1 else f'@{nth} '}"
    out = [f"\"{asked[:ASKED]}\" changed {len(files)} file{'s' * (len(files) != 1)}:"]
    for n, (f, name) in enumerate(zip(files, names), 1):
        size = " ".join(x for x in (f"+{f['added']}" * bool(f["added"]), f"-{f['removed']}" * bool(f["removed"]), f["state"] if f["state"] != "edited" else "",
                                    STANDS.get(f["at"], "")) if x)
        out.append(f"  {n:>2}  {name:<{wide}}  {size}".rstrip())
    if plain := entry.get("plain"):
        out.append(f"  changes in {_names(plain)} are not listed here: {'it has' if len(plain) == 1 else 'they have'} no worktree")
    if seen["gap"] and not (plain and not entry.get("cp_left")):
        out.append("  mentat could not keep all of it, so what a command changed may be missing here")
    out += [f"{which}all takes them back, {which}1 only the first, {which}show 1 shows its lines"] * any(f["at"] == "now" for f in files)
    out += [f"{which}back all brings them again"] * any(f["at"] == "was" for f in files)
    out += [f"/undo run @{nth + 1} shows the run before"] * (nth < runs)
    return "\n".join(out)
