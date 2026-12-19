"""SCHEMA_CALLS: a short, fresh context and JSON-schema tool calls for small workers (#479).

Off by default (MENTAT_SCHEMA_CALLS=1). Built for nemotron-3-nano:4b, whose worker runs broke from the first
call: tool calls landed inside the thinking block or came out as broken tool XML (76 of 94 failed runs in the
#366 role factorial), with the worker prompt already ~7.4k tokens. Three of Fable's ideas, combined:

  1. fresh short context per step: each request is rebuilt from scratch as a slim system prompt + the task +
     one line per earlier step + the last tool result in full, kept under about 4k tokens;
  2. calls locked to a JSON schema: Ollama's `format` is a union of {"tool": name, "args": {...}} objects, one
     per tool, so a malformed call or an invented tool name can't be sampled;
  3. thinking off.

Only the request changes. The agent's own message list, tools, checks and guards are untouched: the reply is
turned back into an ordinary tool call (or a final answer for "finish") before the loop sees it.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from . import ctxguard, llm, ollama

TOOLS = ("list_files", "search", "read_file", "replace_in_file", "write_file", "run_command")
FINISH = "finish"
MAX_RESULT_CHARS = 6000   # the last tool result, in full up to here (~1.7k tokens)
MAX_STEPS = 14            # one-line summaries of earlier steps kept
MAX_NOTE_CHARS = 1500     # each harness note newer than the last tool result (checks, reviewer, nudges)
MAX_CALL_CHARS = 1500     # the last call's own arguments, shown in full up to here (an edit to resend)
BAD = "invalid_reply"     # pseudo tool for a reply that isn't the schema's JSON (cut off at the length limit)
BAD_NOTE = ("error: [fix-arg] your reply was cut off or was not one JSON action. Send one action; for a big "
            "change use replace_in_file with a short old/new, one edit at a time.")
MAX_TASK_CHARS = 3000

SYSTEM = """You are mentat's worker: you change code in the project folder to do one task, then finish.
Reply with exactly one action as JSON: {"tool": NAME, "args": {...}}. One action per reply.

Tools (paths are relative to the project folder):
- list_files(path?): list files in a folder
- search(pattern, path?, glob?): regex search; returns file:line: text
- read_file(path, start?, end?): read numbered lines; read a window around a search hit, not whole big files
- replace_in_file(path, old, new): replace exact text that appears once; copy old from read_file without line numbers
- write_file(path, content): create a file or replace all of it
- run_command(command): run a shell command (tests, linters)
- finish(summary): the task is done; one or two sentences on what you changed

How to work: search for the task's key words, read a small window, make the edit, check it if a test exists,
then finish. Don't finish before you have made the change the task asks for.
Never repeat an action listed in "Steps so far": if a search found nothing, search the whole project
(path ".") with other words, or open a likely file from the project map."""

MAX_MAP_CHARS = 2400   # the project map: folders and their files, names only (~700 tokens)


def project_map(root: Path) -> str:
    """Folders and the files in them, from git (or a walk), cut to MAX_MAP_CHARS: a small worker can't guess
    where code lives (first CPU run: 9 searches of src/ for text in vscode-extension/)."""
    try:
        out = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True, timeout=10).stdout
        files = [ln for ln in out.splitlines() if ln]
    except (OSError, subprocess.SubprocessError):
        files = []
    if not files:
        files = [p.relative_to(root).as_posix() for p in sorted(root.rglob("*"))
                 if p.is_file() and not any(part.startswith(".") or part in ("node_modules", "__pycache__")
                                            for part in p.relative_to(root).parts)][:400]
    groups: dict[str, list[str]] = {}
    for f in files:
        d, _, name = f.rpartition("/")
        groups.setdefault(d or ".", []).append(name)
    lines = []
    def rank(d: str) -> tuple:   # code folders first, then tests/docs/tooling; hidden folders left out
        side = d.split("/")[0] in ("docs", "tests", "test", "bench", "scripts", "examples", "handoff.d")
        return (side, d.count("/"), d)
    for d in sorted((d for d in groups if not any(p.startswith(".") and p != "." for p in d.split("/"))), key=rank):
        names = groups[d]
        shown = ", ".join(names[:12]) + (f", +{len(names) - 12} more" if len(names) > 12 else "")
        lines.append(f"{d}/: {shown}")
    text = "\n".join(lines)
    return text if len(text) <= MAX_MAP_CHARS else text[:MAX_MAP_CHARS].rsplit("\n", 1)[0] + "\n[...]"


def _schema_for(tool: dict) -> dict:
    fn = tool["function"]
    params = fn.get("parameters") or {}
    props = {k: {"type": v.get("type", "string")} for k, v in (params.get("properties") or {}).items()}
    return {"type": "object",
            "properties": {"tool": {"const": fn["name"]},
                           "args": {"type": "object", "properties": props,
                                    "required": list(params.get("required") or []),
                                    "additionalProperties": False}},
            "required": ["tool", "args"], "additionalProperties": False}


def pick(tools: list[dict]) -> list[dict]:
    """The worker's tools that this mode offers, in TOOLS order (a plan-mode agent has no write tools)."""
    by_name = {t["function"]["name"]: t for t in tools if t.get("function")}
    return [by_name[n] for n in TOOLS if n in by_name]


