"""Cross-family reviewer (#76): once per task, a model from another family reviews the worker's diff.

gemma and qwen make different mistakes, so a qwen model reviewing gemma4:12b's diff (or the other way
round) catches things self-review misses. A model never reviews its own family's work: self-review shares
the worker's blind spots, so that is refused even when asked for by name. Runs once, after the checks pass,
only when files changed.
VRAM (#123): the reviewer runs with a small context and stays loaded beside the worker (the server keeps
two models), so a small reviewer costs no model swap. One that doesn't fit makes room when the worker reloads.
"""

from __future__ import annotations

import difflib
import os
import json
import re
from pathlib import Path

from . import ctxguard, llm

_CAL = ctxguard.Calibration()

REVIEW_CTX = 16384     # small reviewers stay loaded beside the worker, so keep their cache small
MAX_DIFF = 12000   # characters of diff sent to the reviewer
MAX_CODE = 16000   # characters of touched functions sent with it (diff + code + prompt stay under REVIEW_CTX, the smallest window used)
MAX_PLAN = 2000    # characters of plan sent with it
MAX_REQUEST = 3000  # characters of the request
NUM_PREDICT = 800  # reply cap: 5 problems of file + check + sentence fit; a longer reply is cut = unparsed
RAW_KEEP = 2000    # characters of the raw reply kept in the trace
MAX_SYMBOL_LINES = 150  # a touched function longer than this is left out (the diff still shows the change)
# Preferred reviewers, best first. The first installed one from another family is used. The person picked
# nemotron-3-nano:4b on Dec 18 from the verdict eval (bench/selfhost/review_eval.py, 3 repeats on a rented
# RTX 5090, gemma4:12b at 32k loaded alongside): it caught 13/22 broken diffs and flagged 2/15 good ones.
# qwen3:4b: 10-11/22 and 1/15. qwen3.5:4b: 20/22 but 10/15 (a repair round on most tasks). qwen3.5:2b and
# qwen3:1.7b flag nearly every diff. qwen3.5:9b, phi4-mini and qwen2.5-coder:7b don't fit beside gemma (swap).
PREFERRED = ["nemotron-3-nano:4b", "qwen3:4b", "gemma4:12b", "qwen3:8b", "gpt-oss:20b", "gemma3:12b"]
_SKIP = ("embed", "bge", "nomic", "minilm", "rerank", "whisper", "llava", "moondream")

PROMPT = """You check a code change that another AI model made for this request.

REQUEST:
{request}
{plan}
DIFF:
{diff}
{code}
Go through this checklist, using only what the diff and the code shown prove:
1. done: every requirement of the request is done. If the request gives exact strings, names or values, they
   appear in the diff exactly.
2. syntax: no syntax, quoting or escaping error in the changed lines.
3. names: nothing is used that doesn't exist (functions, variables, imports, CSS classes, settings).
4. regression: nothing the request didn't ask about was removed or broken.
5. leftovers: no debug prints, scratch files or commented-out code were added.
Ignore style and naming taste. Only report a problem you can point to.
Reply with JSON only, in this shape (at most 5 problems; an empty list when everything passes):
{{"verdict": "pass" or "problems", "problems": [{{"file": "path", "check": "done|syntax|names|regression|leftovers", "problem": "one line"}}]}}"""


def family(model: str) -> str:
    base = model.split("/")[-1].split(":")[0].lower()
    m = re.match(r"[a-z]+(?:-[a-z]+)?", base)
    return (m.group(0) if m else base).split("-")[0]



def wanted(worker_model: str, setting: str = "auto") -> bool:
    """Is there a review after this worker? "auto" leaves Qwen out (the person's choice, Dec 24): of 40 finished Qwen runs
    about 2 were wrong in a way a review could fix, and both models don't fit a 16 GB card at once. A reviewer set by name still runs."""
    setting = (setting or "auto").strip().lower()
    return setting not in ("off", "none", "false", "no") and (setting != "auto" or family(worker_model) != "qwen")


def review_ctx(model: str = "", peers: dict[str, int] | None = None) -> int:
    """MENTAT_REVIEW_CTX (the bench sends one num_ctx to every model, #366); else, when `model` is also the
    conductor or worker (`peers`: model -> the num_ctx it runs at), that same num_ctx, because Ollama reloads a
    loaded model asked for another one (N-G-N would reload nemotron at every conductor/reviewer switch);
    else REVIEW_CTX."""
    v = os.environ.get("MENTAT_REVIEW_CTX", "")
    if v.isdigit():
        return int(v)
    if peers and model in peers:
        return int(peers[model])
    return REVIEW_CTX


