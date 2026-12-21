"""The Ollama gate: model calls take turns behind the GPU lock, jobs already under the lock pass, others don't wait."""
import http.server
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src" / "mentat"


class _Slow(http.server.BaseHTTPRequestHandler):
    def do_POST(self):  # a model call that streams for 1 s
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        for i in range(4):
            self.wfile.write(json.dumps({"response": str(i)}).encode() + b"\n")
            self.wfile.flush()
            time.sleep(0.25)

    def do_GET(self):
        body = b'{"models":[]}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def _port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture
def gate(tmp_path):
    up = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Slow)
    threading.Thread(target=up.serve_forever, daemon=True).start()
    port = _port()
    env = {**os.environ, "MENTAT_GPU_LOCK": str(tmp_path / "gpu.lock"), "MENTAT_GPU_GATE_STATE": str(tmp_path / "gate.json")}
    (tmp_path / "gpu.lock").touch()
    proc = subprocess.Popen([sys.executable, str(SRC / "gpugate.py"), "--listen", f"127.0.0.1:{port}",
                             "--upstream", f"127.0.0.1:{up.server_address[1]}"], env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.1).close()
            break
        except OSError:
            time.sleep(0.1)
    yield port, tmp_path, env
    proc.kill()
    up.shutdown()


def _generate(port):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/generate", data=b'{"model":"m"}', method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode().count("response")


def test_model_calls_take_turns_and_stream_whole(gate):
    port, tmp, _ = gate
    done = []
    threads = [threading.Thread(target=lambda: done.append((_generate(port), time.time()))) for _ in range(2)]
    t0 = time.time()
    for t in threads:
        t.start()
        time.sleep(0.1)
    for t in threads:
        t.join()
    assert [n for n, _ in done] == [4, 4]  # every streamed line arrived
    assert max(t for _, t in done) - t0 >= 1.9  # the second waited for the first (1 s each)


def test_job_under_the_lock_passes_and_others_queue(gate):
    port, tmp, env = gate
    lock = env["MENTAT_GPU_LOCK"]
    # A job holds the lock and calls the gate itself: it must not wait for itself.
    code = (f"import urllib.request,time;t=time.time();urllib.request.urlopen(urllib.request.Request("
            f"'http://127.0.0.1:{port}/api/chat',data=b'{{}}',method='POST'),timeout=20).read();print(round(time.time()-t,1))")
    holder = subprocess.Popen(["flock", lock, "sh", "-c", f"{sys.executable} -c \"{code}\"; sleep 2"], stdout=subprocess.PIPE, text=True)
    time.sleep(0.3)
    # Someone else queues behind that job and shows up in the queue reader.
    other = threading.Thread(target=_generate, args=(port,))
    other.start()
    time.sleep(0.8)
    state = json.loads((tmp / "gate.json").read_text())
    assert len(state["waiting"]) == 1 and state["running"] is None
    q = subprocess.run([sys.executable, str(SRC / "gpuqueue.py"), "--json"], env=env, capture_output=True, text=True)
    assert any(w["on"] == "gate" for w in json.loads(q.stdout)["waiting"])
    out, _ = holder.communicate(timeout=10)
    assert float(out.strip()) < 2  # passed straight through
    other.join(timeout=10)
    assert not other.is_alive()


def test_other_calls_are_never_held(gate):
    port, tmp, env = gate
    holder = subprocess.Popen(["flock", env["MENTAT_GPU_LOCK"], "sleep", "3"])
    time.sleep(0.2)
    t = time.time()
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/tags", timeout=5) as r:
        assert b"models" in r.read()
    assert time.time() - t < 1
    holder.kill()


def test_refuses_non_loopback():
    out = subprocess.run([sys.executable, str(SRC / "gpugate.py"), "--listen", "0.0.0.0:11999"], capture_output=True, text=True)
    assert out.returncode != 0 and "local-only" in (out.stderr + out.stdout)


def test_caller_that_gives_up_leaves_the_queue(gate):
    port, tmp, env = gate
    holder = subprocess.Popen(["flock", env["MENTAT_GPU_LOCK"], "sleep", "4"])
    try:
        time.sleep(0.2)
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/generate", data=b"{}", method="POST")
        with pytest.raises(OSError):
            urllib.request.urlopen(req, timeout=1)
        deadline = time.monotonic() + 5.0
        waiting = None
        while time.monotonic() < deadline:
            waiting = json.loads((tmp / "gate.json").read_text())["waiting"]
            if waiting == []:
                break
            time.sleep(0.05)
        assert waiting == []
    finally:
        holder.kill()
        holder.wait(timeout=2)


def test_health_is_answered_by_the_gate_itself(gate):
    port, _, _ = gate
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/gate-health", timeout=3) as r:
        assert r.read() == b"ok"


def test_mentat_goes_direct_while_the_gate_is_down(monkeypatch, tmp_path):
    from mentat import ollama
    dropin = tmp_path / "zz-gpu-gate.conf"
    monkeypatch.setattr(ollama, "GATE_DROPIN", dropin)
    monkeypatch.setattr(ollama, "API", ollama.DEFAULT_API)
    monkeypatch.setattr(ollama, "_gate", {"checked": 0.0, "direct": False})
    up = {"http://127.0.0.1:11434": False, ollama.GATE_DIRECT: True}
    monkeypatch.setattr(ollama, "_port_open", lambda base, timeout=0.3: up[base])
    assert ollama.check_gate(every=0) == "" and ollama.API == ollama.DEFAULT_API  # gate mode not configured
    dropin.touch()
    assert "directly" in ollama.check_gate(every=0) and ollama.API == ollama.GATE_DIRECT
    assert ollama.check_gate(every=0) == ""  # one note, not one per call
    up["http://127.0.0.1:11434"] = True
    assert "back" in ollama.check_gate(every=0) and ollama.API == ollama.DEFAULT_API