def schema(tools: list[dict]) -> dict:
    finish = {"type": "function", "function": {"name": FINISH, "parameters": {
        "type": "object", "properties": {"summary": {"type": "string"}}, "required": ["summary"]}}}
    return {"anyOf": [_schema_for(t) for t in pick(tools) + [finish]]}


def _short(v: object, n: int = 60) -> str:
    s = str(v).replace("\n", "\\n")
    return s if len(s) <= n else s[:n] + "..."


def _call_line(name: str, args: dict) -> str:
    shown = ", ".join(f"{k}={_short(v, 30 if k in ('old', 'new', 'content') else 60)!r}" for k, v in args.items())
    return f"{name}({shown})"


def _result_line(text: str) -> str:
    lines = [ln for ln in str(text).splitlines() if ln.strip()]
    if not lines:
        return "(empty)"
    head = _short(lines[0].strip(), 110)
    return head + (f" (+{len(lines) - 1} more lines)" if len(lines) > 1 else "")


def _args(call: dict) -> tuple[str, dict]:
    fn = call.get("function") or {}
    args = fn.get("arguments") or {}
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except json.JSONDecodeError:
            args = {}
    return str(fn.get("name") or ""), args if isinstance(args, dict) else {}


def repeats(messages: list[dict], task_idx: int) -> int:
    """How many earlier steps sent exactly the same action as the newest one (0 = it was new)."""
    sent = [json.dumps(_args(c), sort_keys=True) for m in messages[task_idx + 1:] if m.get("role") == "assistant"
            for c in m.get("tool_calls") or []]
    return sent[:-1].count(sent[-1]) if sent else 0


def view(messages: list[dict], task_idx: int, root: Path | None = None) -> list[dict]:
    """The whole request, rebuilt from the agent's messages: system, then one user message."""
    task = str(messages[task_idx].get("content") or "") if 0 <= task_idx < len(messages) else ""
    steps: list[str] = []
    notes: list[str] = []   # harness notes since the last tool result only: older ones are stale
    last: tuple[str, dict, str] | None = None
    pending: list[tuple[str, dict]] = []
    for m in messages[task_idx + 1:]:
        role = m.get("role")
        if role == "assistant":
            pending = [_args(c) for c in m.get("tool_calls") or []]
            if not pending:   # an answer the loop didn't accept (done-gate, checks, reviewer)
                steps.append(f"{FINISH}(summary={_short(m.get('content') or '', 60)!r}) -> not accepted yet")
        elif role == "tool":
            name, args = pending.pop(0) if pending else (str(m.get("tool_name") or "?"), {})
            content = str(m.get("content") or "")
            steps.append(f"{_call_line(name, args)} -> {_result_line(content)}")
            last, notes = (name, args, content), []
        elif role == "user":
            text = str(m.get("content") or "").strip()
            if text:
                notes.append(text if len(text) <= MAX_NOTE_CHARS else text[:MAX_NOTE_CHARS] + "\n[... cut]")
    if len(task) > MAX_TASK_CHARS:
        task = task[:MAX_TASK_CHARS] + "\n[...]"
    parts = [f"Task:\n{task}"]
    pmap = project_map(root) if root is not None else ""
    if pmap:
        parts.insert(0, f"Project map (folder/: files):\n{pmap}")
    if steps:
        kept = steps[-MAX_STEPS:]
        first = len(steps) - len(kept) + 1
        parts.append("Steps so far:\n" + "\n".join(f"{first + i}. {s}" for i, s in enumerate(kept)))
    if last:
        name, args, body = last
        call = json.dumps({"tool": name, "args": args}, ensure_ascii=False)
        if len(call) > MAX_CALL_CHARS:
            call = _call_line(name, args)
        if len(body) > MAX_RESULT_CHARS:
            body = body[:MAX_RESULT_CHARS] + "\n[... cut]"
        parts.append(f"Last action: {call}\nIts result:\n{body}")
    if notes:
        parts.append("Notes from mentat since then:\n" + "\n\n".join(notes))
    again = repeats(messages, task_idx)
    if last and again:   # the first CPU runs sent the same search 5-9 times in a row
        parts.append(f"You have now sent that exact action {again + 1} times. It will give the same result. "
                     "Send a different action: other words, the whole project, or read a file from the map.")
    parts.append("Reply with the next action as JSON." if steps else "Reply with the first action as JSON.")
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "\n\n".join(parts)}]


