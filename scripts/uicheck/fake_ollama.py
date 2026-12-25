"""Scripted fake model server for deterministic UI tests. Stdlib only, listens on 127.0.0.1.

Usage: python3 fake_ollama.py SCRIPT.json [--port 11999] [--log requests.jsonl]
Point the agent at it with MENTAT_LLAMACPP_API=http://127.0.0.1:11999. It speaks llama-server's API, and still Ollama's
(MENTAT_ENGINE=ollama MENTAT_OLLAMA_API=...) until mentat drops that engine (#706).

SCRIPT.json:
{
  "model": "fake:1b",
  "turns": [
    {"when": "regex on the last user message (optional)",
     "steps": [{"think": "text", "ms": 40}, {"say": "Hello there", "ms": 30},
               {"pause": 3000}, {"hold": "name"}, {"tool": {"name": "run_command", "arguments": {"command": "echo hi"}}}]}
  ],
  "default": "OK."
}
Each chat request uses the first unused turn whose "when" matches the last user message (turns
without "when" match anything, in order). "after", a regex on the last tool result, has to match too. "think"/"say" text is streamed word by word, "ms" apart.
"hold" waits until POST /release/name (a recipe's {"release": "name"} step), so a slow machine can't race the reply;
after HOLD_MAX_S it goes on by itself. "cold": true reports the model as not loaded until it writes its first word. When no turn is left, the reply is "default". With --log, every request is appended there so a test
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
HOLD_MAX_S = 120
HOLDS: dict[str, threading.Event] = {}


def hold(name: str) -> threading.Event:
    with LOCK:
        return HOLDS.setdefault(name, threading.Event())


def wait(step: dict) -> None:
    if "pause" in step:
        time.sleep(step["pause"] / 1000)
    if "hold" in step:
        hold(step["hold"]).wait(HOLD_MAX_S)


def load(path: Path) -> dict:
    data = json.loads(path.read_text())
    for t in data.get("turns", []):
        t["used"] = False
    return data


def pick(script: dict, last_user: str, result: str = "") -> list:
    with LOCK:
        for t in script.get("turns", []):
            if t["used"]:
                continue
            when = t.get("when")
            if when and not re.search(when, last_user, re.I | re.S):
                continue
            if t.get("after") and not re.search(t["after"], result, re.S):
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
        if self.path.startswith("/models"):
            self._json({"data": [{"id": model, "status": {"value": "unloaded" if self.script.get("cold") else "loaded"}}]})
        elif self.path.startswith("/api/tags"):
            self._json({"models": [{"name": model, "model": model, "size": 1}]})
        elif self.path.startswith("/api/ps"):
            self._json({"models": [{"name": model, "model": model}]})
        else:
            self._json({"version": "0.0.0-fake"})

    def _steps(self, req: dict) -> list:
        said = next((m.get("content", "") for m in reversed(req.get("messages", [])) if m.get("role") == "user"), "")
        if isinstance(said, list):  # text and pictures
            said = " ".join(p.get("text", "") for p in said)
        result = next((str(m.get("content", "")) for m in reversed(req.get("messages", [])) if m.get("role") == "tool"), "")
        # a recipe's "when" is about the person's words, and mentat adds this under them while a worker runs
        return pick(self.script, str(said).split("\n\n(Live worker status")[0], result)

    def _openai(self, req: dict) -> None:
        """The reply as llama-server streams it: events, then the counts, then [DONE]."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

        def emit(obj) -> None:
            self.wfile.write(f"data: {obj if isinstance(obj, str) else json.dumps(obj)}\n\n".encode())
            self.wfile.flush()

        def delta(finish=None, **d) -> None:
            emit({"choices": [{"index": 0, "delta": d, "finish_reason": finish}]})

        tokens = calls = 0
        try:
            for s in self._steps(req):
                wait(s)
                if any(k in s for k in ("think", "say", "tool")):
                    self.script["cold"] = False
                for key, field in (("think", "reasoning_content"), ("say", "content")):
                    for w in words(s[key]) if key in s else ():
                        delta(**{field: w})
                        tokens += 1
                        time.sleep(s.get("ms", 25) / 1000)
                if "tool" in s:
                    args = s["tool"].get("arguments") or {}
                    delta(tool_calls=[{"index": calls, "id": f"call_{calls}", "type": "function", "function": {
                        "name": s["tool"]["name"], "arguments": json.dumps(args)}}])
                    calls += 1
            delta("tool_calls" if calls else "stop")
            emit({"choices": [], "usage": {"prompt_tokens": 500, "completion_tokens": tokens},
                  "timings": {"predicted_ms": max(tokens, 1) * 20}})
            emit("[DONE]")
        except (BrokenPipeError, ConnectionResetError):
            pass  # the agent hung up (Stop); that is expected

    def do_POST(self):
        if self.path.startswith("/release/"):
            hold(self.path.removeprefix("/release/")).set()
            return self._json({})
        n = int(self.headers.get("Content-Length", 0))
        req = json.loads(self.rfile.read(n) or b"{}")
        if self.log_path:
            with LOCK, self.log_path.open("a") as f:
                f.write(json.dumps({"path": self.path, "messages": req.get("messages", [])[-3:],
                                    "options": req.get("options") or
                                    {k: req[k] for k in ("temperature", "seed") if k in req}}) + "\n")
        if self.path.startswith("/v1/chat/completions"):
            return self._openai(req)
        if self.path.startswith("/api/show"):
            return self._json({"model_info": {"general.context_length": 32768}, "capabilities": ["completion", "tools"]})
        if not self.path.startswith("/api/chat"):
            return self._json({"response": "ok", "done": True})
        steps = self._steps(req)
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
                wait(s)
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
    print(f"fake model on 127.0.0.1:{a.port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
