"""Worker reports built from facts, not from the model's prose (Dec 18 review, item 3: "claims are computed").

gemma's reports said "pushed" with the commit still local, "tests pass" when none ran, and "started a worker"
when none did. A note after the claim (`(mentat check: ...)`, #136) still left the false sentence first. So the
harness now writes what happened from its own records, and the model's text only gives the short why:

- what changed: the files this task edited, with +/- lines measured on disk against their state before the task,
- edits mentat undid because they broke something (edittx),
- checks: each test/lint command the task ran and its real result,
- git: commits, push state from git itself (`@{u}..HEAD`), the PR link from `gh pr create`'s output, auto-merge,
- removed claims: a sentence claiming a push, commit, PR, merge or passing tests that no record backs is dropped
  and named, so the person sees it was taken out.

A run that changed nothing and ran no git (a question, a look-around) keeps its answer, minus unbacked claims.
"""

from __future__ import annotations

import difflib
import re
import subprocess
from pathlib import Path

from . import prtext
from .cmdrules import GIT

WHY_SENTENCES = 3       # sentences of the model's text kept when the run did work
WHY_CHARS = 400
FILES_SHOWN = 8

_GIT_CLAIMS = [
    # (claim in the model's text, the record that must back it, why it's removed)
    (re.compile(r"\bpushed\b|^\W*(?:fixed and )?shipped\b", re.I), "pushed", "no `git push` succeeded"),
    (re.compile(r"\bcommitted\b|\bmade (?:a )?commits?\b", re.I), "committed", "no `git commit` succeeded"),
    (re.compile(r"\b(?:created|opened|raised)\b[^.\n]{0,40}\b(?:pull request|PR)\b|\bPR\b[^.\n]{0,20}\b(?:created|opened)\b",
                re.I), "pr", "no `gh pr create` succeeded"),
    (re.compile(r"\bmerged\b", re.I), "merged", "nothing was merged in this task"),
]
_TEST_CLAIM = re.compile(r"\b(?:all\s+)?(?:the\s+)?(?:tests?|checks?|test suite|pytest|build)\b[^.\n]{0,40}"
                         r"\b(?:pass(?:es|ed)?|green|succeed(?:s|ed)?|work(?:s|ed)?)\b|\bverified\b|\bconfirmed\b",
                         re.I)
# A sentence is a claim only when it reports this task's own work as done: first person ("I pushed"), a bare
# report ("Pushed the branch", "All tests pass") or the work as subject ("The changes have been pushed"). Advice,
# plans, questions and negations ("You can push it", "I haven't pushed", "Should I merge?") are not claims.
_CLAIMANT = re.compile(r"\b(?:I|I've|I'd|we|we've)\b|^\W*(?:(?:all|the|fixed and)\s+)?(?:pushed|shipped|committed|merged|created|opened|"
                       r"tests?|checks?|test suite|pytest|build|verified|confirmed)\b|\b(?:changes?|branch|commits?|fix|"
                       r"work|PR|pull request|code|tests?|checks?)\s+(?:has|have|was|were|is|are|all)\b", re.I)
_HEDGE = re.compile(r"\b(?:not|never|no|if|once|should|will|would|could|can|may|might|need|needs|please|"
                    r"let me know|earlier|previously)\b|n't\b|\bby\s+(?!the\b|mentat\b|me\b)\w+|\?\s*$", re.I)
