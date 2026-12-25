"""The demo as a tour in the chat (#741): which message is typed in next, and what the check found after each run.

Three steps: fix the reports, one retry when something is still wrong, add a discount code. The person only presses
Enter. The state is one small file outside the project (demo._prefill_file), so the terminal and the panel share it."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
from collections.abc import Callable, Iterator
from pathlib import Path

from . import daemons, demo, llm
from .demo_files import FEATURE, REPORTS

MARKS = {"Report1Price": "price", "Report2Shipping": "shipping", "Report3Carts": "cart"}


def _load(root: Path) -> dict | None:
    """This folder's tour while it is on, else None."""
    try:
        d = json.loads(demo._prefill_file().read_text(encoding="utf-8"))
        return d if Path(d["root"]) == root.resolve() and d["text"] else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _save(state: dict) -> None:
    f = demo._prefill_file()
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(state), encoding="utf-8")
        os.replace(tmp, f)
    except OSError:
        pass  # the box stays empty


def _code(root: Path) -> str:
    """The shop's code as it is now, to tell a run that changed it from an answered question."""
    h = hashlib.sha256()
    for f in sorted(root.glob("*.py")):
        try:
            h.update(f.name.encode() + b"\0" + f.read_bytes() + b"\0")
        except OSError:
            pass  # sending a message must never fail on this
    return h.hexdigest()


def resume(root: Path) -> str:
    """The message for a chat that starts now. One that was sent but never finished (a crash) comes back."""
    ended(root, finished=False)
    return demo.prefill(root)


def on(root: Path) -> bool:
    return _load(root) is not None


def sent(root: Path, text: str) -> None:
    """A message goes out. Until its run ends, nothing is offered."""
    s = _load(root)
    if s is None or s.get("sent") or not text.strip() or text.lstrip().startswith("/"):
        return
    _save({**s, "sent": True, "pid": os.getpid(), "own": text.strip() != s["text"], "before": _code(root)})


def ended(root: Path, finished: bool) -> dict | None:
    """The run ended. Checks the shop and moves on. Returns what to show, or None: the same message is typed in again
    after a stop or an error, and after a message of their own that changed no code."""
    s = _load(root)
    if s is None or not s.get("sent"):
        return None
    pid = s.pop("pid", 0)
    if pid != os.getpid() and daemons.pid_alive(pid):
        return None  # another chat's run is still going
    before = s.pop("before", None)
    if not finished or (s.pop("own", False) and before == _code(root)):
        _save({**s, "sent": False})
        return None
    fixed, tests_ok = demo.check(root)
    out: dict = {"marks": {MARKS[r]: r in fixed for r in REPORTS}, "tests_ok": tests_ok, "end": False}
    text = ""
    if s.get("step") == "feature":
        out.update(feature=demo.feature_works(root), end=True)
    else:
        if not s.get("retried"):
            text = demo.retry_text(fixed, tests_ok)
        s = {**s, "retried": True, "step": "reports" if text else "feature"}
        text = text or FEATURE
    _save({**s, "sent": False, "text": text})
    return {**out, "text": text}


@contextlib.contextmanager
def run(agent, box) -> Iterator[None]:
    """One message in the terminal chat. An error or Ctrl-C ends the run, never the chat."""
    finished = False
    try:
        yield
        finished = not agent.was_cancelled
    except KeyboardInterrupt:
        agent.ui.info("\n(stopped)")
    except (OSError, RuntimeError) as e:
        agent.ui.info(f"error talking to {llm.engine_name()}: {e}. Is it running? (mentat doctor)")
    if box:
        in_terminal(agent.ws.root, box, finished, agent.ui.info)


def in_terminal(root: Path, box, finished: bool, say: Callable[[str], None]) -> None:
    """After a run in the terminal chat: the result line, and the next message in the box."""
    try:
        out = ended(root, finished)
    except (OSError, KeyboardInterrupt):  # the check could not run, or they stopped it: the same message again
        out = ended(root, finished=False)
    if out:
        say(line(out))
        if out["end"]:
            say("That's the demo. The shop's files are in this folder.")
    box.typed = box.typed or demo.prefill(root)  # a pasted picture's tag stays


def line(out: dict) -> str:
    """The result in one line, for the terminal."""
    marks = {**out["marks"], **({"FREESHIP added": out["feature"]} if "feature" in out else {}),
             **({} if out["tests_ok"] else {"shop's tests": False})}
    return f"{sum(out['marks'].values())} of {len(out['marks'])} fixed  " + "  ".join(
        f"{'✓' if ok else '✕'} {name}" for name, ok in marks.items())
