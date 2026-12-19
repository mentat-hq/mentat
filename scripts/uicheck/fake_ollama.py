"""Scripted fake Ollama for deterministic UI tests. Stdlib only, listens on 127.0.0.1.

Usage: python3 fake_ollama.py SCRIPT.json [--port 11999] [--log requests.jsonl]
Point the agent at it with MENTAT_OLLAMA_API=http://127.0.0.1:11999.

SCRIPT.json:
{
  "model": "fake:1b",
  "turns": [
    {"when": "regex on the last user message (optional)",
     "steps": [{"think": "text", "ms": 40}, {"say": "Hello there", "ms": 30},
               {"pause": 3000}, {"tool": {"name": "run_command", "arguments": {"command": "echo hi"}}}]}
  ],
  "default": "OK."
}
Each /api/chat request uses the first unused turn whose "when" matches the last user message (turns
without "when" match anything, in order). "think"/"say" text is streamed word by word, "ms" apart.
When no turn is left, the reply is "default". With --log, every request is appended there so a test
can check what the agent sent.
"""

from __future__ import annotations

import argparse
import http.server
import json
import re
import threading
import time
from pathlib import Path

LOCK = threading.Lock()


def load(path: Path) -> dict:
    data = json.loads(path.read_text())
    for t in data.get("turns", []):
        t["used"] = False
    return data


def pick(script: dict, last_user: str) -> list:
    with LOCK:
        for t in script.get("turns", []):
            if t["used"]:
                continue
            when = t.get("when")
            if when and not re.search(when, last_user, re.I | re.S):
                continue
            t["used"] = True
            return t.get("steps", [])
    return [{"say": script.get("default", "OK.")}]


def words(text: str) -> list[str]:
    return re.findall(r"\S+\s*|\s+", text) or [text]


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    script: dict = {}
    log_path: Path | None = None

    def log_message(self, *args):
        pass

    def _json(self, obj: dict) -> None:
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        model = self.script.get("model", "fake:1b")
        if self.path.startswith("/api/tags"):
            self._json({"models": [{"name": model, "model": model, "size": 1}]})
        elif self.path.startswith("/api/ps"):
            self._json({"models": [{"name": model, "model": model}]})
        else:
            self._json({"version": "0.0.0-fake"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        req = json.loads(self.rfile.read(n) or b"{}")
        if self.log_path:
            with LOCK, self.log_path.open("a") as f:
                f.write(json.dumps({"path": self.path, "messages": req.get("messages", [])[-3:],
                                    "options": req.get("options") or {}}) + "\n")
        if self.path.startswith("/api/show"):
            return self._json({"model_info": {"general.context_length": 32768}, "capabilities": ["completion", "tools"]})
        if not self.path.startswith("/api/chat"):
            return self._json({"response": "ok", "done": True})
        msgs = req.get("messages", [])
        last_user = next((str(m.get("content", "")) for m in reversed(msgs) if m.get("role") == "user"), "")
        steps = pick(self.script, last_user)
        model = req.get("model", self.script.get("model", "fake:1b"))
        if req.get("stream") is False:
            text = "".join(s.get("say", "") for s in steps)
            calls = [{"function": s["tool"]} for s in steps if "tool" in s]
            return self._json({"model": model, "message": {"role": "assistant", "content": text, "tool_calls": calls}, "done": True})
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Connection", "close")
        self.end_headers()

        def emit(msg: dict, done: bool = False, **extra) -> None:
            line = {"model": model, "message": {"role": "assistant", "content": "", **msg}, "done": done, **extra}
            self.wfile.write((json.dumps(line) + "\n").encode())
            self.wfile.flush()

        tokens = 0
        try:
            for s in steps:
                ms = s.get("ms", 25) / 1000
                if "pause" in s:
                    time.sleep(s["pause"] / 1000)
                for key, field in (("think", "thinking"), ("say", "content")):
                    if key in s:
                        for w in words(s[key]):
                            emit({field: w})
                            tokens += 1
                            time.sleep(ms)
                if "tool" in s:
                    emit({"tool_calls": [{"function": s["tool"]}]})
            emit({}, True, prompt_eval_count=500, eval_count=tokens, eval_duration=max(tokens, 1) * 20_000_000)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the agent hung up (Stop); that is expected
        self.close_connection = True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("script")
    ap.add_argument("--port", type=int, default=11999)
    ap.add_argument("--log", default="")
    a = ap.parse_args()
    Handler.script = load(Path(a.script))
    Handler.log_path = Path(a.log) if a.log else None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"fake ollama on 127.0.0.1:{a.port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
