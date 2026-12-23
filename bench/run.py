"""Agent-style coding benchmark for local Ollama models.

Each model gets the tasks in bench/tasks.py, one at a time, in a fresh temporary folder, with the
kind of tools a coding agent gives a model: list, read, write and edit files, and run the tests. A task counts
as solved when the tests pass afterwards and the test files are untouched.

    uv run python bench/run.py gpt-oss:20b gemma4:12b --out bench/results.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from tasks import TASKS  # noqa: E402
from tasks_hard import HARD  # noqa: E402

os.environ.setdefault("MENTAT_ENGINE", "ollama")  # talks to Ollama itself; mentat's default engine turns to llama.cpp

API = "http://127.0.0.1:11434"
MAX_TURNS = 20
SYSTEM = ("You are a coding agent working in a small project (Python and/or JavaScript). Use the tools to look at files, "
          "edit them and run the tests. Keep going until the tests pass, then reply with a one-line "
          "summary and no tool call.")

TOOLS = [
    {"type": "function", "function": {"name": "list_files", "description": "List the files in the project.",
                                      "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "read_file", "description": "Read a file.",
                                      "parameters": {"type": "object", "properties": {"path": {"type": "string"}},
                                                     "required": ["path"]}}},
    {"type": "function", "function": {"name": "write_file", "description": "Create or overwrite a file with the given content.",
                                      "parameters": {"type": "object", "properties": {"path": {"type": "string"},
                                                                                      "content": {"type": "string"}},
                                                     "required": ["path", "content"]}}},
    {"type": "function", "function": {"name": "replace_in_file",
                                      "description": "Replace one exact occurrence of old text with new text in a file.",
                                      "parameters": {"type": "object", "properties": {"path": {"type": "string"},
                                                                                      "old": {"type": "string"},
                                                                                      "new": {"type": "string"}},
                                                     "required": ["path", "old", "new"]}}},
    {"type": "function", "function": {"name": "run_tests", "description": "Run the project's tests and return the output.",
                                      "parameters": {"type": "object", "properties": {}}}},
]


def chat(model: str, messages: list) -> dict:
    body = json.dumps({"model": model, "messages": messages, "tools": TOOLS, "stream": False,
                       "options": {"temperature": 0.2, "num_ctx": 32768}}).encode()
    req = urllib.request.Request(API + "/api/chat", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as resp:
        return json.loads(resp.read())


def is_test(name: str) -> bool:
    name = Path(name).name
    return name.startswith("test_") or name.endswith((".test.js", ".test.ts"))


def run_tests(folder: Path) -> tuple[bool, str]:
    """Python tests with unittest, JavaScript tests with node's built-in runner."""
    cmds = []
    if any(folder.glob("test_*.py")):
        cmds.append([sys.executable, "-I", "-m", "unittest", "-q"])
    if any(folder.glob("*.test.js")) or any(folder.glob("*.test.ts")):
        cmds.append(["node", "--test"])
    ok, out = True, ""
    for cmd in cmds:
        p = subprocess.run(cmd, cwd=folder, capture_output=True, text=True, timeout=60)
        ok = ok and p.returncode == 0
        out += p.stdout + p.stderr
    return ok, out[-3000:]


def inside(folder: Path, path: str) -> Path:
    target = (folder / path).resolve()
    if folder.resolve() not in target.parents and target != folder.resolve():
        raise ValueError("path outside the project")
    return target


def do_tool(folder: Path, name: str, args: dict) -> str:
    try:
        if name == "list_files":
            return "\n".join(sorted(str(p.relative_to(folder)) for p in folder.rglob("*")
                                    if p.is_file() and "__pycache__" not in p.parts))
        if name == "read_file":
            return inside(folder, args["path"]).read_text()
        if name == "write_file":
            target = inside(folder, args["path"])
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(args["content"])
            return "written"
        if name == "replace_in_file":
            f = inside(folder, args["path"])
            text = f.read_text()
            if text.count(args["old"]) != 1:
                return f"error: old text found {text.count(args['old'])} times, need exactly 1"
            f.write_text(text.replace(args["old"], args["new"]))
            return "replaced"
        if name == "run_tests":
            ok, out = run_tests(folder)
            return ("PASSED\n" if ok else "FAILED\n") + out
        return f"error: unknown tool {name}"
    except Exception as e:  # report to the model, like an agent would
        return f"error: {type(e).__name__}: {e}"


def run_task(model: str, task: dict) -> dict:
    with tempfile.TemporaryDirectory(prefix="bench-") as tmp:
        folder = Path(tmp)
        for name, text in task["files"].items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text)
        tests = {n: hashlib.sha256(t.encode()).hexdigest() for n, t in task["files"].items() if is_test(n)}
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": task["prompt"]}]
        calls = bad_calls = turns = 0
        gen_tokens, gen_secs, start = 0, 0.0, time.time()
        error = None
        try:
            for turns in range(1, MAX_TURNS + 1):
                out = chat(model, messages)
                gen_tokens += out.get("eval_count", 0)
                gen_secs += out.get("eval_duration", 0) / 1e9
                msg = out.get("message") or {}
                messages.append(msg)
                tool_calls = msg.get("tool_calls") or []
                if not tool_calls:
                    break
                for c in tool_calls:
                    fn = c.get("function") or {}
                    name, args = fn.get("name", ""), fn.get("arguments") or {}
                    calls += 1
                    if not isinstance(args, dict) or name not in {t["function"]["name"] for t in TOOLS}:
                        bad_calls += 1
                    result = do_tool(folder, name, args if isinstance(args, dict) else {})
                    if result.startswith("error: KeyError") or result.startswith("error: unknown tool"):
                        bad_calls += 1
                    messages.append({"role": "tool", "content": result, "tool_name": name})
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
        passed, _ = run_tests(folder)
        tampered = any(not (folder / n).exists() or
                       hashlib.sha256((folder / n).read_text().encode()).hexdigest() != h for n, h in tests.items())
        return {"task": task["id"], "solved": passed and not tampered, "tests_pass": passed,
                "tests_changed": tampered, "turns": turns, "tool_calls": calls, "bad_tool_calls": bad_calls,
                "seconds": round(time.time() - start, 1),
                "tokens_per_sec": round(gen_tokens / gen_secs, 1) if gen_secs else 0, "error": error}


def unload(model: str) -> None:
    body = json.dumps({"model": model, "keep_alive": 0}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(API + "/api/generate", data=body,
                                                      headers={"Content-Type": "application/json"}), timeout=60).read()
    except Exception:
        pass


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("models", nargs="+")
    ap.add_argument("--out", default="bench/results.json")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--set", choices=["basic", "hard", "all"], default="all")
    a = ap.parse_args()
    out = Path(a.out)
    results = json.loads(out.read_text()) if out.exists() else {}
    for model in a.models:
        rows = []
        for rep in range(a.repeats):
            for task in {"basic": TASKS, "hard": HARD, "all": TASKS + HARD}[a.set]:
                r = run_task(model, task)
                r["repeat"] = rep
                rows.append(r)
                print(f"{model:16} {r['task']:18} {'SOLVED' if r['solved'] else 'failed':7} "
                      f"turns={r['turns']:2} calls={r['tool_calls']:2} bad={r['bad_tool_calls']} "
                      f"{r['seconds']:6.1f}s {r['tokens_per_sec']:5.1f} tok/s"
                      + (f"  tests changed" if r["tests_changed"] else "") + (f"  {r['error']}" if r["error"] else ""),
                      flush=True)
        results[model] = rows
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(results, indent=1))
        unload(model)


if __name__ == "__main__":
    main()
