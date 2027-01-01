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

import contextlib
import json
import os
import time
import uuid
from collections import Counter
from pathlib import Path

from . import churn, ctxguard
from .toolfmt import _bad_tool_call

SCHEMA = "mentat.trace"
VERSION = 5   # 5: + via, chat, mode, commit, changed: how the run started (#1203)
FIELDS = ("schema", "version", "run_id", "parent_id", "source", "mentat", "model", "context", "role", "started",
          "wall_s", "end", "turns", "prompt_chars", "prompt_tokens", "prompt_eval_ms", "eval_tokens", "eval_ms",
          "done_reasons", "compactions", "trims", "tool_calls", "tools", "guarded_calls", "repeated_searches",
          "edits", "edit_failures", "edits_declined", "files_edited", "guards", "switches", "reviews",
          "task_id", "outcome", "error_class", "approvals", "removed_messages",
          "shortened_messages", "via", "chat", "mode", "commit", "changed")
via = ""   # how this mentat was started: "page", "json" or "terminal" (cli.py)
ENDS = ("done", "unfinished", "max_turns", "loop_stop", "search_stop", "still_stop", "cancelled", "error")
ERROR_CLASSES = ("", "ollama_http", "bad_tool_call", "tool_crash", "timeout", "context_overflow", "cancelled",
                 "unknown")
APPROVAL_KINDS = ("edit", "command", "outside_folder", "ssh")
APPROVAL_DECISIONS = ("once", "always", "deny")


def classify_error(exc: BaseException | None) -> str:
    """Short fixed error class name for a trace record (never stores message text)."""
    if exc is None:
        return ""
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    if "cancel" in name:
        return "cancelled"
    if "overflow" in name:
        return "context_overflow"
    if _bad_tool_call(exc):
        return "bad_tool_call"
    if isinstance(exc, TimeoutError) or "timeout" in name or name == "silent" or "timed out" in msg:
        return "timeout"
    if "http" in name or "url" in name or "connection" in name or "ollama" in msg or "http " in msg or isinstance(exc, OSError):
        return "ollama_http"
    return "unknown"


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
    if text.startswith(churn.STILL_LEAD):
        return "still_stop"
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
        self.removed_messages: list[int] = []   # conductor only: old messages left out of each call (#685)
        self.shortened_messages: list[int] = []   # and those cut short
        self.tools: Counter = Counter()
        self.guarded = 0
        self.searches: Counter = Counter()
        self.via, self.chat, self.mode, self.commit, self.changed = via, "", "", "", False
        self.edits = self.edit_failures = self.edits_declined = 0
        self.files: set[str] = set()
        self.guards: Counter = Counter()
        self.reviews: list[dict] = []   # always empty: the reviewer is gone, the schema keeps the field
        self.task_id = os.environ.get("MENTAT_TASK_ID", "").strip()[:80]
        self.outcome = ""
        self.error_class = ""
        self.approvals: list[dict] = []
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

    def conductor_call(self, reply: dict, full_chars: int) -> None:
        """One front-model reply. ctxguard.note_sent left what was really sent; `full_chars` is for a chat
        function that doesn't say (tests)."""
        sent = reply.get(ctxguard.SENT) or {}
        self.model_call(reply, prompt_chars=sent.get("chars", full_chars))
        self.removed_messages.append(int(sent.get("removed") or 0))
        self.shortened_messages.append(int(sent.get("shortened") or 0))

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

    def fail(self, error_class: str) -> None:
        """Record a short error class name (no exception text)."""
        self.error_class = error_class if error_class in ERROR_CLASSES else "unknown"

    def approval(self, kind: str, decision: str) -> None:
        """Record one approval prompt (kind + decision only, never paths or command text)."""
        if kind in APPROVAL_KINDS and decision in APPROVAL_DECISIONS:
            self.approvals.append({"kind": kind, "decision": decision})

    def begins(self, agent) -> None:
        """What a rerun needs to start the same way: the chat, the mode and the code. No paths, no text."""
        from . import modes
        with contextlib.suppress(Exception):   # a run doesn't end for its record
            self._begins(agent, modes)

    def _begins(self, agent, modes) -> None:
        record = getattr(agent, "trace_chat", None) or agent.chat_record.data
        self.chat, self.mode = str(record.get("id") or ""), modes.current(agent)
        code, head = agent.ws._git("rev-parse", "--verify", "--quiet", "HEAD")
        if code == 0:   # not in a folder of several projects, which is no repository
            self.commit, status = head, agent.ws._git("status", "--porcelain", "--untracked-files=no", "--ignore-submodules=dirty")
            self.changed = status[0] == 0 and bool(status[1])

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
            "task_id": self.task_id, "outcome": self.outcome, "error_class": self.error_class,
            "approvals": [dict(a) for a in self.approvals], "removed_messages": list(self.removed_messages),
            "shortened_messages": list(self.shortened_messages),
            "via": self.via, "chat": self.chat, "mode": self.mode, "commit": self.commit, "changed": self.changed,
        }
        return {k: d[k] for k in FIELDS}

    def finish(self, end: str, exc: BaseException | None = None) -> dict:
        """Close the record once; later calls return the same record."""
        if self.record is None:
            if exc is not None and not self.error_class:
                self.fail(classify_error(exc))
            self.record = self.to_dict()
            self.record["end"] = end if end in ENDS else "error"
            if self.record["end"] == "cancelled" and not self.record["error_class"]:
                self.record["error_class"] = "cancelled"
        return self.record


def bench_traces_dir() -> Path:
    env = os.environ.get("MENTAT_BENCH_TRACES", "").strip()
    if env:
        return Path(env)
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "mentat-bench" / "traces"


def save_bench(records: list[dict], task_id: str = "", outcome: str = "", folder: Path | None = None) -> Path | None:
    """Stamp task_id + outcome onto bench trace records and append them to the bench JSONL sink (#509)."""
    if not records:
        return None
    try:
        d = folder or bench_traces_dir()
        d.mkdir(mode=0o700, parents=True, exist_ok=True)
        p = d / f"{time.strftime('%Y-%m-%d')}.jsonl"
        with open(p, "a", opener=lambda name, flags: os.open(name, flags | os.O_NOFOLLOW, 0o600)) as f:
            with contextlib.suppress(OSError):  # an older one. The folder may be one that you share on purpose
                os.fchmod(f.fileno(), 0o600)
            for rec in records:
                row = dict(rec)
                if task_id:
                    row["task_id"] = task_id
                if outcome in ("pass", "fail"):
                    row["outcome"] = outcome
                f.write(json.dumps(row, separators=(",", ":")) + "\n")
        return p
    except OSError:
        return None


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
