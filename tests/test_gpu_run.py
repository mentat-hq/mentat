"""scripts/gpu-run.sh: the job's exit code passes through, and the memory watch stops a job when RAM runs out."""
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from mentat import gpuqueue

ROOT = Path(__file__).resolve().parent.parent

pytestmark = pytest.mark.skipif(not (shutil.which("flock") and shutil.which("pgrep") and Path("/proc/meminfo").exists()),
                                reason="needs Linux with flock and pgrep")


def _run(tmp_path, env, *cmd, timeout=60):
    box = tmp_path / "box"
    (box / "bin").mkdir(parents=True)
    (tmp_path / "home" / ".cache" / "mentat").mkdir(parents=True)
    shutil.copy(ROOT / "scripts" / "gpu-run.sh", box / "gpu-run.sh")
    (box / "gpu-wait.sh").write_text("#!/bin/sh\nexit 0\n")
    (box / "bin" / "ollama").write_text(
        f'#!/bin/sh\necho "$@" >>{tmp_path}/ollama.calls\n[ "$1" = ps ] && printf "NAME ID\\ngemma4:12b x\\n"\nexit 0\n')
    for f in (box / "gpu-wait.sh", box / "bin" / "ollama", box / "gpu-run.sh"):
        f.chmod(0o755)
    full = {**os.environ, "HOME": str(tmp_path / "home"), "PATH": f"{box / 'bin'}:{os.environ['PATH']}",
            "GPU_MIN_FREE_GB": "0", "GPU_WATCH_EVERY": "1", **env}
    return subprocess.run([str(box / "gpu-run.sh"), "job", *cmd], env=full, capture_output=True, text=True, timeout=timeout)


def test_exit_code_and_output_pass_through(tmp_path):
    r = _run(tmp_path, {"GPU_STOP_FREE_GB": "0"}, "sh", "-c", "sleep 2; echo done; exit 7")
    assert (r.returncode, r.stdout.strip()) == (7, "done")
    assert not (tmp_path / "home/.cache/mentat/gpu-run.log").exists()


def test_job_is_stopped_and_models_unloaded_when_ram_runs_out(tmp_path):
    marker = tmp_path / "finished"
    t = time.time()
    r = _run(tmp_path, {"GPU_STOP_FREE_GB": "99999"}, "sh", "-c", f"sleep 40 & sleep 40; touch {marker}")
    assert r.returncode != 0 and time.time() - t < 30 and not marker.exists()
    log = tmp_path / "home/.cache/mentat/gpu-run.log"
    for _ in range(100):  # the watcher unloads the models after the job is gone
        if (tmp_path / "ollama.calls").exists() and "stop" in (tmp_path / "ollama.calls").read_text():
            break
        time.sleep(0.2)
    assert "gpu-run: stopped job" in log.read_text() and "RAM free" in r.stderr
    assert (tmp_path / "ollama.calls").read_text().split("\n")[:2] == ["ps", "stop gemma4:12b"]


def test_memory_watch_is_not_listed_as_a_waiting_job(monkeypatch):
    procs = {
        10: {"argv": ["gpu-job:selffix-i8", "/home/u/.cache/mentat/gpu.lock", "python3", "drive.py"], "ppid": 1, "cwd": "/", "start": 100.0},
        11: {"argv": ["/bin/bash", "/home/u/.cache/mentat/gpu-run.sh", "selffix-i8", "python3", "drive.py"], "ppid": 10, "cwd": "/", "start": 100.0},
    }
    monkeypatch.setattr(gpuqueue, "_procs", lambda: procs)
    monkeypatch.setattr(gpuqueue, "_lock_holders", lambda: ({10}, set()))
    monkeypatch.setattr(gpuqueue, "_merge_gate", lambda *a: None)
    running, waiting = gpuqueue.jobs(now=160.0)
    assert [r["name"] for r in running] == ["selffix-i8"] and waiting == []
