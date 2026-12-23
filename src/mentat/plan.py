"""Plan before editing (#68): the worker states the files, the existing symbols it will change and the steps.

The harness checks the symbols against the real code (outline + text search), so a made-up name like
`openSettings` is caught before any edit. A plan that touches a very big file or many files is run one
step per worker by the orchestrator, with a Done/Next note carried from step to step.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import meaning, outline as outline_mod, switches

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


def _typo_dir(rel: str, p: Path) -> str:
    """A planned new file whose folder doesn't exist but nearly matches one that does: the path corrected.
    Dec 18: 'src/mentant/cli.py' stopped a plan (#204) and came back in the #212 plan three times."""
    missing, d = [], p.parent
    while not d.exists() and d != d.parent:
        missing.append(d.name)
        d = d.parent
    if not missing or not d.is_dir():
        return ""
    near = difflib.get_close_matches(missing[-1], [c.name for c in d.iterdir() if c.is_dir()], n=1, cutoff=0.8)
    if not near:
        return ""
    wrong = "/".join(reversed(missing))
    right = "/".join([near[0]] + list(reversed(missing))[1:])
    return rel.replace(wrong, right, 1) if wrong in rel else ""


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
        elif (typo := _typo_dir(f, p)):
            problems.append(f"{f} is in a folder that doesn't exist; did you mean {typo}?")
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


SMALL_HUNK = 40  # localized edits up to this many lines skip submit_plan on 500-1500 line files (#431)


def _is_small_hunk(tool: str, args: dict | None) -> bool:
    if not tool or not isinstance(args, dict):
        return False
    if tool == "replace_in_file":
        old = str(args.get("old") or "").splitlines()
        new = str(args.get("new") or "").splitlines()
        return max(len(old), len(new)) <= SMALL_HUNK
    if tool == "replace_lines":
        try:
            start, end = int(args.get("start", 0)), int(args.get("end", 0))
            span = end - start + 1
        except (TypeError, ValueError):
            return False
        new = str(args.get("new") or "").splitlines()
        return start >= 1 and 0 <= span <= SMALL_HUNK and len(new) <= SMALL_HUNK
    if tool == "append_file":
        return len(str(args.get("content") or "").splitlines()) <= SMALL_HUNK
    return False


def needs_plan(path: Path, tool: str = "", args: dict | None = None) -> bool:
    """Edits to an existing file over BIG_FILE lines need an accepted plan first, except small localized
    hunks on files up to HUGE_FILE lines (so a 1-line edit to a 527-line file doesn't require submit_plan)."""
    try:
        if not path.is_file():
            return False
        with path.open("rb") as fh:
            lines = sum(1 for _ in fh)
        if lines <= outline_mod.BIG_FILE:
            return False
        if lines <= HUGE_FILE and _is_small_hunk(tool, args):
            return False
        return True
    except OSError:
        return False


def untouched(plan: Plan, actions: list[dict]) -> list[str]:
    """Planned files with no successful edit in this run."""
    ok = {str(a.get("what")) for a in actions or [] if a.get("kind") == "edit" and a.get("status") == "ok"}
    norm = {Path(x).as_posix().removeprefix("./") for x in ok}
    return [f for f in plan.files if Path(f).as_posix().removeprefix("./") not in norm]


# ---------- coverage: does the plan carry every point the person listed? ----------
# Dec 18 self-fix runs: on the PR 215 review mentat planned 1 of 4 numbered points, and twice after
# "yes, and also X" it re-planned without X. Most of the supervisor's nudges that day were this.

_STOP = set("""about above after again also anything because been before being below both cannot could does doing
done each even every from have having here into just keep left like made make more most much must need needs only
other over please same should since some such than that their them then there these they this those through under
until very want were what when where which while will with without would your yours it's don't isn't""".split())
_ENDS = ("{", "}", ")", "(", ",", ".", ";", ":", "!", "?", "'", '"', "`", "*", "[", "]")


def _words(text: str) -> list[str]:
    out = []
    for raw in re.findall(r"[\w./:=()-]+", text.lower()):
        w = raw.strip("".join(_ENDS) + "-")
        if len(w) >= 4 and w not in _STOP and not w.isdigit():
            out.append(w)
    return list(dict.fromkeys(out))


def _ident(w: str) -> bool:
    return any(c in w for c in "._/(=") and not w.endswith(".")


def request_of(task: str) -> str:
    """The person's own words in a worker brief (the 'Original request:' part), else the whole task."""
    m = re.search(r"Original request:\n(.*?)(?:\n\n(?:Orchestrator notes:|The accepted plan|A previous worker)|\Z)",
                  task or "", re.S)
    own = (m.group(1) if m else task or "").split("\n\n" + meaning.MEANS_HEAD, 1)[0]  # mentat's reading isn't theirs
    return switches.intent_request(own.strip())


def points(text: str) -> list[str]:
    """Numbered points ('1) ...', '2. ...') in a request or answer, in order; [] when it has fewer than two."""
    parts = re.split(r"(?:^|(?<=\s))(\d{1,2})[).]\s+", text or "")
    found, want = [], 1
    for i in range(1, len(parts) - 1, 2):
        if int(parts[i]) == want:
            found.append(parts[i + 1].strip())
            want += 1
        elif found:
            found[-1] += f" {parts[i]}. {parts[i + 1].strip()}"
    return found if len(found) >= 2 else []


def clauses(text: str) -> list[str]:
    """An addition like 'do X, and also Y; Z' as its separate asks."""
    bits = re.split(r",?\s+and also\s+|;\s+|,\s+and\s+(?=[a-z]+\s)|(?<=[.!?])\s+", text or "", flags=re.I)
    return [b.strip(" .") for b in bits if len(_words(b)) >= 2]


def covered(point: str, plan_text: str) -> bool:
    words = _words(point)
    if not words:
        return True
    hay = plan_text.lower()
    hit = [w for w in words if w in hay or (len(w) >= 6 and w[:6] in hay)]
    ratio = len(hit) / len(words)
    return ratio >= 0.4 or (ratio >= 0.25 and any(_ident(w) for w in hit))


def uncovered(required: list[str], plan: "Plan") -> list[str]:
    text = "\n".join(plan.files + plan.symbols + plan.steps)
    return [p for p in required if not covered(p, text)]


OBTAIN = ("fetch", "download", "pull", "prebuilt", "official image", "official iso", "release")
BUILD = ("build", "compile", "cross-build", "cross-compile", "from source")
_VERSION_RE = re.compile(r"\b\d+\.\d+(?:\.\d+)?\b")


def _first_match(words: tuple[str, ...], text: str) -> str:
    for w in sorted(words, key=len, reverse=True):
        if re.search(rf"\b{re.escape(w)}\b", text or "", re.I):
            return w
    return ""


def method_mismatch(request: str, approach: str) -> str:
    """'' if approach fits the request's method group and versions, else a mismatch message."""
    req_obt, req_bld = _first_match(OBTAIN, request), _first_match(BUILD, request)
    app_obt, app_bld = _first_match(OBTAIN, approach), _first_match(BUILD, approach)
    if req_obt and not req_bld and app_bld and not app_obt:
        return f"The request says {req_obt}; your plan says {app_bld}. Do what the request says, or ask why not."
    if req_bld and not req_obt and app_obt and not app_bld:
        return f"The request says {req_bld}; your plan says {app_obt}. Do what the request says, or ask why not."
    for v in _VERSION_RE.findall(request or ""):
        if not re.search(rf"(?<!\d)(?<!\d\.){re.escape(v)}(?!\d|\.\d)", approach or ""):
            return f"The request names version {v}; your plan doesn't. Use that version, or ask why not."
    return ""
