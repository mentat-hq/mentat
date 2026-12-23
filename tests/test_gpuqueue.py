import os
import shutil
import subprocess
import sys

import pytest

from mentat import agent, gpuqueue


def test_labels_are_readable():
    assert gpuqueue._label("python3 bench/selfhost/run.py --only a,b,c --out x") == "bench a +2"
    assert gpuqueue._label("uv run python /tmp/s/react_trial.py gemma4:12b --repeat 2") == "react trial gemma4:12b"
    assert gpuqueue._label("/bin/bash ./run.sh i10 Please fix") == "run i10"
    assert gpuqueue._after_lock("cd x && gpu-wait.sh; flock ~/.cache/mentat/gpu.lock python3 a.py > log") == "python3 a.py"
    assert gpuqueue._where("/home/u/development/mentat/.worktrees/git-safety") == "git-safety"


def test_text_reports_empty_queue():
    snap = {"running": [], "waiting": [], "engine": {"up": False, "models": []}, "gpu": None}
    out = gpuqueue.text(snap)
    assert "nothing holds the lock" in out and "queue  empty" in out and "llama.cpp  not running" in out


def _agent(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "local_identity", lambda refresh=False: agent.Identity("h", "me", set(), set()))
    return agent.Agent(tmp_path, "m", agent.TerminalUI(color=False), enable_mcp=False, incognito=True)


def test_gpu_status_tool_only_where_the_lock_exists(tmp_path, monkeypatch):
    monkeypatch.setattr(gpuqueue, "available", lambda: False)
    a = _agent(tmp_path, monkeypatch)
    assert "gpu_status" not in {t["function"]["name"] for t in a.tools()}
    monkeypatch.setattr(gpuqueue, "available", lambda: True)
    monkeypatch.setattr(gpuqueue, "snapshot", lambda: {"running": [], "waiting": [],
                                                       "engine": {"up": True, "models": []}, "gpu": None})
    assert "gpu_status" in {t["function"]["name"] for t in a.tools()}
    assert "nothing holds the lock" in a.call("gpu_status", {})


@pytest.mark.skipif(not shutil.which("flock"), reason="needs flock")
def test_only_what_a_job_started_is_under_the_lock(tmp_path):
    lock = tmp_path / "gpu.lock"
    env = {**os.environ, "MENTAT_GPU_LOCK": str(lock)}
    ask = [sys.executable, "-c", "import os; from mentat import gpuqueue; print(gpuqueue.under_lock(os.getpid()))"]
    job = subprocess.Popen(["flock", str(lock), "sh", "-c", 'echo on; "$@"; sleep 30', "sh", *ask], env=env, text=True,
                           stdout=subprocess.PIPE, start_new_session=True)
    try:
        assert job.stdout.readline() == "on\n" and job.stdout.readline() == "True\n"
        assert subprocess.run(ask, env=env, capture_output=True, text=True).stdout == "False\n"  # beside the job, not in it
    finally:
        os.killpg(job.pid, 9)
        job.wait()
