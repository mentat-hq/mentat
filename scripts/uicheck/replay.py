"""Convert a saved mentat session JSON into a deterministic uicheck recipe.

Usage:
  python3 scripts/uicheck/replay.py SESSION.json -o scripts/uicheck/recipes/replayed.json [--name my-bug]

Reads a session file (list of {role, content} messages, or {"messages": [...]}) and emits a uicheck
recipe whose fake_ollama script replays each assistant reply for the corresponding user prompt.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def session_to_recipe(messages: list[dict], name: str = "replayed-session", max_turns: int = 12) -> dict:
    turns: list[dict] = []
    steps: list[dict] = []
    idx = 0
    while idx < len(messages) and len(turns) < max_turns:
        msg = messages[idx]
        if msg.get("role") != "user":
            idx += 1
            continue
        user_text = str(msg.get("content", "")).strip()
        if not user_text or user_text.startswith("(Automatic note from mentat") or user_text.startswith("Summary of earlier work:"):
            idx += 1
            continue
        reply_parts: list[str] = []
        j = idx + 1
        while j < len(messages) and messages[j].get("role") != "user":
            if messages[j].get("role") == "assistant":
                c = str(messages[j].get("content", "")).strip()
                if c and c != "Understood. Ready to continue.":
                    reply_parts.append(c)
            j += 1
        reply = "\n\n".join(reply_parts).strip() or "OK."
        marker = re.escape(user_text[:40])
        turns.append({"when": marker, "steps": [{"say": reply[:600], "ms": 10}]})
        steps.append({"send": user_text[:300]})
        steps.append({"wait": "!s.busy", "timeout": 15000})
        idx = j

    steps.append({"assert": "s.live === '' && !s.stall", "msg": "live line or stall bar stuck after replay"})
    steps.append({"assert": "s.scroll.away <= 2", "msg": "replayed chat did not stay at bottom"})
    steps.append({"shot": "end"})
    return {
        "name": name,
        "about": f"Replayed from saved session ({len(turns)} turns)",
        "model": {"model": "fake:1b", "turns": turns, "default": "OK."},
        "steps": steps,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("session", help="Path to a saved session JSON file")
    ap.add_argument("-o", "--out", required=True, help="Output recipe JSON path")
    ap.add_argument("--name", default="", help="Recipe name (defaults to output stem)")
    ap.add_argument("--max-turns", type=int, default=12)
    a = ap.parse_args()
    raw = json.loads(Path(a.session).read_text())
    msgs = raw.get("messages", []) if isinstance(raw, dict) else raw
    name = a.name or Path(a.out).stem
    recipe = session_to_recipe(msgs, name=name, max_turns=a.max_turns)
    Path(a.out).write_text(json.dumps(recipe, indent=2) + "\n")
    print(f"Wrote {a.out} ({len(recipe['model']['turns'])} turns)")


if __name__ == "__main__":
    main()
