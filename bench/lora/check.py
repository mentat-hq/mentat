"""Check a merged LoRA model against its base in Ollama: the adapter must change answers and keep tool calls.

usage: check.py BASE_MODEL ADAPTED_MODEL [--prompts FILE] [--out FILE]
Passes when answers differ on at least half the prompts, the adapted model makes a well-formed read_file call on
at least --min-tools of 8 prompts (temperature 0, fixed seed), and, with --expect, its answers match that regex
more often than the base's. "Answers differ" only shows the merged weights are in use, not that they are right:
merge.py --selftest checks the maths.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request

HOST = os.environ.get("OLLAMA_HOST", "127.0.0.1:11434")
TOOL = [{"type": "function", "function": {
    "name": "read_file", "description": "Read a file in the repo",
    "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}}]
FILES = ["src/main.py", "README.md", "pyproject.toml", "setup.cfg", "docs/index.md", "tests/test_app.py", "Makefile",
         "LICENSE"]
PROMPTS = ["Table employees(id, name, dept, salary). List the names of employees in sales earning over 50000.",
           "How many orders were placed in 2024? Table orders(id, customer_id, placed_at, total).",
           "Write a haiku about autumn.", "What is the capital of France?"]


def chat(model: str, msgs: list, tools: list | None = None) -> dict:
    body = {"model": model, "messages": msgs, "stream": False, "think": False,
            "options": {"temperature": 0, "seed": 1, "num_predict": 160}}
    if tools:
        body["tools"] = tools
    req = urllib.request.Request(f"http://{HOST}/api/chat", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=900))["message"]


def tool_ok(msg: dict, path: str) -> bool:
    calls = msg.get("tool_calls") or []
    if not calls or calls[0]["function"]["name"] != "read_file":
        return False
    args = calls[0]["function"]["arguments"]
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return False
    return isinstance(args, dict) and args.get("path") == path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base")
    ap.add_argument("adapted")
    ap.add_argument("--prompts", help="JSON list of prompts (default: a small SQL + general set)")
    ap.add_argument("--out", help="write the full result here as JSON")
    ap.add_argument("--min-tools", type=int, default=6, help="well-formed tool calls the adapted model needs, of 8")
    ap.add_argument("--expect", help="regex the adapter should make more common (e.g. a junk adapter's marker)")
    a = ap.parse_args()
    prompts = json.load(open(a.prompts)) if a.prompts else PROMPTS
    res: dict = {"answers": [], "tools": {}}
    differ = 0
    for p in prompts:
        x, y = (chat(m, [{"role": "user", "content": p}])["content"] for m in (a.base, a.adapted))
        differ += x != y
        res["answers"].append({"prompt": p, a.base: x, a.adapted: y})
        print(json.dumps({"prompt": p, "base": x[:160], "adapted": y[:160]}), flush=True)
    for m in (a.base, a.adapted):
        res["tools"][m] = sum(tool_ok(chat(m, [{"role": "user", "content": f"Use the read_file tool to read {f}."}],
                                           TOOL), f) for f in FILES)
    res["differ"] = f"{differ}/{len(prompts)}"
    res["pass"] = differ * 2 >= len(prompts) and res["tools"][a.adapted] >= a.min_tools
    if a.expect:
        hits = {m: sum(bool(re.search(a.expect, x[m])) for x in res["answers"]) for m in (a.base, a.adapted)}
        res["expect"] = hits
        res["pass"] = res["pass"] and hits[a.adapted] > hits[a.base]
    print(json.dumps({"differ": res["differ"], "tool_calls_ok": {m: f"{n}/{len(FILES)}" for m, n in
                                                                 res["tools"].items()}, "pass": res["pass"]}))
    if a.out:
        json.dump(res, open(a.out, "w"), indent=1)
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