def reply(content: str) -> tuple[list[dict], str]:
    """(tool calls, answer text) from a schema reply. "finish" is the final answer; text that isn't the JSON
    the schema asks for (cut off at the length limit) becomes a BAD pseudo call, so the run tells the worker
    instead of taking broken JSON as its answer."""
    try:
        data = json.loads(content)
    except (json.JSONDecodeError, TypeError):
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("tool"), str):
        return [{"function": {"name": BAD, "arguments": {}}}], ""
    args = data.get("args") if isinstance(data.get("args"), dict) else {}
    if isinstance(args.get("path"), str):   # factorial logs: ' \nvscode-extension/x.js ' broke 4 edits
        args["path"] = args["path"].strip()
    if data["tool"] == FINISH:
        return [], str(args.get("summary") or "Done.")
    return [{"function": {"name": data["tool"], "arguments": args}}], ""


def request(messages: list[dict], task_idx: int, tools: list[dict], root: Path | None = None) -> dict:
    """The fields that replace messages/tools in the worker's request body."""
    return {"messages": view(messages, task_idx, root), "format": schema(tools), "think": False}


REPEAT_TEMPERATURE = 1.0   # after a repeated action: the view barely changed, so sample wider than usual


def options(messages: list[dict], task_idx: int) -> dict:
    """Extra Ollama options for this step."""
    return {"temperature": REPEAT_TEMPERATURE} if repeats(messages, task_idx) else {}


def on() -> bool:
    return os.environ.get("MENTAT_SCHEMA_CALLS", "").strip().lower() in ("1", "on", "true", "yes")


def build(agent, tools: list[dict], extra_opts: dict, extra_body: dict) -> tuple[bytes, int, int]:
    """(request body, chars sent, token estimate) for one worker step. The size bookkeeping is the short view's,
    not the agent's whole history, so context calibration stays right."""
    req = request(agent.messages, agent._task_idx, tools, agent.ws.root)
    msgs = req.pop("messages")
    sent_chars = agent._sent_chars = ctxguard.prompt_chars(msgs, None)
    sent_est = ctxguard.estimate(msgs, None, agent.ctx_cal)
    opts = {**ollama.chat_options(agent.context), **extra_opts, **options(agent.messages, agent._task_idx)}
    body = llm.body(agent.model, msgs, agent.context, stream=True, options=opts, **{**extra_body, **req})
    return json.dumps(body).encode(), sent_chars, sent_est


def after(ui, content: str, done_reason: str) -> tuple[list[dict], str]:
    """(calls, answer) from a finished schema reply; the JSON itself was not shown while it streamed."""
    calls, text = reply(content)
    if text:
        ui.say(text + "\n")
    elif calls and calls[0]["function"]["name"] == BAD:
        ui.info(f"(the reply was not one JSON action; done_reason={done_reason or '?'})")
    return calls, text