def pick(worker_model: str, installed: list[str], setting: str = "auto") -> str | None:
    """The reviewer model, or None (off, or nothing from another family installed)."""
    setting = (setting or "auto").strip()
    if not wanted(worker_model, setting):
        return None
    mine = family(worker_model)
    if setting.lower() != "auto":
        # MENTAT_REVIEWER_SAME_FAMILY=1: honour a same-family reviewer named outright (bench role factorial, #366)
        same_ok = os.environ.get("MENTAT_REVIEWER_SAME_FAMILY") == "1"
        return None if family(setting) == mine and not same_ok else setting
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


def touched_code(root: Path, undo: list[tuple[Path, str | None]], max_chars: int = MAX_CODE) -> str:
    """The whole current text of each function or class the run changed (innermost one, numbered lines), so a
    small reviewer sees what surrounds a hunk without being handed whole files."""
    from . import outline
    first: dict[Path, str | None] = {}
    for p, old in undo:
        first.setdefault(p, old)
    parts, used = [], 0
    for p, old in first.items():
        try:
            new = p.read_text(errors="replace") if p.exists() else ""
            rel = p.relative_to(root).as_posix()
        except (OSError, ValueError):
            continue
        new_lines = new.splitlines()
        changed: set[int] = set()
        sm = difflib.SequenceMatcher(None, (old or "").splitlines(), new_lines, autojunk=False)
        for tag, _i1, _i2, j1, j2 in sm.get_opcodes():
            if tag != "equal":
                changed.update(range(j1 + 1, max(j2, j1 + 1) + 1))
        if not changed:
            continue
        try:
            syms, _ = outline.symbols(rel, new)
        except Exception:  # noqa: BLE001 - outline is best effort
            continue
        flat: list = []

        def walk(xs, flat=flat):
            for x in xs:
                flat.append(x)
                walk(x.children)
        walk(syms)
        spans: set[tuple[int, int, str]] = set()
        for ln in changed:
            inner = [x for x in flat if x.end and x.start <= ln <= x.end and x.end - x.start < MAX_SYMBOL_LINES]
            if inner:
                x = min(inner, key=lambda x: x.end - x.start)
                spans.add((x.start, x.end, x.name))
        for a, b, name in sorted(spans):
            block = "\n".join(f"{i:>5} {new_lines[i - 1]}" for i in range(a, min(b, len(new_lines)) + 1))
            piece = f"--- {rel}: {name} (lines {a}-{b}, after the change)\n{block}\n"
            if used + len(piece) > max_chars:
                return "\n".join(parts) + "\n...(more code cut)"
            parts.append(piece)
            used += len(piece)
    return "\n".join(parts)


def parse(text: str) -> tuple[bool, list[str]]:
    """(passed, problems). Anything that isn't clearly PASS with no problem lines counts as problems."""
    t = (text or "").strip()
    t = re.sub(r"<think>.*?</think>", "", t, flags=re.S).strip()
    j = _json_verdict(t)
    if j is not None:
        return j
    problems = [ln.strip()[1:].strip() for ln in t.splitlines() if ln.strip().startswith(("-", "*"))]
    if re.match(r"^\**PASS\b", t) and not problems:
        return True, []
    if not problems and "PROBLEMS" not in t.upper():
        return True, []  # unclear answer with no concrete problem: don't make work out of nothing
    return False, problems[:5]


