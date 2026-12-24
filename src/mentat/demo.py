"""A tiny shop with reported bugs, for trying the agent right after setup and for a quick end-to-end test (#731)."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

from . import hardware
from .approvals import split_chain
from .demo_files import CHECK, CHECK_FEATURE, PROMPT, REPORTS, SENTENCES, SHOP, TRY_MD

DEFAULT_PATH = Path.home() / "mentat-demo"
SOURCE = "git+https://github.com/mentat-hq/mentat"

# The calculator demo that came before the shop: replaced in place while untouched, removed by --reset.
OLD_DEMO = {"calc.py": "c78fcab7a37d97cbcf0ff42addc06872ea2980a9a26fb470754614367e9f2e67",
            "test_calc.py": "8e1368741416f48ec05aa78f51932413897c468d14b23e52915e0677c3ef86f0"}

SCORE = ("On mentat's own code, real changes are much harder: it finished 11 of 67 tries (Dec 2026).")
_GPU_WATCH = "Everything runs on your own computer: watch the GPU with `nvidia-smi` while it works."
_CPU_WATCH = ("Everything runs on your own computer in CPU mode, where this demo has not been measured: expect fewer "
              "fixes and long waits. Watch it with `htop` or Task Manager while it works.")


def self_cmd() -> str:
    """How to call this tool again: the installed command, or uvx from GitHub."""
    return "mentat" if shutil.which("mentat") else f"uvx --from {SOURCE} mentat"


def try_md(tier: hardware.HwTier | None = None) -> str:
    """Return TRY.md tailored to the active hardware tier."""
    active = tier or hardware.detect()
    return TRY_MD.format(score=SCORE, watch=_CPU_WATCH if active.name == "cpu" else _GPU_WATCH)


def is_old_demo(path: Path) -> bool:
    """The calculator demo exactly as it was written, so nobody's work is lost by replacing it."""
    try:
        return {f.name for f in path.iterdir()} - {"__pycache__"} == {*OLD_DEMO, "TRY.md"} and all(
            hashlib.sha256((path / n).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == h
            for n, h in OLD_DEMO.items())
    except OSError:
        return False


def create(path: Path = DEFAULT_PATH, reset: bool = False, tier: hardware.HwTier | None = None) -> bool:
    """Write the demo files. Leaves an existing folder alone unless reset. Returns True if written."""
    old = path.is_dir() and is_old_demo(path)
    if path.exists() and any(path.iterdir()) and not (reset or old):
        return False
    write(path, tier)
    save_prefill(path)
    return True


def write(path: Path, tier: hardware.HwTier | None = None) -> None:
    path.mkdir(parents=True, exist_ok=True)
    for name in OLD_DEMO:
        (path / name).unlink(missing_ok=True)
    for name, text in {**SHOP, "TRY.md": try_md(tier)}.items():
        (path / name).write_text(text, encoding="utf-8")


# ---------- the first message, typed in for the user ----------

def _prefill_file() -> Path:
    # Outside the project, so a cloned repo can't put words in the user's input box.
    return Path.home() / ".local" / "share" / "mentat" / "prefill.json"


def save_prefill(root: Path) -> None:
    try:
        _prefill_file().parent.mkdir(parents=True, exist_ok=True)
        _prefill_file().write_text(json.dumps({"root": str(root.resolve()), "text": PROMPT}))
    except OSError:
        pass  # the box stays empty


def prefill(root: Path) -> str:
    """The message waiting for this folder, or ''."""
    try:
        d = json.loads(_prefill_file().read_text())
        return str(d["text"]) if Path(d["root"]) == root.resolve() and not d.get("sent") else ""
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def use_prefill(root: Path) -> None:
    """A first message was sent from this folder: don't offer the text again."""
    if prefill(root):
        try:
            _prefill_file().unlink()
        except OSError:
            pass  # it shows once more


def received(root: Path, msg: dict) -> None:
    """The JSON agent got a message to work on: a real one uses the waiting text up, and `mentat demo --test` sends a
    deadline with each message (checks.deadline_low)."""
    if msg.get("deadline"):
        os.environ["MENTAT_DEADLINE"] = str(msg["deadline"])
    text = str(msg.get("text") or "")
    if text.strip() and not text.lstrip().startswith("/"):
        use_prefill(root)


# ---------- is it fixed? ----------

CHECK_S = 20  # one check takes about 0.1 s; a shop that hangs is not fixed


def _tests_pass(folder: Path, target: str) -> bool:
    try:
        return subprocess.run([sys.executable, "-m", "unittest", "-q", target], cwd=folder, capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=CHECK_S).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@contextlib.contextmanager
def _copy_with(path: Path, checks: str) -> Iterator[Path]:
    with tempfile.TemporaryDirectory(prefix="mentat-demo-check-") as tmp:
        copy = Path(tmp) / "shop"
        shutil.copytree(path, copy, ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__"))
        (copy / "test_shop.py").write_text(SHOP["test_shop.py"], encoding="utf-8")  # an edited test proves nothing
        (copy / "check_shop.py").write_text(checks, encoding="utf-8")
        yield copy


def feature_works(path: Path) -> bool:
    """The tour's last step: FREESHIP makes shipping free, and only with the code."""
    with _copy_with(path, CHECK_FEATURE) as copy:
        return _tests_pass(copy, "check_shop.Feature")


def check(path: Path) -> tuple[list[str], bool]:
    """(the reports that are fixed, whether the shop's original tests still pass), tried on a copy of the folder."""
    with _copy_with(path, CHECK) as copy:
        return [r for r in REPORTS if _tests_pass(copy, f"check_shop.{r}")], _tests_pass(copy, "test_shop")


def report(fixed: list[str], tests_ok: bool, took: str = "") -> bool:
    """Print the verdict. True when everything is fixed and nothing broke."""
    print(f"{len(fixed)} of {len(REPORTS)} fixed{took}")
    for r, what in REPORTS.items():
        print(f"  {'fixed    ' if r in fixed else 'not fixed'}  {what}")
    if not tests_ok:
        print("  broken     the shop's own tests, which passed before")
    return tests_ok and len(fixed) == len(REPORTS)


# ---------- mentat demo --test ----------

_PY = r"(?:python3?(?:\.\d+)?|py -3)"
_SCRIPT = re.compile(_PY + r"""\s+-c\s+(?:'[^']*'|"[^"$`\\]*")\s*""")  # one quoted script, line breaks and all
_NAME = r"(?:\./)?\w[\w-]*(?:\.\w+)*"  # a file or folder right here: no path, no wildcard
_OK = re.compile(rf"{_PY}(?: .*)?|(?:uv run )?pytest(?: .*)?|cd {_NAME}|(?:rm|del)(?: -f)?(?: {_NAME}\.py)+"
                 r"|(?:ls|cat|type|dir|echo|head|tail|grep|pwd)(?: .*)?|git (?:status|diff|log)(?: .*)?")


def allowed(command: str) -> bool:
    """Nobody is there to answer a card, so only what this task needs: Python and pytest (which --allow already
    trusts to run the project's code), reading, and removing a scratch file."""
    if _SCRIPT.fullmatch(command.strip()):
        return True
    parts = split_chain(command)  # None: it writes to a file, substitutes a command, runs in the background...
    return bool(parts) and all(_OK.fullmatch(p.strip()) for p in parts)


AGENT = [sys.executable, "-m", "mentat"]


def retry_text(fixed: list[str], tests_ok: bool) -> str:
    """What to send about the first try, or '' when nothing is wrong."""
    left = [SENTENCES[r] for r in REPORTS if r not in fixed]
    out = [] if tests_ok else ["test_shop.py passed before and fails now. Fix the code, not the test."]
    if len(left) == 1:
        out.append(f"Still wrong: {left[0][0].lower()}{left[0][1:]} Find the cause and fix it.")
    elif left:
        out.append("Still wrong: " + " ".join(f"{i}. {x}" for i, x in enumerate(left, 1)) + " Find the causes and fix them.")
    return " ".join(out)


def run_agent(root: Path, model: str | None, limit: float, again: Callable[[], str] = str) -> str:
    """Let mentat work on PROMPT in root as the panel would, for up to `limit` seconds a message. `again` gives the next
    message for the same chat, or ''. Returns '' when it finished, else why it didn't."""
    cmd = [*AGENT, "--json", "--auto-edit", "--incognito", "--orchestrator", "--dir", str(root)]
    p = subprocess.Popen(cmd + (["--model", model] if model else []), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1, cwd=root,
                         env={**os.environ, "MENTAT_DEADLINE": str(int(time.time() + limit))})
    lines: queue.Queue = queue.Queue()
    threading.Thread(target=lambda: [lines.put(x) for x in p.stdout] + [lines.put(None)], daemon=True).start()

    def send(**msg) -> None:
        try:
            p.stdin.write(json.dumps(msg) + "\n")
            p.stdin.flush()
        except OSError:
            pass  # it died: the reader sees the end

    end, last, sent, timed_out = time.monotonic() + limit, "", False, ""
    try:
        while True:
            try:
                line = lines.get(timeout=max(0.0, end - time.monotonic()))
            except queue.Empty:
                if timed_out:
                    return timed_out
                timed_out, end = f"stopped at the {limit / 60:.0f} minute limit", time.monotonic() + 10
                send(type="cancel")  # and wait for it, so no command it started is left running
                continue
            if line is None:
                return timed_out or f"mentat {'stopped before it finished' if sent else 'did not start'}. {last}"
            try:
                e = json.loads(line)
            except ValueError:
                e = None
            if not isinstance(e, dict):
                last = line.strip() or last  # e.g. "Ollama isn't answering", or the end of a traceback
                continue
            kind = e.get("type")
            if kind == "ready" and not sent:
                sent = True
                send(type="task", text=PROMPT)
            elif kind == "approve_command":
                yes = not e.get("host") and allowed(str(e.get("command", "")))
                if not yes:
                    print(f"refused: {str(e.get('command', ''))[:100]}", flush=True)
                send(type="approval", id=e["id"], approved=yes)
            elif kind == "approve_edit":
                send(type="approval", id=e["id"], approved=True)
            elif kind == "approve_access":
                send(type="approval", id=e["id"], choice="no")
            elif kind == "ask":
                send(type="answer", id=e["id"], text="Use your best judgement.")
            elif kind == "check_diagnostics":
                send(type="diagnostics", id=e["id"], errors=[])
            elif sent and kind in ("done", "cancelled", "error") and not e.get("idle"):
                more = again() if kind == "done" and not timed_out else ""
                if not more:
                    return timed_out or ("" if kind == "done" else str(e.get("text") or kind))
                end = time.monotonic() + limit
                send(type="task", text=more, deadline=int(time.time() + limit))
    finally:
        try:
            p.stdin.close()
            p.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            p.kill()
            p.wait()


def test(model: str | None = None) -> int:
    """Fresh shop, mentat works alone, then the check, with one retry like the tour. 0 = all fixed, 1 = not,
    2 = mentat never got to work."""
    tier = hardware.detect()
    limit = 3600 if tier.name == "cpu" else 600
    print(f"mentat works on a fresh copy of the demo, alone, for up to {limit // 60} minutes a message.", flush=True)
    with tempfile.TemporaryDirectory(prefix="mentat-demo-", ignore_cleanup_errors=True) as tmp:
        root = Path(tmp).resolve() / "mentat-demo"
        write(root, tier)
        t0 = time.monotonic()
        tries = 0

        def again() -> str:
            nonlocal tries
            tries += 1
            if tries > 1:
                return ""
            fixed, tests_ok = check(root)
            text = retry_text(fixed, tests_ok)
            broke = "" if tests_ok else ", broke the shop's tests"
            print(f"first try: {len(fixed)} of {len(REPORTS)} fixed{broke}, "
                  f"{(time.monotonic() - t0) / 60:.1f} minutes" + (". One retry." if text else "."), flush=True)
            return text

        why = run_agent(root, model, limit, again)
        secs = time.monotonic() - t0
        if why:
            print(f"{'retry' if tries else 'first try'}: {why}, {secs / 60:.1f} minutes")
        if why and not tries and secs < limit and all(
                (root / n).is_file() and (root / n).read_text(encoding="utf-8") == t for n, t in SHOP.items()):
            return 2
        return 0 if report(*check(root), took=f", {secs / 60:.1f} minutes") else 1
