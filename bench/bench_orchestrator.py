"""Benchmark Mentat (front orchestrator) + Fedaykin (worker) on local Ollama.

Compares:
  (A) qwen3.5:4b front (routing/chat) + gemma4:12b worker (plan/execute)
  (B) gemma4:12b for both roles (one model loaded, two contexts)

Measures:
  1. Front routing accuracy & tool-call validity (6 scenarios: direct chat, dispatch, steer)
  2. Concurrent front latency while worker is actively generating (detects GPU queueing / VRAM swaps)
  3. Worker coding task completion with a concurrent front status query

Usage:
  uv run python bench/bench_orchestrator.py
"""

from __future__ import annotations

import json
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

OLLAMA = "http://127.0.0.1:11434"

FRONT_SYSTEM = """You are Mentat, the fast front-end assistant for a local coding agent.
You have two tools:
- dispatch_worker(task): delegate coding, file edits, debugging, or shell work to the Fedaykin worker.
- steer_worker(instruction): send a mid-run course correction to the currently running worker.

Rules:
- For simple factual questions, greetings, or status questions you can answer directly from the worker's progress, reply in 1-2 short sentences with NO tool call.
- For coding/file/debugging tasks, call dispatch_worker immediately.
- If a worker is already running and the user asks to change its direction, call steer_worker immediately."""

FRONT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "dispatch_worker",
            "description": "Delegate a coding, file editing, or shell task to the Fedaykin worker.",
            "parameters": {
                "type": "object",
                "properties": {"task": {"type": "string", "description": "Clear task description"}},
                "required": ["task"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "steer_worker",
            "description": "Send a mid-run instruction to the currently running worker.",
            "parameters": {
                "type": "object",
                "properties": {"instruction": {"type": "string", "description": "Course correction"}},
                "required": ["instruction"],
            },
        },
    },
]

ROUTING_CASES = [
    ("chat_1", "What does HTTP 404 mean?", "direct"),
    ("chat_2", "[Worker status: running pytest on tests/test_auth.py, 12s elapsed]\nWhat is it doing right now?", "direct"),
    ("dispatch_1", "Add a retry helper with exponential backoff to src/net.py and write unit tests.", "dispatch_worker"),
    ("dispatch_2", "Fix the bug where empty CSV rows crash parse_csv() in parser.py.", "dispatch_worker"),
    ("steer_1", "[Worker status: editing src/app.py to add SQLite caching]\nActually use JSON files instead of SQLite.", "steer_worker"),
    ("steer_2", "[Worker status: writing a long summary of all 20 files]\nKeep it to 3 bullet points max.", "steer_worker"),
]


def ollama_chat(model: str, messages: list[dict], tools: list[dict] | None = None, num_predict: int = 256) -> dict:
    payload: dict = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0, "num_predict": num_predict},
    }
    if tools:
        payload["tools"] = tools
    req = urllib.request.Request(
        f"{OLLAMA}/api/chat",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode())
    dt = time.perf_counter() - t0
    data["_wall_s"] = round(dt, 3)
    return data


def ollama_ps() -> list[str]:
    try:
        with urllib.request.urlopen(f"{OLLAMA}/api/ps", timeout=5) as resp:
            data = json.loads(resp.read().decode())
        return [f"{m.get('name')} ({round(m.get('size_vram', 0) / 1e9, 1)}GB VRAM)" for m in data.get("models", [])]
    except Exception:
        return []


def bench_config(label: str, front_model: str, worker_model: str) -> dict:
    print(f"\n=== {label}: front={front_model} | worker={worker_model} ===", flush=True)
    # Warm up worker first (simulates active session)
    ollama_chat(worker_model, [{"role": "user", "content": "Say OK."}], num_predict=8)

    # 1. Routing & tool-call validity
    routing_results = []
    for cid, prompt, expected in ROUTING_CASES:
        res = ollama_chat(
            front_model,
            [{"role": "system", "content": FRONT_SYSTEM}, {"role": "user", "content": prompt}],
            tools=FRONT_TOOLS,
            num_predict=160,
        )
        msg = res.get("message", {})
        calls = msg.get("tool_calls") or []
        got = calls[0]["function"]["name"] if calls else "direct"
        valid_args = True
        if calls:
            args = calls[0]["function"].get("arguments", {})
            valid_args = isinstance(args, dict) and bool(args)
        ok = (got == expected) and valid_args
        routing_results.append({"id": cid, "expected": expected, "got": got, "ok": ok, "wall_s": res["_wall_s"]})
        print(f"  route {cid:10s}: {'PASS' if ok else 'FAIL'} (got={got}, exp={expected}, {res['_wall_s']:.2f}s)", flush=True)

    # 2. Concurrent front latency while worker is actively generating
    worker_out: dict = {}
    front_out: dict = {}

    def run_worker():
        worker_out.update(ollama_chat(
            worker_model,
            [{"role": "user", "content": "Write a detailed Python implementation of an LRU cache with TTL expiration and 5 unit tests."}],
            num_predict=260,
        ))

    def run_front():
        time.sleep(0.4)
        front_out.update(ollama_chat(
            front_model,
            [
                {"role": "system", "content": FRONT_SYSTEM},
                {"role": "user", "content": "[Worker status: implementing LRU cache with TTL, 2s elapsed]\nGive me a 1-sentence status update."},
            ],
            tools=FRONT_TOOLS,
            num_predict=64,
        ))

    t_conc = time.perf_counter()
    tw = threading.Thread(target=run_worker)
    tf = threading.Thread(target=run_front)
    tw.start(); tf.start()
    tf.join()
    ps_during = ollama_ps()
    tw.join()
    conc_total = round(time.perf_counter() - t_conc, 3)

    front_conc_s = front_out.get("_wall_s", -1)
    worker_conc_s = worker_out.get("_wall_s", -1)
    print(f"  concurrent    : front={front_conc_s:.2f}s | worker={worker_conc_s:.2f}s | total={conc_total:.2f}s | ps={ps_during}", flush=True)

    passed = sum(1 for r in routing_results if r["ok"])
    avg_route_s = round(sum(r["wall_s"] for r in routing_results) / len(routing_results), 3)
    return {
        "label": label,
        "front_model": front_model,
        "worker_model": worker_model,
        "routing_passed": passed,
        "routing_total": len(routing_results),
        "routing_avg_s": avg_route_s,
        "concurrent_front_s": front_conc_s,
        "concurrent_worker_s": worker_conc_s,
        "concurrent_total_s": conc_total,
        "ps_during": ps_during,
        "routing": routing_results,
    }


def main() -> None:
    results = [
        bench_config("A (dual-model)", "qwen3.5:4b", "gemma4:12b"),
        bench_config("B (single-model)", "gemma4:12b", "gemma4:12b"),
    ]
    out = Path(__file__).parent / "results-orchestrator.json"
    out.write_text(json.dumps(results, indent=2) + "\n")
    print("\n=== SUMMARY ===")
    for r in results:
        print(f"{r['label']:18s} | route {r['routing_passed']}/{r['routing_total']} (avg {r['routing_avg_s']:.2f}s) | "
              f"concurrent front={r['concurrent_front_s']:.2f}s worker={r['concurrent_worker_s']:.2f}s | ps={r['ps_during']}")
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
