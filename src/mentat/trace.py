"""Trace metrics for every agent run (#384): numbers only, no prompts, file contents or command text.

One record per run of Agent._run (a direct chat turn or one orchestrator worker). The DOE rounds (#366), the
QLoRA data work and the model scout all read these records, so the shape is frozen and versioned: FIELDS below
is schema version VERSION, docs/trace-schema.md explains each field, and tests/test_trace.py fails if the two
drift. Change the shape only by bumping VERSION and saying what changed in the doc.

Where a record goes:
  - a {"type": "trace", ...} event on the JSON channel (bench/selfhost/run.py keeps it in summary.json),
  - one line in ~/.local/share/mentat/traces/YYYY-MM-DD.jsonl, unless the chat is incognito or MENTAT_TRACE=0.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from collections import Counter
from pathlib import Path

from . import churn

SCHEMA = "mentat.trace"
VERSION = 2   # 2: + reviews, role "review" (#296)
FIELDS = ("schema", "version", "run_id", "parent_id", "source", "mentat", "model", "context", "role", "started",
          "wall_s", "end", "turns", "prompt_chars", "prompt_tokens", "prompt_eval_ms", "eval_tokens", "eval_ms",
          "done_reasons", "compactions", "trims", "tool_calls", "tools", "guarded_calls", "repeated_searches",
          "edits", "edit_failures", "edits_declined", "files_edited", "guards", "switches", "reviews")
ENDS = ("done", "unfinished", "max_turns", "loop_stop", "search_stop", "cancelled", "error")


def traces_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "mentat" / "traces"


def _version() -> str:
    try:
        from . import __version__
        return str(__version__)
    except ImportError:
        return ""


def end_of(result: str) -> str:
    """How a run ended, from the text _run returned (the stop messages are fixed strings)."""
    text = str(result or "")
    if text.startswith(("NOT finished", "Plan check: not changed yet")):
        return "unfinished"
    if text.startswith("Stopped after "):
        return "max_turns"
    if text.startswith("Stopped: mentat ran "):
        return "search_stop"
    if text.startswith("Stopped:"):
        return "loop_stop"
    return "done"


class Trace:
    """Collects one run's numbers. Every method is cheap and never raises into the agent loop."""

    def __init__(self, model: str, role: str, switches: dict[str, bool] | None = None, context: int = 0,
                 parent_id: str = "") -> None:
        self.model, self.role, self.context, self.parent_id = model, role, int(context or 0), parent_id
        self.run_id = uuid.uuid4().hex[:16]
        self.source = os.environ.get("MENTAT_TRACE_SOURCE", "").strip() or "use"
        self.switches = dict(sorted((switches or {}).items()))
        self.started = round(time.time(), 1)
        self._t0 = time.monotonic()
        self.prompt_chars: list[int] = []
        self.prompt_tokens: list[int] = []
        self.prompt_eval_ms: list[int] = []
        self.eval_tokens: list[int] = []
        self.eval_ms: list[int] = []
        self.done_reasons: list[str] = []
        self.compactions: list[int] = []
        self.trims = 0
        self.tools: Counter = Counter()
        self.guarded = 0
        self.searches: Counter = Counter()
        self.edits = self.edit_failures = self.edits_declined = 0
        self.files: set[str] = set()
        self.guards: Counter = Counter()
        self.reviews: list[dict] = []   # reviewer.Review.record() for each review in the run
        self.record: dict | None = None

    def model_call(self, done_chunk: dict, prompt_chars: int = 0) -> None:
        """One finished model reply: Ollama's last stream chunk carries the counts and durations (ns)."""
        try:
            self.prompt_chars.append(int(prompt_chars or 0))
            self.prompt_tokens.append(int(done_chunk.get("prompt_eval_count") or 0))
            self.prompt_eval_ms.append(int(done_chunk.get("prompt_eval_duration") or 0) // 1_000_000)
            self.eval_tokens.append(int(done_chunk.get("eval_count") or 0))
            self.eval_ms.append(int(done_chunk.get("eval_duration") or 0) // 1_000_000)
            self.done_reasons.append(str(done_chunk.get("done_reason") or ""))
        except (TypeError, ValueError):
            pass

    def compaction(self) -> None:
        """The next turn is a compaction summary (its index in the per-turn lists)."""
        self.compactions.append(len(self.eval_tokens))

    def tool(self, name: str, args: dict, entry: dict | None, ran: bool = True) -> None:
        """One tool call. `entry` is agent.action_entry's line for it; `ran` is False when a guard answered."""
        if not ran:
            self.guarded += 1
            return
        self.tools[name] += 1
        args = args if isinstance(args, dict) else {}
        key = churn.search_key(name, args)
        if key and key != "?":
            self.searches[key] += 1
        if entry and entry.get("kind") == "edit":
            status = entry.get("status")
            if status == "ok":
                self.edits += 1
                self.files.add(str(entry.get("what") or ""))
            elif status == "declined":
                self.edits_declined += 1
            else:
                self.edit_failures += 1

    def guard(self, name: str) -> None:
        """A harness guard spoke (a nudge, a refusal, a stop). Names are listed in docs/trace-schema.md."""
        self.guards[name] += 1

    def to_dict(self) -> dict:
        d = {
            "schema": SCHEMA, "version": VERSION, "mentat": _version(), "model": self.model, "role": self.role,
            "run_id": self.run_id, "parent_id": self.parent_id, "source": self.source, "context": self.context,
            "started": self.started, "wall_s": round(time.monotonic() - self._t0, 1), "end": "",
            "turns": len(self.eval_tokens), "prompt_chars": list(self.prompt_chars),
            "prompt_tokens": list(self.prompt_tokens), "prompt_eval_ms": list(self.prompt_eval_ms),
            "eval_tokens": list(self.eval_tokens), "eval_ms": list(self.eval_ms),
            "done_reasons": list(self.done_reasons), "compactions": list(self.compactions), "trims": self.trims,
            "tool_calls": sum(self.tools.values()) + self.guarded, "tools": dict(sorted(self.tools.items())),
            "guarded_calls": self.guarded,
            "repeated_searches": sum(n - 1 for n in self.searches.values() if n > 1),
            "edits": self.edits, "edit_failures": self.edit_failures, "edits_declined": self.edits_declined,
            "files_edited": len(self.files - {""}),
            "guards": dict(sorted(self.guards.items())), "switches": dict(self.switches),
            "reviews": [dict(r) for r in self.reviews],
        }
        return {k: d[k] for k in FIELDS}

    def finish(self, end: str) -> dict:
        """Close the record once; later calls return the same record."""
        if self.record is None:
            self.record = self.to_dict()
            self.record["end"] = end if end in ENDS else "error"
        return self.record


def save(record: dict, incognito: bool = False) -> Path | None:
    """Append one record to today's file. Never raises: a full disk must not break a run."""
    if incognito or os.environ.get("MENTAT_TRACE", "").strip().lower() in ("0", "off", "false", "no"):
        return None
    try:
        d = traces_dir()
        d.mkdir(parents=True, exist_ok=True)
        p = d / f"{time.strftime('%Y-%m-%d')}.jsonl"
        with p.open("a") as f:
            f.write(json.dumps(record, separators=(",", ":")) + "\n")
        return p
    except OSError:
        return None
