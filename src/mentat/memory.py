"""Structured working memory for small-context models (switch: MENTAT_WORKING_MEMORY=1, default off).

Every tool result is distilled into a one-line fact when it arrives (no model call, just code). When the
context fills up, the run is rebuilt instead of trimmed: the stable prefix (system prompt, history, the
task) stays first so Ollama's prefix cache still hits, then one note with the goal, the current plan step
and the facts list, then the last few steps verbatim. The model keeps what it learned from old output
("agent.py 900-960: def remember_options:913") instead of seeing "(old output removed)" and re-reading.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from . import outline as outline_mod

MAX_FACTS = 60          # oldest facts drop first
FACT_CHARS = 220        # one fact is one line
TAIL_MESSAGES = 8       # messages kept verbatim after a rebuild
_EDIT_TOOLS = ("replace_in_file", "replace_lines", "write_file", "append_file")
_LOC_RX = re.compile(r"^([^\s:][^:]*):(\d+):")


def enabled() -> bool:
    return os.environ.get("MENTAT_WORKING_MEMORY", "").strip().lower() in ("1", "on", "true", "yes")


def _one_line(text: str, n: int = 100) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _symbols_in(root: Path, path: str, start: int, end: int) -> str:
    try:
        p = (root / path).resolve()
        text = p.read_text(errors="replace")
        syms, regions = outline_mod.symbols(p.name, text)
    except (OSError, ValueError, SyntaxError, RecursionError):
        return ""
    names = [f"{s.name}:{s.start}" for s in sorted(syms + regions, key=lambda s: s.start)
             if start <= s.start <= end and not s.note]
    if not names:
        return ""
    more = f" +{len(names) - 10} more" if len(names) > 10 else ""
    return "has " + ", ".join(names[:10]) + more


def distill(root: Path, name: str, args: dict, result: str) -> tuple[str, str] | None:
    """(key, fact) for one tool result. The key dedups: a newer fact about the same thing replaces the older."""
    result = str(result or "")
    first = _one_line(result.split("\n", 1)[0], 120)
    path = str(args.get("path") or "")
    if first.lower().startswith(("error", "not read", "not written", "not run", "already read")):
        return (f"err:{name}:{path or _one_line(args, 60)}", f"{name}({path or _one_line(args.get('command', ''), 60)}) failed: {first}")
    if name == "read_file":
        nums = [int(m.group(1)) for m in re.finditer(r"^\s*(\d+) ", result, re.M)]
        if not nums:
            return (f"read:{path}", f"read {path}: {first}")
        s, e = nums[0], nums[-1]
        what = _symbols_in(root, path, s, e)
        if not what:
            body = [ln.split(" ", 1)[-1].strip() for ln in result.splitlines()[:40]]
            what = "starts " + _one_line(next((b for b in body if b), ""), 80)
        return (f"read:{path}:{s}", f"read {path} lines {s}-{e}: {what}")
    if name == "search":
        pat = str(args.get("pattern") or "")
        if result.strip() in ("", "(no matches)"):
            return (f"search:{pat}:{path}", f"search {pat!r}{' in ' + path if path else ''}: no matches")
        locs = []
        for ln in result.splitlines():
            m = _LOC_RX.match(ln)
            if m:
                locs.append(f"{m.group(1)}:{m.group(2)}")
        return (f"search:{pat}:{path}", f"search {pat!r}: {len(locs)} hits: {', '.join(locs[:8])}"
                + (" …" if len(locs) > 8 else ""))
    if name == "outline":
        tops = [ln.strip() for ln in result.splitlines() if ln.strip() and not ln.startswith("    ")][1:9]
        return (f"outline:{path}", f"outlined {path}: {'; '.join(_one_line(t, 40) for t in tops)}")
    if name == "find_symbol":
        sym = args.get("symbol") or args.get("name")
        return (f"sym:{sym}", f"find_symbol {sym}: {_one_line(result, 200)}")
    if name == "list_files":
        return (f"ls:{path}", f"listed {path or '.'}: {len(result.splitlines())} entries")
    if name in _EDIT_TOOLS:
        return (f"edit:{path}:{len(result)}:{first}", f"edited {path}: {first}")
    if name == "run_command":
        cmd = _one_line(args.get("command", ""), 80)
        lines = [ln for ln in result.splitlines() if ln.strip()]
        last = _one_line(lines[-1], 100) if lines else "(no output)"
        return (f"cmd:{cmd}", f"ran `{cmd}`: {last}")
    if name == "checklist":
        return None
    return (f"{name}:{_one_line(args, 60)}", f"{name}: {first}")


class WorkingMemory:
    def __init__(self, root: Path):
        self.root = root
        self.facts: dict[str, str] = {}
        self.by_msg: dict[int, str] = {}  # id(tool message) -> its fact, for the plain trim fallback

    def add(self, name: str, args: dict, result: str) -> str | None:
        got = distill(self.root, name, args if isinstance(args, dict) else {}, result)
        if not got:
            return None
        key, fact = got
        fact = fact[:FACT_CHARS]
        if name in _EDIT_TOOLS and args.get("path"):
            # Line numbers from earlier reads of this file may have moved.
            stale = f"read {args['path']} lines"
            for k, v in list(self.facts.items()):
                if v.startswith(stale) and not v.endswith("(before an edit)"):
                    self.facts[k] = v + " (before an edit)"
        self.facts.pop(key, None)
        self.facts[key] = fact
        while len(self.facts) > MAX_FACTS:
            self.facts.pop(next(iter(self.facts)))
        return fact

    def fact_for(self, name: str, args: dict, result: str) -> str:
        got = distill(self.root, name, args if isinstance(args, dict) else {}, result)
        return got[1][:FACT_CHARS] if got else ""

    def note(self, task: str, plan_step: str = "", steps_done: str = "") -> str:
        out = ["(Working memory from mentat, not the person. Older tool output was folded into the facts below; "
               "trust them and don't re-read a range just to see it again. Read again only for the exact text "
               "you are about to edit.)",
               f"Goal: {_one_line(task, 600)}"]
        if plan_step:
            out.append(f"Plan: {plan_step}")
        if steps_done:
            out.append(f"Progress: {steps_done}")
        if self.facts:
            out.append("Facts so far (oldest first):")
            out += [f"- {f}" for f in self.facts.values()]
        return "\n".join(out)


def rebuild(messages: list[dict], task_index: int, note: str, tail: int = TAIL_MESSAGES) -> list[dict]:
    """[prefix up to and including the task] + [note] + [last `tail` messages, starting at an assistant turn].
    The prefix is untouched so the KV cache for it still hits."""
    prefix = messages[: task_index + 1]
    rest = messages[task_index + 1:]
    start = max(0, len(rest) - tail)
    while start < len(rest) and rest[start].get("role") != "assistant":
        start += 1
    if start >= len(rest):  # no assistant turn in the tail: keep nothing verbatim rather than an orphan tool reply
        kept = []
    else:
        kept = rest[start:]
    return prefix + [{"role": "user", "content": note}] + kept
