"""Plan before editing (#68): the worker states the files, the existing symbols it will change and the steps.

The harness checks the symbols against the real code (outline + text search), so a made-up name like
`openSettings` is caught before any edit. A plan that touches a very big file or many files is run one
step per worker by the orchestrator, with a Done/Next note carried from step to step.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from . import outline as outline_mod

HUGE_FILE = 1500      # lines; a plan touching a file this big runs one step per worker
MAX_FILES = 3         # more files than this also runs one step per worker
MAX_STEPS = 8
BIG_STEPS = 6         # this many steps also runs one step per worker

EDIT_TOOLS = ("replace_in_file", "replace_lines", "write_file", "append_file")


def _split(text) -> list[str]:
    if isinstance(text, list):
        items = [str(x) for x in text]
    else:
        items = re.split(r"[\n,;]+", str(text or ""))
    out = []
    for it in items:
        it = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", it).strip().strip("`'\"")
        if it and it.lower() not in ("none", "n/a", "-"):
            out.append(it)
    return out


@dataclass
class Plan:
    files: list[str]
    symbols: list[str]
    steps: list[str]
    big: bool = False
    sizes: dict[str, int] = field(default_factory=dict)

    def text(self, done: int = 0) -> str:
        lines = [f"Files: {', '.join(self.files)}"]
        if self.symbols:
            lines.append(f"Changing: {', '.join(self.symbols)}")
        for i, s in enumerate(self.steps, 1):
            mark = "[x]" if i <= done else "[ ]"
            lines.append(f"{mark} {i}. {s}")
        return "\n".join(lines)


def _split_steps(text) -> list[str]:
    """Steps are sentences, so a comma inside one ("remove docstrings, constants and functions") must not make
    it three steps: three steps of one-word fragments also pushed a small plan over BIG_STEPS and ran each
    fragment as its own worker. Split on new lines and ';', or on "2." numbering when it is all one line."""
    if isinstance(text, list):
        return _split(text)
    t = str(text or "")
    if "\n" not in t and ";" not in t and re.search(r"(?:^|\s)2[.)]\s", t):
        t = re.sub(r"\s+(?=\d+[.)]\s)", "\n", t)
    out = []
    for it in re.split(r"[\n;]+", t):
        it = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", it).strip().strip("`'\"")
        if it and it.lower() not in ("none", "n/a", "-"):
            out.append(it)
    return out


def parse(files, symbols, steps) -> Plan:
    return Plan(_split(files), _split(symbols), _split_steps(steps)[:MAX_STEPS])


def check(plan: Plan, resolve) -> tuple[bool, str]:
    """Validate a plan. resolve(rel) -> Path inside the project (may raise). Returns (ok, message)."""
    if not plan.files:
        return False, "error: the plan needs files: the files you will change or create."
    if not plan.steps:
        return False, "error: the plan needs steps: short numbered steps, one change each."
    texts: dict[str, str] = {}
    problems: list[str] = []
    for f in plan.files:
        try:
            p = resolve(f)
        except (OSError, ValueError, PermissionError) as e:
            problems.append(f"{f}: {e}")
            continue
        if p.is_file():
            t = p.read_text(errors="replace")
            texts[f] = t
            plan.sizes[f] = t.count("\n") + 1
    missing: list[str] = []
    for sym in plan.symbols:
        fname, _, name = sym.rpartition(":") if ":" in sym else ("", "", sym)
        name = name.strip().split("(")[0].strip()
        name = name.split(".")[-1] if "." in name and not name.endswith((".js", ".py")) else name
        if not name:
            continue
        pool = {fname.strip(): texts[fname.strip()]} if fname.strip() in texts else texts
        if not pool:
            continue  # only new files: nothing to check against
        if not any(re.search(rf"(?<![\w$]){re.escape(name)}(?![\w$])", t) for t in pool.values()):
            missing.append((name, list(pool)))
    if problems:
        return False, "error: " + "; ".join(problems)
    if missing:
        msg = ["NOT ACCEPTED: these names don't exist in the files you listed, so edits to them can't work:"]
        for name, where in missing:
            msg.append(f"  - {name} (not in {', '.join(where)})")
        for f in list(texts)[:2]:
            syms, _ = outline_mod.symbols(f, texts[f])
            names = [s.name for s in syms if not s.note][:40]
            if names:
                msg.append(f"Real functions in {f}: {', '.join(names)}")
        msg.append("Use outline(path) to find the right names, or leave new functions out of symbols, and "
                   "call submit_plan again.")
        return False, "\n".join(msg)
    # Step-by-step costs a fresh worker per step, so only for work too big for one context: many files,
    # many steps, or a huge file plus other files. (A 4-step edit to one big file fits in one worker.)
    huge = any(n > HUGE_FILE for n in plan.sizes.values())
    plan.big = len(plan.files) > MAX_FILES or len(plan.steps) >= BIG_STEPS or (huge and len(plan.files) >= 2)
    return True, "plan accepted"


def needs_plan(path: Path) -> bool:
    """Edits to an existing file over BIG_FILE lines need an accepted plan first."""
    try:
        if not path.is_file():
            return False
        with path.open("rb") as fh:
            return sum(1 for _ in fh) > outline_mod.BIG_FILE
    except OSError:
        return False


def untouched(plan: Plan, actions: list[dict]) -> list[str]:
    """Planned files with no successful edit in this run."""
    ok = {str(a.get("what")) for a in actions or [] if a.get("kind") == "edit" and a.get("status") == "ok"}
    norm = {Path(x).as_posix().removeprefix("./") for x in ok}
    return [f for f in plan.files if Path(f).as_posix().removeprefix("./") not in norm]
