"""2x2 Matrix Benchmark for Mentat (front orchestrator) x Fedaykin (disposable worker).

Tests all 4 combinations:
  1. qwen-qwen   : qwen3.5:4b front  + qwen3.5:4b worker
  2. qwen-gemma  : qwen3.5:4b front  + gemma4:12b worker
  3. gemma-qwen  : gemma4:12b front  + qwen3.5:4b worker
  4. gemma-gemma : gemma4:12b front  + gemma4:12b worker

Measures:
  - Front routing accuracy (6 cases: direct chat, status, dispatch, steer) + avg latency
  - Disposable worker pass rate on 3 hard multi-file tasks from bench/tasks_hard.py
  - Concurrent front latency + VRAM eviction behavior while worker is busy

Usage:
  uv run python bench/bench_orchestrator.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tasks_hard import HARD  # noqa: E402
from mentat import agent  # noqa: E402

os.environ.setdefault("MENTAT_ENGINE", "ollama")  # talks to Ollama itself; mentat's default engine turns to llama.cpp

OLLAMA = "http://127.0.0.1:11434"

FRONT_SYSTEM = """You are Mentat, the front-end orchestrator for a local coding agent.
You have two tools:
- dispatch_worker(task): delegate coding, file edits, debugging, or shell work to a disposable Fedaykin worker.
- steer_worker(instruction): send a mid-run course correction to the currently running worker.

