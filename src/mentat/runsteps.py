"""The files before and after each step of a run, so that all of it can be taken back: also what a command changed or deleted.

Each edit and each command of a run without a worktree gets two states in undostore.py. Their numbers stand on the message
that began the run ("steps": [[before, after], ...]), so they outlive a restart. What happens between two steps isn't
mentat's and stays: also what the person saves, or a test writes, while an edit is checked. What the person saves while a
command runs, or in the moment that a state is read, can't be told from mentat's work and goes back with it.
Going back starts with the last step (`back`), and stops at a file that someone changed since."""
from __future__ import annotations

import contextlib
import errno
import functools
import os
import threading
from collections.abc import Callable
from pathlib import Path
from time import monotonic

from . import links
from .difftext import unified
from .undostore import Back, Refused, Row, Store

SHOWN = 5
ONE = 10        # seconds that one state may take
SOME = 20       # and all states of a run together, or a tenth of the run's time if that is more
TEXT = 200_000          # bytes, old and new, of one file whose change is shown
ALL_TEXT = 4_000_000    # and of a whole run
GAP = "mentat could not keep every step, so what a command changed may still be there"


class NotAll(Exception):
    """Going back ended part way, in one sentence. The same call goes on from there."""


class Steps:
    def __init__(self, pairs: list, save: Callable[[], None] | None = None):
        self.pairs, self.save = pairs, save     # a pair with a state missing: it could not be kept
        self.store: Store | None = None
        self.open = self.given_up = False
        self.last: list | None = None      # the pair of the step that is open or ended last
        self.held: int | None = None      # the last state
        self.began, self.spent, self.reading = monotonic(), 0.0, 0.0

    def begin(self, ws) -> None:
        """Right before a step changes files, and after its card: what the person does while one waits is theirs."""
        if self.open:
            return
        self.last = None
        if self.given_up:
            if not self.pairs or len(self.pairs[-1]) == 2:
                self.pairs.append([])       # for `back`: from here on something is missing
                self._saved()
            return
        if ws.worktree is not None or ws.use_worktree and ws._git("rev-parse", "--git-dir")[0] == 0:
            return      # a worktree has its own undo points
        self.open = True
        self.pairs.append([])
        self.last = self.pairs[-1]
        if links.of(ws.root):       # its files are in other places
            self.given_up = True
        else:
            self._take(ws.root)
        self._saved()

    def _take(self, root: Path | None = None) -> bool:
        start = monotonic()
        try:
            if root:
                self.store = Store(root)
            self.held = self.store.take(within=ONE, since=self.held)
            self.pairs[-1].append(self.held)
            self.reading += self.store.took
            if self._too_much(self.reading):
                self.store.rest()       # the next run would only wait as long again
            return True
        except (Refused, OSError) as e:     # too big, or a full disk: each further try would take as long. A busy store is free again soon
            self.given_up |= getattr(e, "errno", None) != errno.EBUSY
            return False
        finally:
            self._count(start)

    def _count(self, start: float) -> None:
        self.spent += monotonic() - start       # with the waiting for a store in use
        self.given_up |= self._too_much(self.spent)

    def _too_much(self, seconds: float) -> bool:
        return seconds > max(SOME, (monotonic() - self.began) / 10)

    def end(self) -> None:
        if not self.open:
            return
        self.open, pair = False, self.pairs[-1]
        if pair and not self.given_up and self._take():
            start = monotonic()
            with contextlib.suppress(Refused, OSError):
                if not self.store.changed(*pair, wait=ONE / 2):
                    self.pairs.pop()
            self._count(start)
        self._saved()

    def drop(self) -> None:
        """The last step changed nothing after all."""
        if self.last and self.pairs and self.pairs[-1] is self.last:
            self.pairs.pop()
            self._saved()
        self.open, self.last = False, None

    def finish(self) -> None:
        """The run is over. Whatever goes wrong here, its end has to reach the chat."""
        with contextlib.suppress(Exception):
            self.end()
            self._saved()
            if self.store:
                threading.Thread(target=self._tidy).start()     # it may take seconds. No daemon: a single run ends right after this

    def _tidy(self) -> None:
        with contextlib.suppress(Refused, OSError):
            self.store.tidy()

    def _saved(self) -> None:
        if self.save:
            with contextlib.suppress(OSError):      # a full disk: the run goes on
                self.save()


def step(change: Callable) -> Callable:
    """A method of Workspace that calls self.steps.begin() before it changes files: the step ends with it."""
    @functools.wraps(change)
    def run(ws, *args, **kw):
        if ws.steps is not None:
            ws.steps.end()      # a command that asks again: what the person does while that card waits is theirs
            ws.steps.last = None    # so that drop() never takes the one before
        try:
            return change(ws, *args, **kw)
        finally:
            if ws.steps is not None:
                ws.steps.end()
    return run


