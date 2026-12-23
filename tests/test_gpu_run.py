"""scripts/gpu-run.sh: the job's exit code passes through, and the memory watch stops a job when RAM runs out."""
import http.server
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest

from mentat import gpuqueue

ROOT = Path(__file__).resolve().parent.parent

pytestmark = pytest.mark.skipif(not (shutil.which("flock") and shutil.which("pgrep") and Path("/proc/meminfo").exists()),
                                reason="needs Linux with flock and pgrep")


def _run(tmp_path, env, *cmd, timeout=60):
    box = tmp_path / "box"
    (box / "bin").mkdir(parents=True, exist_ok=True)
    (tmp_path / "home" / ".cache" / "mentat").mkdir(parents=True, exist_ok=True)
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
    r = _run(tmp_path, {"GPU_STOP_FREE_GB": "0", "MENTAT_ENGINE": ""}, "sh", "-c", "sleep 2; echo done $MENTAT_ENGINE; exit 7")
    assert (r.returncode, r.stdout.strip()) == (7, "done ollama")  # jobs keep Ollama unless they say otherwise
    assert not (tmp_path / "home/.cache/mentat/gpu-run.log").exists()


def test_job_is_stopped_and_models_unloaded_when_ram_runs_out(tmp_path):
    marker, freed = tmp_path / "finished", tmp_path / "freed"
    (tmp_path / "box").mkdir()  # stands in for gpuqueue.py: `--free` runs before the job, and again when RAM runs out
    (tmp_path / "box" / "gpu_queue.py").write_text(f"import sys\nopen({str(freed)!r}, 'a').write(sys.argv[1] + '\\n')\n")
    t = time.time()
    r = _run(tmp_path, {"GPU_STOP_FREE_GB": "99999"}, "sh", "-c", f"sleep 40 & sleep 40; touch {marker}")
    assert r.returncode != 0 and time.time() - t < 30 and not marker.exists()
    log = tmp_path / "home/.cache/mentat/gpu-run.log"
    for _ in range(100):  # the watcher unloads the models after the job is gone
        if freed.exists() and freed.read_text().count("--free") == 2:
            break
        time.sleep(0.2)
    assert "gpu-run: stopped job" in log.read_text() and "RAM free" in r.stderr
    assert (tmp_path / "ollama.calls").read_text().split("\n")[:2] == ["ps", "stop gemma4:12b"]
    assert freed.read_text() == "--free\n--free\n"  # llama.cpp's models too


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


def test_llamacpps_models_leave_the_gpu_before_the_job(tmp_path):
    asked = []

    class Server(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _reply(self, body):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def do_GET(self):
            self._reply({"data": [{"id": "gemma4-12b", "status": {"value": "loaded"}}, {"id": "b", "status": {"value": "unloaded"}}]})

        def do_POST(self):
            asked.append((self.path, self.headers["Authorization"], self.rfile.read(int(self.headers["Content-Length"]))))
            self._reply({"success": True})

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    key = tmp_path / "home" / ".local/share/mentat/engine/key"
    key.parent.mkdir(parents=True)
    key.write_text("k\n")
    (tmp_path / "box").mkdir()
    shutil.copy(ROOT / "src/mentat/gpuqueue.py", tmp_path / "box" / "gpu_queue.py")
    try:
        r = _run(tmp_path, {"GPU_STOP_FREE_GB": "0", "MENTAT_LLAMACPP_API": f"http://127.0.0.1:{srv.server_port}"}, "echo", "a b")
    finally:
        srv.shutdown()
        srv.server_close()
    assert (r.returncode, r.stdout) == (0, "a b\n"), r.stderr
    assert asked == [("/models/unload?wait=1", "Bearer k", b'{"model": "gemma4-12b"}')]
