"""A stand-in for llama.cpp's server. A test writes a reply as mentat's own chunks; `event` turns one into the
server's event stream."""
from __future__ import annotations

import http.server
import json
import tempfile
import threading


KEY = "stand-in-key"


def event(chunk: dict) -> bytes:
    msg = chunk.get("message") or {}
    delta = {k: v for k, v in (("content", msg.get("content")), ("reasoning_content", msg.get("thinking"))) if v}
    if msg.get("tool_calls"):
        delta["tool_calls"] = [{"index": i, "id": f"c{i}", "type": "function", "function": {
            "name": c["function"]["name"], "arguments": json.dumps(c["function"].get("arguments") or {})}}
            for i, c in enumerate(msg["tool_calls"])]
    done = chunk.get("done")
    events: list[dict] = [{"choices": [{"index": 0, "delta": delta,
                                        "finish_reason": (chunk.get("done_reason") or "stop") if done else None}]}]
    if done:
        events.append({"choices": [], "usage": {"prompt_tokens": chunk.get("prompt_eval_count", 0),
                                                "completion_tokens": chunk.get("eval_count", 0)},
                       "timings": {"cache_n": 0, "prompt_ms": 5, "predicted_ms": 20 * chunk.get("eval_count", 0)}})
    return b"".join(b"data: " + json.dumps(e).encode() + b"\n\n" for e in events) + (b"data: [DONE]\n\n" if done else b"")


class Handler(http.server.BaseHTTPRequestHandler):
    """Answers /health and /models; a test adds do_POST."""
    loaded = True

    def do_GET(self):  # noqa: N802
        self.json({"status": "ok"} if self.path == "/health" else
                  {"data": [{"id": "m", "status": {"value": "loaded" if self.loaded else "unloaded"}}]})

    def body(self) -> dict:
        assert self.headers.get("Authorization") == f"Bearer {KEY}", "a chat without the server's key"
        return json.loads(self.rfile.read(int(self.headers["Content-Length"])))

    def json(self, data: dict, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def start(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()

    def chunk(self, chunk: dict) -> None:
        self.wfile.write(event(chunk))
        self.wfile.flush()

    def log_message(self, *a):
        pass


def serve(monkeypatch, handler: type[Handler]) -> http.server.ThreadingHTTPServer:
    """Start it and point mentat at it. The caller shuts it down."""
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    srv.key = tempfile.NamedTemporaryFile("w")  # deleted with the server
    srv.key.write(KEY)
    srv.key.flush()
    monkeypatch.setenv("MENTAT_LLAMACPP_KEY_FILE", srv.key.name)
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")
    monkeypatch.setenv("MENTAT_LLAMACPP_API", f"http://127.0.0.1:{srv.server_port}")
    return srv
