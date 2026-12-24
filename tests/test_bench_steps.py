"""The bench records how files change during a run (#709): bench/selfhost/steps.py, driven through run_mentat."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bench" / "selfhost"))

import run as bench_run  # noqa: E402
import steps  # noqa: E402

# Stands in for mentat: edits files the way tools do, and reports each call on the JSON channel.
_FAKE = '''
import json, sys, time
from pathlib import Path
def say(**e): print(json.dumps(e), flush=True)
def tool(name, detail, do, *lines, status="ok", first="updated"):
    say(type="tool_start", name=name, detail=detail)
    do()
    for ln in lines: say(type="info", text="  " + ln)
    say(type="tool_end", name=name, status=status, detail=first)
    time.sleep(0.4)   # the model thinks between calls
say(type="ready")
sys.stdin.readline()
tool("read_file", "a.py", lambda: None)
tool("replace_lines", "a.py", lambda: Path("a.py").write_text("x = 2\\n"))
tool("run_command", "pytest -q", lambda: None, "....", "1 failed, 4 passed in 0.8s", status="failed", first="exit code 1")
tool("run_command", "ls", lambda: None)
tool("write_file", "new/b.bin", lambda: (Path("new").mkdir(), Path("new/b.bin").write_bytes(b"\\x00\\xff\\n")))
tool("run_command", "rm c.txt", lambda: (Path("c.txt").unlink(), Path(".mentat").mkdir(), Path(".mentat/n").write_text("n")))
say(type="done", text="ok")
'''


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    root = tmp_path / "clone"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    (root / "a.py").write_text("x = 1\n")
    (root / "c.txt").write_bytes(b"caf\xe9\r\n")   # not UTF-8, CRLF
    _git(root, "add", ".")
    _git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    return root


def _harness(tmp_path: Path, code: str) -> Path:
    pkg = tmp_path / "harness" / "src" / "mentat"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "__main__.py").write_text(code)
    return tmp_path / "harness"


def test_a_run_is_recorded_and_replays_to_its_final_state(tmp_path: Path, clone: Path):
    harness = _harness(tmp_path, _FAKE)
    start = tmp_path / "start"
    _git(tmp_path, "clone", "-q", str(clone), str(start))
    out = tmp_path / "out"
    out.mkdir()
    before = (_git(clone, "status", "--porcelain"), (clone / ".git" / "index").read_bytes())
    m = bench_run.run_mentat({"id": "t", "prompt": "p"}, clone, "m", 60, out / "events.jsonl", False,
                             harness=harness, steer=False)
    assert m["end"] == "done"
    assert (before[0], (clone / ".git" / "index").read_bytes()) == ("", before[1])   # the clone's own index is untouched

    seen = []
    for s in steps.replay(start, out / "steps.jsonl"):
        seen.append((s["tool"], s["what"], s.get("paths"), s.get("test"), (start / "a.py").read_text()))
    assert seen == [("replace_lines", "a.py", ["a.py"], None, "x = 2\n"),
                    ("run_command", "pytest -q", None, "1 failed, 4 passed in 0.8s", "x = 2\n"),
                    ("write_file", "new/b.bin", ["new/b.bin"], None, "x = 2\n"),
                    ("run_command", "rm c.txt", ["c.txt"], None, "x = 2\n")]
    assert (start / "new" / "b.bin").read_bytes() == b"\x00\xff\n" and not (start / "c.txt").exists()


def test_a_broken_recorder_never_stops_the_run(tmp_path: Path):
    """No git here: each step says what went wrong, and replay refuses to pretend."""
    log = steps.StepLog(tmp_path, "HEAD", tmp_path / "steps.jsonl")
    log.event(1.0, {"type": "tool_start", "name": "write_file", "detail": "a"})
    log.event(1.1, {"type": "tool_end", "name": "write_file", "status": "ok"})
    log.close(2.0)
    rows = [json.loads(x) for x in (tmp_path / "steps.jsonl").read_text().splitlines()]
    assert rows and all("error" in r for r in rows)
    with pytest.raises(ValueError):
        list(steps.replay(tmp_path, tmp_path / "steps.jsonl"))


def test_an_error_ends_the_run_at_once(tmp_path: Path, clone: Path):
    """Two evals on Dec 24 waited 10 minutes for a model that had died after 14 seconds, and called it a hang."""
    harness = _harness(tmp_path, '''
import json, sys
print(json.dumps({"type": "ready"}), flush=True)
sys.stdin.readline()
print(json.dumps({"type": "error", "text": "the engine closed the stream"}), flush=True)
sys.stdin.read()   # like mentat: waits for the next message
''')
    m = bench_run.run_mentat({"id": "t", "prompt": "p"}, clone, "m", 60, tmp_path / "events.jsonl", False, hang=8,
                             harness=harness, steer=False)
    assert (m["end"], m["final"]) == ("error", "the engine closed the stream")
    assert m["wall_s"] < 8


def test_a_failed_run_keeps_the_end_of_the_engine_log(tmp_path: Path):
    engine, passed, failed = (tmp_path / n for n in ("engine", "passed", "failed"))
    for d in (engine, passed, failed):
        d.mkdir()
    bench_run.save_engine_log({"pass": False}, engine, failed)   # no log: nothing to save
    assert not list(failed.iterdir())
    (engine / "server.log").write_text("x" * 300_000 + "GGML_ASSERT")
    bench_run.save_engine_log({"pass": True}, engine, passed)
    bench_run.save_engine_log({"pass": False}, engine, failed)
    log = (failed / "server.log").read_text()
    assert not list(passed.iterdir()) and len(log) == 200_000 and log.endswith("GGML_ASSERT")
