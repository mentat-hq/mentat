"""On a rented box: load a model in mentat's llama.cpp server and print its speed, like `ollama run --verbose` did.

    MENTAT_ENGINE=llamacpp uv run python bench/remote/engine_probe.py gemma4:12b
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request

from mentat import llamacpp


def probe(model: str, timeout: float = 600) -> str:
    body = {"model": model, "stream": False, "max_tokens": 600,
            "messages": [{"role": "user", "content": "Count from 1 to 200 separated by commas."}]}
    req = urllib.request.Request(llamacpp.api() + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers=llamacpp.headers())
    t0 = time.time()
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout) as resp:
        t = json.loads(resp.read()).get("timings") or {}
    draft = f", drafted {t['draft_n_accepted']}/{t['draft_n']} accepted" if t.get("draft_n") else ""
    # Counting is easy to guess ahead, and how much gets guessed differs from call to call. Rounds a second don't: on each of three
    # cards they stayed within 5% while tokens/s went from 58 to 73 (Dec 28 2026). So they say how fast the machine is.
    rounds = (t.get("predicted_n") or 0) - (t.get("draft_n_accepted") or 0)
    draft += f", pace {rounds / t['predicted_ms'] * 1000:.2f} rounds/s" if t.get("predicted_ms") and rounds > 0 else ""
    return (f"llama.cpp {model}: first call {time.time() - t0:.1f} s (load included), "
            f"prompt eval rate {float(t.get('prompt_per_second') or 0):.1f} tokens/s, "
            f"eval rate {float(t.get('predicted_per_second') or 0):.1f} tokens/s{draft}")


if __name__ == "__main__":
    print(probe(sys.argv[1]))
