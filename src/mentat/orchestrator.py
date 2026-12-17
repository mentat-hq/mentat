"""Single-model orchestrator + disposable worker coordinator for mentat.

Architecture (see ARCHITECTURE.md):
- orchestrator: small, persistent context (~1-2k tokens) that handles direct chat, status questions,
  routing, and mid-run steering. Has only 2 tools: dispatch_worker and steer_worker.
- worker: fresh, disposable Agent context spawned per subtask (depth = 1 flat; workers cannot spawn
  sub-workers). Always receives the user's original request verbatim alongside orchestrator notes.
- Same loaded model by default (front_model == worker_model) for zero VRAM swapping.
"""

from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from typing import Callable

from . import agent as agent_mod


def _default_chat(model: str, messages: list[dict], tools: list[dict] | None = None) -> dict:
    base = (os.environ.get("MENTAT_OLLAMA_API") or "http://127.0.0.1:11434").rstrip("/")
    payload: dict = {"model": model, "messages": messages, "stream": False}
    if tools:
        payload["tools"] = tools
    req = urllib.request.Request(
        f"{base}/api/chat",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.loads(resp.read().decode())

ORCHESTRATOR_SYSTEM = """You are mentat, the fast orchestrator for a local coding agent working in {root}.
You have two tools:
- dispatch_worker(notes): delegate coding, file edits, debugging, stats, or shell work to a disposable worker.
- steer_worker(instruction): send a mid-run course correction to a currently running worker.

Rules:
- For simple factual questions, greetings, or status questions you can answer directly from the worker's live status, reply concisely with NO tool call.
- For any coding, file editing, testing, or shell task, call dispatch_worker immediately. Pass short notes (target files, constraints); the user's exact original request is automatically included verbatim.
- If a worker is already running and the user asks to change its direction, call steer_worker immediately.
{repo_map}"""

ORCHESTRATOR_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "dispatch_worker",
            "description": "Delegate a coding, file editing, stats, or shell task to a disposable worker.",
            "parameters": {
                "type": "object",
                "properties": {
                    "notes": {"type": "string", "description": "Optional brief notes: target files, constraints, or plan"},
                },
                "required": ["notes"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "steer_worker",
            "description": "Send a mid-run course correction to the currently running worker.",
            "parameters": {
                "type": "object",
                "properties": {
                    "instruction": {"type": "string", "description": "Course correction for the running worker"},
                },
                "required": ["instruction"],
            },
        },
    },
]


class Orchestrator:
    """Persistent lightweight orchestrator that spawns disposable Agent workers (depth = 1)."""

    def __init__(
        self,
        root: Path,
        model: str,
        *,
        front_model: str | None = None,
        ui=None,
        plan_only: bool = False,
        profile: str = "coder",
        enable_mcp: bool = True,
        attribution: bool = True,
        worker_factory: Callable[..., agent_mod.Agent] | None = None,
        chat_fn: Callable | None = None,
    ):
        self.root = Path(root).resolve()
        self.worker_model = model
        self.front_model = front_model or model
        self.ui = ui or agent_mod.TerminalUI()
        self.plan_only = plan_only
        self.profile = profile
        self.enable_mcp = enable_mcp
        self.attribution = attribution
        self._worker_factory = worker_factory or agent_mod.Agent
        self._chat_fn = chat_fn or _default_chat
        self.active_worker: agent_mod.Agent | None = None
        self.worker_runs: int = 0
        self.was_cancelled: bool = False
        self.actions: list[dict] = []
        smap = agent_mod.repo_map(self.root)
        self.messages: list[dict] = [
            {"role": "system", "content": ORCHESTRATOR_SYSTEM.format(root=self.root, repo_map=smap)},
        ]

    def clear(self) -> None:
        self.messages = self.messages[:1]
        self.was_cancelled = False
        self.actions = []

    def load_history(self, visible: list[dict]) -> None:
        """Seed orchestrator memory from restored session messages so reloads keep context."""
        self.messages = self.messages[:1]
        for m in visible[-20:]:
            role = m.get("role")
            content = str(m.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                entry: dict = {"role": role, "content": content[:2000]}
                if role == "user" and isinstance(m.get("images"), list) and m["images"]:
                    entry["images"] = m["images"]
                self.messages.append(entry)

    def _spawn_worker(self) -> agent_mod.Agent:
        return self._worker_factory(
            self.root,
            self.worker_model,
            ui=self.ui,
            plan=self.plan_only,
            profile=self.profile,
            enable_mcp=self.enable_mcp,
            attribution=self.attribution,
        )

    @staticmethod
    def build_worker_brief(original_request: str, notes: str = "") -> str:
        """Always pass the user's original request verbatim so edge-case requirements are never lost."""
        notes = (notes or "").strip()
        if not notes or notes == original_request.strip():
            return original_request
        return f"Original request:\n{original_request}\n\nOrchestrator notes:\n{notes}"

    def run(self, user_text: str, images: list[str] | None = None) -> str:
        """Handle a user turn: reply directly, steer an active worker, or dispatch a disposable worker."""
        msg: dict = {"role": "user", "content": user_text}
        if images:
            msg["images"] = images
        self.messages.append(msg)

        resp = self._chat_fn(self.front_model, self.messages, ORCHESTRATOR_TOOLS)
        assistant_msg = resp.get("message", {}) if isinstance(resp, dict) else {}
        calls = assistant_msg.get("tool_calls") or []
        content = str(assistant_msg.get("content", "")).strip()

        self.was_cancelled = False
        self.actions = []
        if not calls:
            self.messages.append({"role": "assistant", "content": content})
            return content

        call = calls[0].get("function", {})
        name = call.get("name", "")
        args = call.get("arguments") or {}

        if name == "steer_worker" and self.active_worker is not None:
            instruction = str(args.get("instruction") or user_text).strip()
            self.active_worker.steer(instruction)
            reply = f"Steered active worker: {instruction}"
            self.messages.append({"role": "assistant", "content": reply})
            return reply

        # Default tool path: dispatch_worker (fresh disposable context)
        notes = str(args.get("notes") or "").strip()
        brief = self.build_worker_brief(user_text, notes)
        worker = self._spawn_worker()
        self.active_worker = worker
        self.worker_runs += 1
        try:
            summary = worker.run(brief, images=images)
            self.was_cancelled = bool(getattr(worker, "was_cancelled", False))
            self.actions = list(getattr(worker, "actions", []))
        finally:
            self.active_worker = None
            del worker  # disposable context

        self.messages.append({"role": "assistant", "content": summary})
        return summary