Rules:
- For simple factual questions, greetings, or status questions you can answer directly from the worker's progress, reply in 1-2 short sentences with NO tool call.
- For coding/file/debugging tasks, call dispatch_worker immediately with a clear, self-contained task brief.
- If a worker is already running and the user asks to change its direction, call steer_worker immediately."""

FRONT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "dispatch_worker",
            "description": "Delegate a coding, file editing, or shell task to a disposable Fedaykin worker.",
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

# 3 hard multi-file coding tasks + 2 stats/math tasks to find where smaller models drop below 100%
STATS_MATH_TASKS = [
    {
        "id": "stats-spc-cpk",
        "prompt": (
            "Given measurements.csv (column 'value'), write spc.py with a function "
            "capability(path, lsl, usl) that returns a dict with keys 'mean', 'std' (sample std, ddof=1), "
            "'cp', and 'cpk' (each rounded to 4 decimals). "
            "Cp = (USL - LSL) / (6 * std); Cpk = min((USL - mean)/(3*std), (mean - LSL)/(3*std)). "
            "Make test_spc.py pass."
        ),
        "files": {
            "measurements.csv": "value\n10.1\n9.9\n10.2\n9.8\n10.0\n10.3\n9.7\n10.1\n10.0\n9.9\n",
            "test_spc.py": (
                "import unittest\nfrom spc import capability\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_cpk(self):\n"
                "        r = capability('measurements.csv', 9.5, 10.5)\n"
                "        self.assertAlmostEqual(r['mean'], 10.0, places=4)\n"
                "        self.assertAlmostEqual(r['std'], 0.1826, places=3)\n"
                "        self.assertAlmostEqual(r['cp'], 0.9129, places=3)\n"
                "        self.assertAlmostEqual(r['cpk'], 0.9129, places=3)\n"
            ),
        },
    },
    {
        "id": "math-bayes-and-roots",
        "prompt": (
            "Write math_solve.py with two functions:\n"
            "1. bayes_posterior(prior, sensitivity, false_positive_rate) -> float: P(disease | positive test).\n"
            "2. quadratic_roots(a, b, c) -> tuple[float, float]: real roots of a*x^2 + b*x + c = 0 sorted ascending "
            "(raise ValueError if discriminant < 0 or a == 0).\n"
            "Make test_math_solve.py pass."
        ),
        "files": {
            "test_math_solve.py": (
                "import unittest\nfrom math_solve import bayes_posterior, quadratic_roots\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_bayes(self):\n"
                "        # prior=0.01, sens=0.99, fpr=0.05 -> 0.0099 / (0.0099 + 0.0495) = 0.166666...\n"
                "        self.assertAlmostEqual(bayes_posterior(0.01, 0.99, 0.05), 1/6, places=5)\n"
                "    def test_roots(self):\n"
                "        r1, r2 = quadratic_roots(1, -5, 6)\n"
                "        self.assertAlmostEqual(r1, 2.0, places=5)\n"
                "        self.assertAlmostEqual(r2, 3.0, places=5)\n"
                "    def test_complex_raises(self):\n"
                "        with self.assertRaises(ValueError):\n"
                "            quadratic_roots(1, 0, 1)\n"
            ),
        },
    },
]

HARD_TASKS = HARD[:3] + STATS_MATH_TASKS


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
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.loads(resp.read().decode())
    data["_wall_s"] = round(time.perf_counter() - t0, 3)
    return data


def ollama_ps() -> list[str]:
    try:
        with urllib.request.urlopen(f"{OLLAMA}/api/ps", timeout=5) as resp:
            data = json.loads(resp.read().decode())
        return [f"{m.get('name')} ({round(m.get('size_vram', 0) / 1e9, 1)}GB VRAM)" for m in data.get("models", [])]
    except Exception:
        return []


def run_hard_task(front_model: str, worker_model: str, task: dict) -> dict:
    t0 = time.perf_counter()
    # Step 1: Front orchestrator dispatches the task to a disposable worker
    front_res = ollama_chat(
        front_model,
        [{"role": "system", "content": FRONT_SYSTEM}, {"role": "user", "content": task["prompt"]}],
        tools=FRONT_TOOLS,
        num_predict=256,
    )
    calls = front_res.get("message", {}).get("tool_calls") or []
    dispatched = bool(calls and calls[0]["function"]["name"] == "dispatch_worker")
    worker_brief = (calls[0]["function"].get("arguments", {}).get("task") if dispatched else "") or task["prompt"]

    # Step 2: Disposable worker executes in a fresh temp workspace
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        for rel, content in task["files"].items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)
        ui = agent.TerminalUI(allow=["python3", "pytest", "uv"], auto_edit=True)
        ui.approve_command = lambda *a, **kw: True
        ui.approve_edit = lambda *a, **kw: True
        ui.ask = lambda q: "Proceed autonomously; do not ask the user."
        agent.MAX_TURNS = 15
        w = agent.Agent(root, worker_model, ui=ui, enable_mcp=False, attribution=False)
        try:
            w.run(worker_brief)
        except Exception as e:
            return {"id": task["id"], "ok": False, "dispatched": dispatched, "wall_s": round(time.perf_counter() - t0, 2), "err": str(e)}
        test_cmd = task.get("check") or [sys.executable, "-m", "unittest", "discover", "-s", "."]
        if isinstance(test_cmd, str):
            proc = subprocess.run(test_cmd, shell=True, cwd=root, capture_output=True, text=True, timeout=30)
        else:
            proc = subprocess.run(test_cmd, cwd=root, capture_output=True, text=True, timeout=30)
        ok = proc.returncode == 0
        return {
            "id": task["id"],
            "ok": ok,
            "dispatched": dispatched,
            "wall_s": round(time.perf_counter() - t0, 2),
        }


def bench_combo(label: str, front_model: str, worker_model: str) -> dict:
    print(f"\n=== {label}: front={front_model} | worker={worker_model} ===", flush=True)
    ollama_chat(worker_model, [{"role": "user", "content": "Say OK."}], num_predict=8)

    # 1. Front routing
    routing_results = []
    for cid, prompt, expected in ROUTING_CASES:
        res = ollama_chat(
            front_model,
            [{"role": "system", "content": FRONT_SYSTEM}, {"role": "user", "content": prompt}],
            tools=FRONT_TOOLS,
            num_predict=160,
        )
        calls = res.get("message", {}).get("tool_calls") or []
        got = calls[0]["function"]["name"] if calls else "direct"
        valid_args = True if not calls else (isinstance(calls[0]["function"].get("arguments"), dict) and bool(calls[0]["function"]["arguments"]))
        ok = (got == expected) and valid_args
        routing_results.append({"id": cid, "expected": expected, "got": got, "ok": ok, "wall_s": res["_wall_s"]})

    r_pass = sum(1 for r in routing_results if r["ok"])
    r_avg = round(sum(r["wall_s"] for r in routing_results) / len(routing_results), 2)
    print(f"  routing       : {r_pass}/{len(routing_results)} (avg {r_avg:.2f}s)", flush=True)

    # 2. Concurrent front latency while worker is generating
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
    tw, tf = threading.Thread(target=run_worker), threading.Thread(target=run_front)
    tw.start(); tf.start()
    tf.join()
    ps_during = ollama_ps()
    tw.join()
    conc_total = round(time.perf_counter() - t_conc, 2)
    print(f"  concurrent    : front={front_out.get('_wall_s', -1):.2f}s | worker={worker_out.get('_wall_s', -1):.2f}s | total={conc_total:.2f}s | ps={ps_during}", flush=True)

    # 3. Hard multi-file disposable worker tasks
    task_results = []
    for t in HARD_TASKS:
        tr = run_hard_task(front_model, worker_model, t)
        task_results.append(tr)
        print(f"  hard {t['id']:26s}: {'PASS' if tr['ok'] else 'FAIL'} (dispatched={tr['dispatched']}, {tr['wall_s']:.1f}s)", flush=True)

    t_pass = sum(1 for x in task_results if x["ok"])
    t_avg = round(sum(x["wall_s"] for x in task_results) / len(task_results), 1)
    return {
        "label": label,
        "front_model": front_model,
        "worker_model": worker_model,
        "routing_passed": r_pass,
        "routing_total": len(routing_results),
        "routing_avg_s": r_avg,
        "concurrent_front_s": front_out.get("_wall_s", -1),
        "concurrent_worker_s": worker_out.get("_wall_s", -1),
        "concurrent_total_s": conc_total,
        "ps_during": ps_during,
        "hard_passed": t_pass,
        "hard_total": len(task_results),
        "hard_avg_s": t_avg,
        "tasks": task_results,
    }


def main() -> None:
    all_combos = [
        ("qwen-qwen", "qwen3.5:4b", "qwen3.5:4b"),
        ("qwen-gemma", "qwen3.5:4b", "gemma4:12b"),
        ("gemma-qwen", "gemma4:12b", "qwen3.5:4b"),
        ("gemma-gemma", "gemma4:12b", "gemma4:12b"),
        ("gemma26b-gemma26b", "gemma4:26b", "gemma4:26b"),
    ]
    only = set(sys.argv[1:])
    combos = [c for c in all_combos if not only or c[0] in only]
    results = [bench_combo(lbl, fm, wm) for lbl, fm, wm in combos]
    out = Path(__file__).parent / "results-orchestrator.json"
    out.write_text(json.dumps(results, indent=2) + "\n")
    print("\n=== 2x2 MATRIX SUMMARY ===")
    for r in results:
        print(f"{r['label']:12s} | route {r['routing_passed']}/{r['routing_total']} ({r['routing_avg_s']:.2f}s) | "
              f"hard {r['hard_passed']}/{r['hard_total']} ({r['hard_avg_s']:.1f}s) | "
              f"conc front={r['concurrent_front_s']:.2f}s worker={r['concurrent_worker_s']:.2f}s total={r['concurrent_total_s']:.2f}s")
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
