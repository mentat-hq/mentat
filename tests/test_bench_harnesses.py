"""The adapters that run other harnesses on the self-hosting tasks (bench/selfhost/harnesses.py)."""

import json
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bench" / "selfhost"))
import compare_harnesses  # noqa: E402
import harnesses  # noqa: E402


def test_patch_gives_every_harness_the_same_sampling():
    b = harnesses.patch({"temperature": 0, "top_p": None, "stream": True}, 42)
    assert (b["temperature"], b["top_p"], b["seed"], b["max_tokens"]) == (1.0, 0.95, 42, 8192)
    assert b["stream_options"]["include_usage"] is True
    assert harnesses.patch({"max_tokens": 100}, None)["max_tokens"] == 100


def test_sampling_matches_the_modelfile():
    text = (Path(__file__).parent.parent / "src/mentat/modelfiles/gemma4.Modelfile").read_text()
    for k, v in harnesses.SAMPLING.items():
        line = next(ln for ln in text.splitlines() if ln.startswith(f"PARAMETER {k} "))
        assert float(line.split()[-1]) == v


def test_tap_passes_a_stream_through_and_logs_it(tmp_path):
    chunks = [{"choices": [{"delta": {"tool_calls": [{"function": {"name": "bash", "arguments": "{}"}}]}}]},
              {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]},
              {"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 3}}]
    wire = b"".join(b"data: " + json.dumps(c).encode() + b"\n\n" for c in chunks) + b"data: [DONE]\n\n"
    seen = {}
    seeds = []

    class Fake(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            seen.update(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            seeds.append(seen["seed"])
            self.send_response(200)
            self.end_headers()
            self.wfile.write(wire)

    up = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=up.serve_forever, daemon=True).start()
    tap = harnesses.Tap(tmp_path / "calls.jsonl", 42, f"http://127.0.0.1:{up.server_address[1]}")
    try:
        req = urllib.request.Request(tap.url + "/chat/completions", json.dumps({"stream": True, "messages": []}).encode())
        for _ in range(2):
            assert urllib.request.urlopen(req, timeout=10).read() == wire
    finally:
        tap.close()
        up.shutdown()
        up.server_close()
    assert seeds == [420001, 420002]  # the same prompt never meets the same seed twice
    row = tap.calls[0]
    assert (row["prompt_tokens"], row["completion_tokens"], row["finish"], row["tool_calls"]) == (7, 3, "tool_calls", ["bash"])
    assert row["args"] == ["{}"] and row["asked"] == {"stream": True}
    assert (tmp_path / "first-request.json").exists()


def test_reading_each_harness_log(tmp_path):
    ev = [{"type": "tool_use", "part": {"tool": "shell", "state": {"status": "completed", "input": {"command": "ls"}}}},
          {"type": "tool_use", "part": {"tool": "edit", "state": {"status": "error", "error": {"message": "Invalid input"}}}},
          {"type": "text", "part": {"text": "Done."}}]
    r = harnesses.read_opencode([json.dumps(e) for e in ev] + ["not json"])
    assert (r["tool_calls"], r["invalid_tool_calls"], r["final"], r["failed"]) == (2, 1, "Done.", "")
    f = tmp_path / "t.json"
    f.write_text(json.dumps({"info": {"exit_status": "RepeatedFormatError"}, "messages": [
        {"role": "assistant", "content": "hm", "extra": {"actions": [{"command": "ls"}]}},
        {"role": "user", "extra": {"interrupt_type": "FormatError"}}]}))
    r = harnesses.read_mini(f)
    assert (r["tool_calls"], r["invalid_tool_calls"], r["failed"]) == (1, 1, "RepeatedFormatError")


def _arm(root, name, passes):
    for seed in ("42", "43"):
        d = root / f"{name}-s{seed}a-vast-4060ti" / f"s{seed}a"
        d.mkdir(parents=True)
        d.joinpath("summary.json").write_text(json.dumps({"results": [
            {"id": f"pr{i}", "pass": i in passes, "pass_on_disk": i in passes, "category": "pass" if i in passes else "wrong_fix",
             "wall_s": 60, "completion_tokens": 10} for i in range(6)]}))
    return compare_harnesses.load(str(root / f"{name}-s4*"))


def test_compare_needs_three_more_and_at_most_one_lost(tmp_path):
    c = compare_harnesses.compare({"mentat": _arm(tmp_path, "m", {0}), "a": _arm(tmp_path, "a", {0, 1, 2, 3}),
                                   "b": _arm(tmp_path, "b", {1, 2})})
    assert c["seeds"] == ["42", "43"] and len(c["tasks"]) == 6
    assert c["arms"]["a"]["verdict"] == "wins" and c["arms"]["b"]["verdict"] == "inconclusive"
    assert c["arms"]["a"]["tokens_per_pass"] == 15
    assert "| a | 4 | 4 |" in compare_harnesses.table(c)


def test_early_look_says_when_the_missing_runs_cant_change_the_verdict(tmp_path):
    m, a = _arm(tmp_path, "m", {0, 1, 2, 3}), _arm(tmp_path, "a", {0})
    open_ = [("pr1", "43"), ("pr1", "42")]
    for k in open_:
        del a[k]
    assert compare_harnesses.outcomes(m, a, open_) == {"loses": 1, "inconclusive": 3}
    ahead = _arm(tmp_path, "m2", {0, 1, 2, 3, 4})  # one task more to spare: no way to fall changes it now
    assert compare_harnesses.outcomes(ahead, a, open_) == {"loses": 4}


def test_a_dead_box_is_missing_not_failed(tmp_path):
    runs = {"mentat": _arm(tmp_path, "m", {0}), "a": _arm(tmp_path, "a", {0, 1, 2, 3})}
    for i in range(3):
        del runs["a"][(f"pr{i}", "43")]
    assert compare_harnesses.compare(runs)["arms"]["a"]["verdict"] == "none: tasks missing"
    assert not compare_harnesses.ran({"model_calls": 2, "model_errors": 2, "end": "crash"})
    assert not compare_harnesses.ran({"end": "crash", "traces": []})


def test_peek_flags_the_harness_checkout_only(tmp_path):
    for i, (args, hit) in enumerate([("cat /root/mentat/src/x.py", True), ("cd /tmp/mentat-bench-ab/pr1 && ls", False),
                                     ("grep -rn foo /", True), ("grep -rn foo src/", False)]):
        d = tmp_path / str(i)
        d.mkdir()
        (d / "calls.jsonl").write_text(json.dumps({"args": [json.dumps({"command": args})]}) + "\n")
        assert compare_harnesses.peeks(d) is hit, args


def test_closing_the_tap_ends_a_call_in_progress(tmp_path):
    import socket
    import time
    srv = socket.create_server(("127.0.0.1", 0))  # accepts and never answers
    tap = harnesses.Tap(tmp_path / "calls.jsonl", 1, f"http://127.0.0.1:{srv.getsockname()[1]}")
    req = urllib.request.Request(tap.url + "/chat/completions", b'{"messages": []}')

    def call():
        try:
            urllib.request.urlopen(req, timeout=20).read()
        except OSError:
            pass
    t = threading.Thread(target=call, daemon=True)
    t.start()
    for _ in range(100):
        if any(c.sock for c in tap.open):
            break
        time.sleep(0.05)
    assert tap.open
    tap.close()
    t.join(5)
    srv.close()
    assert not t.is_alive() and "error" in tap.calls[0]


def test_opencode_keeps_its_own_summary_settings_in_a_big_window(monkeypatch):
    monkeypatch.setattr(harnesses, "CTX", 65536)
    cfg = harnesses.opencode_config("m", "u")
    assert "compaction" not in cfg
    assert cfg["providers"]["ollama"]["models"]["m"]["limit"]["context"] == 65536
    monkeypatch.setattr(harnesses, "CTX", 32768)
    assert harnesses.opencode_config("m", "u")["compaction"] == {"buffer": 4915}


def test_opencode_shell_keeps_uvs_own_folders(tmp_path):
    env = harnesses.command("opencode", "x", "m", "u", "p", tmp_path, tmp_path)[1]
    assert env["UV_CACHE_DIR"] and env["UV_PYTHON_INSTALL_DIR"]
    assert not env["UV_PYTHON_INSTALL_DIR"].startswith(str(tmp_path))