_HARNESS_LEAD = re.compile(r"^(?:NOT finished:[^\n]*?\)\.\s*|Plan check:[^\n]*?\.\s+|\(Stopped[^\n]*?\)\s*)")
_STEPS_LEAD = re.compile(r"^(?:Finished all \d+ plan steps\.|\*\*Not finished:\*\*)")
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z`*(\"'])")
_URL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")
_ALL_TESTS = re.compile(r"\b(?:all|full|whole|entire|every|suite)\b", re.I)
_BULLET = re.compile(r"^\s*(?:[-*•+]|\d+[.)])\s+")


def _git(root: Path, *args: str) -> tuple[int, str]:
    try:
        r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return 1, ""
    return r.returncode, r.stdout.strip()


def _ok(actions: list[dict], rx: str) -> list[dict]:
    return [a for a in actions if a.get("kind") == "command" and a.get("status") == "ok"
            and re.search(rx, str(a.get("what", "")))]


def gather(root: Path, actions: list[dict], undo: list[tuple[Path, str | None]] | None = None,
           reverts: list[dict] | None = None) -> dict:
    """Everything the report may state, from the action log, the undo list, the files on disk and git."""
    first_old: dict[Path, str | None] = {}
    for p, old in undo or []:
        first_old.setdefault(Path(p), old)
    files = []
    for p, old in first_old.items():
        try:
            now = p.read_text(errors="replace") if p.exists() else None
        except OSError:
            continue
        if now == old:
            continue  # edited, then put back: nothing changed
        diff = list(difflib.unified_diff((old or "").splitlines(), (now or "").splitlines(), lineterm="", n=0))
        add = sum(1 for ln in diff if ln.startswith("+") and not ln.startswith("+++"))
        rem = sum(1 for ln in diff if ln.startswith("-") and not ln.startswith("---"))
        try:
            rel = p.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            rel = str(p)
        files.append({"path": rel, "added": add, "removed": rem, "created": old is None, "deleted": now is None})
    reverted = list(reverts or []) or [{"path": a.get("what"), "why": ""} for a in actions if a.get("kind") == "edit"
                                       and str(a.get("detail", "")).startswith("REVERTED")]
    checks: dict[str, tuple[bool, str]] = {}
    not_run: dict[str, str] = {}   # mentat's own checks that could not run (#827)
    for a in actions:
        if a.get("kind") != "command":
            continue
        what = str(a.get("what", ""))
        label = (what[len("check: "):] if what.startswith("check: ")
                 else (str(a.get("check") or "") or prtext.check_label(what)))
        if label and a.get("status") in ("ok", "failed", "timed out"):
            checks[label] = (a.get("status") == "ok", str(a.get("result") or a.get("detail", "")))
        elif what.startswith("check: ") and a.get("status") in ("declined", "unfinished"):
            not_run[label] = str(a.get("detail", ""))
    git = {"commits": len(_ok(actions, GIT + r"\s+commit\b")), "pushes": len(_ok(actions, GIT + r"\s+push\b")),
           "prs": [a.get("url") or "" for a in _ok(actions, r"\bgh\s+pr\s+create\b")],
           "auto_merge": bool(_ok(actions, r"\bgh\s+pr\s+merge\b.*--auto")),
           "merged": bool([a for a in _ok(actions, r"\b(?:gh\s+pr\s+merge|git\s+merge)\b") if "--auto" not in a["what"]]),
           "branch": "", "upstream": False, "unpushed": 0}
    code, branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    if code == 0:
        git["branch"] = branch
        code, n = _git(root, "rev-list", "--count", "@{u}..HEAD")
        git["upstream"] = code == 0
        git["unpushed"] = int(n) if code == 0 and n.isdigit() else 0
    return {"files": files, "reverted": reverted, "checks": checks, "git": git,
            "not_run": {k: v for k, v in not_run.items() if k not in checks}}


def _backed(kind: str, git: dict) -> bool:
    if kind == "pushed":
        return git["pushes"] > 0 and git["unpushed"] == 0
    if kind == "committed":
        return git["commits"] > 0
    if kind == "pr":
        return bool(git["prs"])
    return git["merged"]


def unbacked(sentence: str, facts: dict) -> str:
    """Why this sentence claims something no record backs, '' when it's fine."""
    if not _CLAIMANT.search(sentence) or _HEDGE.search(sentence):
        return ""
    git = facts["git"]
    for rx, kind, why in _GIT_CLAIMS:
        if rx.search(sentence) and not _backed(kind, git):
            if kind == "pushed" and git["pushes"] and git["unpushed"]:
                return f"{git['unpushed']} commit{'s' if git['unpushed'] > 1 else ''} not pushed yet"
            if kind == "merged" and git["auto_merge"]:
                return "auto-merge was only armed: GitHub merges after CI passes"
            return why
    if _TEST_CLAIM.search(sentence):
        checks = facts["checks"]
        if facts.get("not_run") and not any(ok and "test" in label for label, (ok, _) in checks.items()):
            return "the tests did not run (see Checks)"
        if _ALL_TESTS.search(sentence) and any(d.startswith("NOT FINISHED") for d in facts.get("not_run", {}).values()):
            return "the run of all tests did not finish (see Checks)"
        if not checks:
            return "no test or check ran in this task"
        if not all(ok for ok, _ in checks.values()):
            return "a check failed (see Checks)"
    return ""


def _sentences(text: str) -> list[str]:
    out = []
    for line in str(text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        out.extend(s.strip() for s in _SENT.split(_BULLET.sub("", line)) if s.strip())
    return out


def did_work(facts: dict) -> bool:
    g = facts["git"]
    return bool(facts["files"] or facts["reverted"] or g["commits"] or g["pushes"] or g["prs"] or g["auto_merge"])


def why(prose: str, facts: dict, whole: bool | None = None) -> tuple[str, list[tuple[str, str]]]:
    """(the model's short why, [(removed sentence, reason)]). With work done: its first sentences only, since the
    facts say what changed. Without: the whole answer (paragraphs and bullets kept), minus unbacked claims."""
    removed: list[tuple[str, str]] = []
    if whole if whole is not None else not did_work(facts):
        kept_lines = []
        for line in str(prose or "").splitlines():
            parts = _SENT.split(line) if line.strip() else [line]
            keep = []
            for s in parts:
                r = unbacked(s, facts) if s.strip() else ""
                if r:
                    removed.append((s.strip(), r))
                else:
                    keep.append(s)
            if keep or not line.strip():
                kept_lines.append(" ".join(keep))
        return re.sub(r"\n{3,}", "\n\n", "\n".join(kept_lines)).strip(), removed
    kept: list[str] = []
    for s in _sentences(prose):
        r = unbacked(s, facts)
        if r:
            removed.append((s, r))
            continue
        if _TEST_CLAIM.search(s) or re.match(r"(?:Files?|Changes?|Tests?|Checks?)\b[^:]{0,20}:", s):
            continue  # the facts below say which checks ran and what changed
        if len(kept) < WHY_SENTENCES and len(" ".join(kept + [s])) <= WHY_CHARS:
            kept.append(s)
    return " ".join(kept), removed


def _short(text: str, n: int = 90) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n - 1].rsplit(" ", 1)[0] + "…"


def _not_run(detail: str) -> str:
    state, _, why_ = detail.partition(": ")
    return f"{state} ({_short(why_, 90)})" if why_ else f"NOT RUN ({_short(detail, 60)})"


def bullets(facts: dict, removed: list[tuple[str, str]] | None = None) -> list[str]:
    out = []
    files = facts["files"]
    if files:
        shown = []
        for f in files[:FILES_SHOWN]:
            tag = " new" if f["created"] else " deleted" if f["deleted"] else ""
            shown.append(f"`{f['path']}`{tag} (+{f['added']} −{f['removed']})")
        more = f" and {len(files) - FILES_SHOWN} more" if len(files) > FILES_SHOWN else ""
        out.append(f"Changed: {', '.join(shown)}{more}")
    elif did_work(facts) or facts["checks"]:
        out.append("Changed: no files")
    if facts["reverted"]:
        n = len(facts["reverted"])
        first = facts["reverted"][0]
        why_ = _short(first.get("why") or "", 120)
        out.append(f"Undone by mentat: {n} edit{'s' if n > 1 else ''} that broke what worked "
                   f"(first: `{first.get('path')}`" + (f": {why_})" if why_ else ")"))
    if facts["checks"] or facts.get("not_run"):
        parts = [f"`{_short(cmd, 50)}` {'passed' if ok else 'FAILED'}"
                 + (f" ({_short(line, 40)})" if line and line not in ("OK", "exit code 0") else "")
                 for cmd, (ok, line) in facts["checks"].items()]
        parts += [f"`{_short(label, 50)}` {_not_run(line)}" for label, line in facts.get("not_run", {}).items()]
        out.append("Checks: " + ", ".join(parts))
    elif files:
        out.append("Checks: none ran")
    g = facts["git"]
    if g["commits"] or g["pushes"] or g["prs"] or g["auto_merge"]:
        bits = [f"{g['commits']} commit{'s' if g['commits'] != 1 else ''}" + (f" on `{g['branch']}`" if g["branch"] else "")]
        if g["pushes"] and not g["unpushed"]:
            bits.append("pushed")
        elif g["upstream"] and g["unpushed"]:
            bits.append(f"{g['unpushed']} not pushed")
        else:
            bits.append("not pushed")
        out.append("Git: " + ", ".join(bits))
    for url in g["prs"]:
        out.append(f"PR: {url or 'opened'}" + (" (auto-merge armed, merges when CI passes)" if g["auto_merge"] else ""))
    for s, r in (removed or [])[:3]:
        out.append(f"Removed claim \"{_short(s, 60)}\": {r}")
    return out


def report(prose: str, facts: dict) -> str:
    """The worker report the person reads: harness lead lines kept, then the short why, then fact bullets."""
    text = str(prose or "").strip()
    if _STEPS_LEAD.match(text):
        # A step-by-step run: the harness wrote the head and the step notes are each worker's own report. Facts go
        # right under the head; the notes stay (they say what each step did), minus claims nothing backs.
        head, _, rest = text.partition("\n\n")
        notes, removed = why(rest, facts, whole=True)
        fb = bullets(facts, removed)
        return "\n\n".join(x for x in (head.strip(), "\n".join(f"- {b}" for b in fb), notes) if x)
    m = _HARNESS_LEAD.match(text)
    lead = m.group(0).strip() if m else ""
    text = text[m.end():] if m else text
    w, removed = why(text, facts)
    fb = bullets(facts, removed)
    if not fb and not removed:
        return str(prose or "").strip()
    head = " ".join(x for x in (lead, w) if x).strip()
    if not head:
        head = "Done." if did_work(facts) else ""
    body = "\n".join(f"- {b}" for b in fb)
    return f"{head}\n\n{body}".strip() if head else body


def pr_url(result: str) -> str:
    m = _URL.search(result or "")
    return m.group(0) if m else ""