def named(paths) -> str:
    paths = [os.fsencode(p).decode(errors="backslashreplace") for p in paths]
    return ", ".join(paths[:SHOWN]) + (f" and {len(paths) - SHOWN} more" if len(paths) > SHOWN else "")


def turns(agent) -> list[tuple[int, int]]:
    """Where each request of a chat that was opened again began, for /rollback."""
    return [(i, len(agent.ws.undo)) for i, m in enumerate(agent.messages) if i and "steps" in m]


def _states(messages: list[dict]) -> tuple[list[tuple[int, int]], bool]:
    """The steps of these messages' runs that have both states, and whether others have not."""
    pairs = [p for m in messages for p in m.get("steps") or []]
    return [(p[0], p[1]) for p in pairs if len(p) == 2], any(len(p) != 2 for p in pairs)


def seen(root: Path, messages: list[dict]) -> dict:
    """What the runs of these messages changed, for a page that shows it before it goes back or comes again: {"files", "gap"}.
    A file's "at" says where it stands: as the run left it ("now"), as before it ("was"), changed by someone else since
    ("other") or never kept ("big"). "diff" is None where there is no text to show. Whoever sends this to a page hides
    what a file with keys holds, as webfiles.py does. gap: some of it was not kept. Refused: it is too old, or damaged."""
    steps, gap = _states(messages)
    rows = Store(Path(root)).rows(steps, ALL_TEXT, TEXT) if steps else []
    return {"files": [shown(row) for row in rows], "gap": gap}


def shown(row: Row) -> dict:
    """One file of `seen`."""
    texts = [_text(x) for x in (row.was, row.now)]
    there = (row.state != "new", row.state != "deleted")
    diff = None
    if row.at != "big" and all(t is not None for t, is_there in zip(texts, there) if is_there):
        diff = unified(texts[0] or "", texts[1] or "", row.path)
    lines = (diff or "")[len(f"--- a/{row.path}\n+++ b/{row.path}\n"):].split("\n")     # a name can hold a line break
    return {"path": row.path, "state": row.state, "at": row.at, "diff": diff, "sizes": list(row.sizes),
            "added": sum(ln.startswith("+") for ln in lines), "removed": sum(ln.startswith("-") for ln in lines)}


def _text(data: bytes | None) -> str | None:
    """None: not text."""
    if data is None or b"\0" in data:
        return None
    with contextlib.suppress(UnicodeDecodeError):
        return data.decode()
    return None


def move(root: Path, messages: list[dict], only: list[str], forward: bool = False) -> Back:
    """Take back what the runs of these messages did to the files in `only`, or do it again. The chat stays as it is.
    NotAll: it ended part way, and the same call goes on from there. Refused: as in `seen`."""
    steps, _ = _states(messages)
    try:
        return Store(Path(root)).move(steps, set(only), forward) if steps else Back()
    except OSError as e:
        raise _part_way(e) from e


def _part_way(e: OSError) -> NotAll:
    return NotAll(f"{named([e.filename]) + ': ' if e.filename else ''}{e.strerror or e}")


def back(ws, messages: list[dict], undo_idx: int) -> tuple[list[str], str]:
    """Take back what the runs of these messages did to the files, the last step first: the paths, and a note on the rest."""
    done, kept, unsaved, gap, later = [], [], [], "", {}
    for pair in [p for m in reversed(messages) for p in reversed(m.get("steps") or [])]:
        if len(pair) < 2:
            gap = GAP
            continue
        try:
            got = Store(Path(ws.root)).back(*pair, later)
        except Refused as e:
            gap = f"{GAP}: {str(e).rstrip('.')}"
            break
        except OSError as e:
            raise _part_way(e) from e
        done += got.done
        kept = [p for p in kept if p not in got.done] + got.kept
        unsaved = [p for p in unsaved if p not in got.done] + got.unsaved
    # The edits outside the project, or without a state. One of a file that is back already would put a state in between there.
    edited, left, failed = ws.undo_all(undo_idx, {*done} - {*kept} if gap else {*done, *kept})
    kept = [*dict.fromkeys([p for p in kept if p not in edited] + [p for p in left if p not in done])]
    unsaved = [*dict.fromkeys(unsaved)]
    return ([p for p in dict.fromkeys(done + edited) if p not in kept and p not in unsaved],
            "; ".join(x for x in (f"kept {named(kept)}, changed after mentat's edit" if kept else "",
                                  f"{named(unsaved)} can't be put back: too big, closed or a skipped folder" if unsaved else "", gap, failed) if x))