def _json_verdict(t: str) -> tuple[bool, list[str]] | None:
    m = re.search(r"\{.*\}", t, flags=re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except ValueError:
        return None
    if not isinstance(d, dict) or "verdict" not in d:
        return None
    probs = []
    for x in d.get("problems") or []:
        if isinstance(x, dict) and str(x.get("problem") or "").strip():
            f = str(x.get("file") or "").strip()
            c = str(x.get("check") or "").strip()
            probs.append((f"{f}: " if f else "") + (f"[{c}] " if c else "") + str(x["problem"]).strip())
        elif isinstance(x, str) and x.strip():
            probs.append(x.strip())
    if str(d.get("verdict")).lower().startswith("pass") and not probs:
        return True, []
    if not probs:
        return True, []  # "problems" with none named: don't make work out of nothing
    return False, probs[:5]


def ask(model: str, request: str, plan_text: str, diff: str, timeout: int = 300, code: str = "",
        full: bool = False, num_ctx: int | None = None):
    """The reviewer's reply text, or with full=True a dict: text, done_reason and Ollama's counts/durations."""
    plan_text = plan_text[:MAX_PLAN] + ("\n...(plan cut)" if len(plan_text) > MAX_PLAN else "")
    ctx = num_ctx or review_ctx(model)
    opts = llm.chat_options(ctx, temperature=0, num_predict=NUM_PREDICT)
    ctx = opts["num_ctx"]
    messages = [{"role": "user", "content": PROMPT.format(
        request=request[:MAX_REQUEST], plan=f"\nPLAN:\n{plan_text}\n" if plan_text else "", diff=diff[:MAX_DIFF + 20],
        code=f"\nCODE AROUND THE CHANGES (whole functions, after the change):\n{code[:MAX_CODE + 30]}\n" if code else "")}]
    _, sent_chars, sent_est = ctxguard.prepare(messages, ctx, cal=_CAL, reserve=NUM_PREDICT)
    data = llm.chat(llm.body(model, messages, ctx, options=opts,
                             format="json", think=False), timeout)
    ctxguard.verify_reply(sent_chars, sent_est, data, ctx, _CAL)
    text = str((data.get("message") or {}).get("content") or "")
    if not full:
        return text
    return {"text": text, "done_reason": str(data.get("done_reason") or ""), **{
        k: int(data.get(k) or 0) for k in ("prompt_eval_count", "eval_count", "load_duration", "prompt_eval_duration",
                                           "eval_duration", "total_duration")}}


_NONE = {"", "none", "n/a", "na", "no problems", "nothing", "-"}


def verdict(text: str, done_reason: str = "") -> tuple[str, list[str]]:
    """("pass" | "flag" | "unparsed", problems). Unlike parse(), an empty, cut-off or unreadable reply is
    "unparsed", never a pass: the harness can't tell whether the reviewer looked."""
    t = re.sub(r"<think>.*?</think>", "", (text or "").strip(), flags=re.S).strip()
    if not t or done_reason == "length":
        return "unparsed", []
    m = re.search(r"\{.*\}", t, flags=re.S)
    if not m:   # the JSON format was asked for; a text reply counts only in the old PASS / PROBLEMS shape
        probs = [ln.strip()[1:].strip() for ln in t.splitlines() if ln.strip().startswith(("-", "*"))]
        if re.match(r"^\**PASS\**\s*$", t):
            return "pass", []
        if probs and re.match(r"^\**PROBLEMS\b", t, re.I):
            return "flag", probs[:5]
        return "unparsed", []
    try:
        d = json.loads(m.group(0))
    except ValueError:
        return "unparsed", []
    if not isinstance(d, dict) or not isinstance(d.get("verdict"), str):
        return "unparsed", []
    raw = d.get("problems")
    items = [raw] if isinstance(raw, (str, dict)) else (raw if isinstance(raw, list) else [])
    probs = []
    for x in items:
        if isinstance(x, dict) and str(x.get("problem") or "").strip().lower() not in _NONE:
            f, c = str(x.get("file") or "").strip(), str(x.get("check") or "").strip()
            probs.append((f"{f}: " if f else "") + (f"[{c}] " if c else "") + str(x["problem"]).strip())
        elif isinstance(x, str) and x.strip().lower() not in _NONE:
            probs.append(x.strip())
    v = d["verdict"].strip().lower()
    if v == "pass" and not probs:
        return "pass", []
    if v in ("problems", "problem", "fail") and probs:
        return "flag", probs[:5]
    return "unparsed", []   # "problems" with none named, "pass" with problems, or another verdict word


class Review:
    """One review: what was asked, what came back, what the harness made of it (#296 fail-open fixes)."""

    def __init__(self, model: str) -> None:
        self.model, self.outcome, self.problems = model, "error", []   # problems: list[str]
        self.reply: dict = {}
        self.error = ""

    def finish(self, got=None, err: BaseException | None = None) -> "Review":
        if err is not None:
            self.error = f"{type(err).__name__}: {err}"[:300]
            return self
        self.reply = {"text": got} if isinstance(got, str) else dict(got or {})
        self.outcome, self.problems = verdict(str(self.reply.get("text") or ""), str(self.reply.get("done_reason") or ""))
        return self

    def action(self) -> dict:
        """The action-log line. Only a real pass reads PASS; unparsed and errors are failures of the review."""
        detail = {"pass": "PASS", "flag": f"{len(self.problems)} point(s) sent back for a fix",
                  "unparsed": "UNPARSED: no usable answer",
                  "error": f"ERROR: {self.error}"}[self.outcome]
        return {"kind": "command", "review": True, "what": f"review: {self.model}", "status": "ok" if self.outcome in ("pass", "flag")
                else "failed", "detail": detail[:80]}

    def shown(self) -> str:
        """The step's mark in the panel. A review with no usable answer was not done: the worker's own work didn't fail."""
        return "ok" if self.outcome in ("pass", "flag") else "declined"

    def record(self) -> dict:
        """For the trace (schema v2 `reviews`)."""
        r = self.reply
        return {"model": self.model, "outcome": self.outcome, "problems": len(self.problems),
                "raw": str(r.get("text") or "")[:RAW_KEEP], "error": self.error,
                "done_reason": str(r.get("done_reason") or ""),
                "prompt_tokens": int(r.get("prompt_eval_count") or 0), "eval_tokens": int(r.get("eval_count") or 0),
                "load_ms": int(r.get("load_duration") or 0) // 1_000_000,
                "total_ms": int(r.get("total_duration") or 0) // 1_000_000}


def run_review(model: str, request: str, plan_text: str, diff: str, code: str, wait,
               num_ctx: int | None = None) -> Review:
    """Ask in a thread; wait(thread) blocks until it ends (the caller keeps Stop working and may raise).
    A wait that returns with the thread still running is a skipped review: outcome "error"."""
    import threading
    rv, box = Review(model), {}

    def call() -> None:
        try:
            box["got"] = ask(model, request, plan_text, diff, code=code, full=True, num_ctx=num_ctx)
        except Exception as e:  # noqa: BLE001 - recorded as the review's outcome, never breaks the run
            box["err"] = e

    th = threading.Thread(target=call, daemon=True)
    th.start()
    wait(th)
    if th.is_alive():
        return rv.finish(err=RuntimeError("review made no progress and was skipped"))
    return rv.finish(box.get("got"), box.get("err"))


def note(model: str, problems: list[str]) -> str:
    lines = "\n".join(f"- {p}" for p in problems)
    return ("(Automatic note from mentat, not the person.) A reviewer model from another family "
            f"({model}) read your diff and raised these points:\n{lines}\n"
            "The reviewer is a small model and is often wrong, so these are leads, not orders. Check each point "
            "against the code or the tests before you touch anything: read the lines it names, or run the test. "
            "Fix only what you confirmed. If a point is wrong, change nothing for it and say why in one line. "
            "Then reply with your summary. There is no second review.")


def undo_fixup(agent, mark: int, fails: list[tuple[str, str]], points: list[str] | None = None) -> str:
    """#296: checks failed after edits made for the reviewer's points. Put those files back as they were when the
    checks passed (agent.ws.undo back to `mark`), check again, and return the line that opens the reply. Only
    edits are undone: a command's changes are not tracked."""
    undone: list[str] = []
    while len(agent.ws.undo) > mark:
        rel = agent.ws.undo_last()
        if rel:
            undone.append(rel)
    files = ", ".join(dict.fromkeys(undone))
    agent.actions.append({"kind": "edit", "what": files, "status": "ok", "detail": "REVERTED: review fix-up broke checks"})
    trip = agent.trace.guard if getattr(agent, "trace", None) is not None else (lambda _n: None)
    trip("review_fixup_undone")
    again = agent._run_checks(agent._changed_files())
    why = ", ".join(label for label, _ in fails)
    left = ("\nReviewer points not applied (check them by hand):\n" + "\n".join(f"- {p}" for p in points)) if points else ""
    return (("NOT finished: " if again else "") + f"Undid the review fix-up ({files or 'no saved edits'}): checks "
            f"failed after it ({why}). " + ("Checks pass again with the change as it was before the review."
                                            if not again else f"Still failing: {', '.join(l for l, _ in again)}.")
            + left + "\n\n")


def settle_fixup(agent, out: str) -> str:
    """A run that ended some other way than a checked "done" (step limit, loop stop) after a review fix-up:
    check the fix-up now and undo it if a check fails. No-op without a pending fix-up or with checks off."""
    mark = getattr(agent, "review_mark", None)
    agent.review_mark = None
    if mark is None or len(agent.ws.undo) <= mark or not getattr(agent, "auto_checks", False):
        return out
    fails = [f for f in agent._run_checks(agent._changed_files()) if not f[1].startswith("TIMED OUT")]
    return undo_fixup(agent, mark, fails, getattr(agent, "review_points", None)) + out if fails else out
