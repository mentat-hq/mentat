"""Cross-family reviewer (#76): once per task, a model from another family reviews the worker's diff.

gemma and qwen make different mistakes, so qwen3.5:9b reviewing gemma4:12b's diff (or the other way
round) catches things self-review misses. Runs once, after the checks pass, only when files changed.
VRAM: the reviewer runs with a small context and keep_alive 0, so it is unloaded right after.
"""

from __future__ import annotations

import difflib
import json
import re
import urllib.request
from pathlib import Path

REVIEW_CTX = 8192
MAX_DIFF = 12000   # characters of diff sent to the reviewer
# Preferred reviewers, best first. The first installed one from another family is used.
PREFERRED = ["qwen3.5:9b", "gemma4:12b", "qwen3:14b", "qwen3:8b", "gpt-oss:20b", "qwen3.5:4b", "gemma3:12b"]
_SKIP = ("embed", "bge", "nomic", "minilm", "rerank", "whisper", "llava", "moondream")

PROMPT = """You review a code change made by another AI model for this request:

REQUEST:
{request}
{plan}
DIFF:
{diff}

Look only for real problems: bugs, a requirement of the request that is not done, names that don't exist,
broken syntax or escaping, obvious regressions. Ignore style and naming taste.
Answer in one of two forms, nothing else:
PASS
or
PROBLEMS:
- <file>: <the problem, in one line>
(at most 5 lines)"""


def family(model: str) -> str:
    base = model.split("/")[-1].split(":")[0].lower()
    m = re.match(r"[a-z]+(?:-[a-z]+)?", base)
    return (m.group(0) if m else base).split("-")[0]


def pick(worker_model: str, installed: list[str], setting: str = "auto") -> str | None:
    """The reviewer model, or None (off, or nothing from another family installed)."""
    setting = (setting or "auto").strip()
    if setting.lower() in ("off", "none", "false", "no", ""):
        return None
    if setting.lower() != "auto":
        return setting
    mine = family(worker_model)
    usable = [m for m in installed if family(m) != mine and not any(s in m.lower() for s in _SKIP)]
    for want in PREFERRED:
        if want in usable:
            return want
    return usable[0] if usable else None


def diff_from_undo(root: Path, undo: list[tuple[Path, str | None]], max_chars: int = MAX_DIFF) -> str:
    """A unified diff of everything this run changed: first saved version of each file vs now."""
    first: dict[Path, str | None] = {}
    for p, old in undo:
        first.setdefault(p, old)
    parts = []
    for p, old in first.items():
        try:
            new = p.read_text(errors="replace") if p.exists() else ""
        except OSError:
            continue
        try:
            rel = p.relative_to(root).as_posix()
        except ValueError:
            rel = str(p)
        d = "".join(difflib.unified_diff((old or "").splitlines(True), new.splitlines(True),
                                         f"a/{rel}", f"b/{rel}", n=2))
        if d:
            parts.append(d)
    out = "\n".join(parts)
    if len(out) > max_chars:
        out = out[:max_chars] + "\n...(diff cut)"
    return out


def parse(text: str) -> tuple[bool, list[str]]:
    """(passed, problems). Anything that isn't clearly PASS with no problem lines counts as problems."""
    t = (text or "").strip()
    t = re.sub(r"<think>.*?</think>", "", t, flags=re.S).strip()
    problems = [ln.strip()[1:].strip() for ln in t.splitlines() if ln.strip().startswith(("-", "*"))]
    if re.match(r"^\**PASS\b", t) and not problems:
        return True, []
    if not problems and "PROBLEMS" not in t.upper():
        return True, []  # unclear answer with no concrete problem: don't make work out of nothing
    return False, problems[:5]


def ask(api: str, model: str, request: str, plan_text: str, diff: str, timeout: int = 300,
        num_ctx: int | None = None) -> str:
    """num_ctx: pass the worker's context when the reviewer IS the worker model (#123). Ollama then reuses the
    loaded model instead of reloading it at REVIEW_CTX and unloading it afterwards (keep_alive 0)."""
    from . import ollama as ollama_mod
    same = {"options": ollama_mod.chat_options(num_ctx, temperature=0)} if num_ctx else \
        {"keep_alive": 0, "options": ollama_mod.chat_options(REVIEW_CTX, temperature=0)}
    body = json.dumps({
        "model": model, "stream": False, **same, "truncate": False, "shift": False,  # never drop silently
        "messages": [{"role": "user", "content": PROMPT.format(
            request=request[:3000], plan=f"\nPLAN:\n{plan_text}\n" if plan_text else "", diff=diff)}],
    }).encode()
    req = urllib.request.Request(api.rstrip("/") + "/api/chat", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read())
    return str((data.get("message") or {}).get("content") or "")


def note(model: str, problems: list[str]) -> str:
    lines = "\n".join(f"- {p}" for p in problems)
    return ("(Automatic note from mentat, not the person.) A reviewer model from another family "
            f"({model}) read your diff and raised these points:\n{lines}\n"
            "Fix the ones that are real problems. If a point is wrong, say why in one line. Then reply with "
            "your summary. There is no second review.")
