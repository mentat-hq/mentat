"""What the person means, settled before a worker starts. Two switches, both off by default (switches.py):

  MEANS   the conductor must fill `means` on dispatch_worker: one line naming what the person wants. Code drops a line
          that names nothing ("merge this change"), shows a good one, and puts it in the worker's brief.
  CHOOSE  "merge it", "push", "delete that file", "format the usb": when more than one thing here fits, code asks the
          person to pick, before any model call. The model's own confidence is no guide (Dec 22: 60-95 when wrong too).
"""

from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
from pathlib import Path

from . import switches

MEANS_MAX = 160
MEANS_HEAD = "What the person means (mentat's reading; their own words win if the two differ): "
_ARG = {"type": "string", "description":
        "One line, at most 15 words: what the person means by this message, read with the chat before it. Name the "
        "exact file, branch, PR or feature; never 'it', 'this' or 'that'"}
# Words that don't say which thing is meant. A line made only of these is no better than the message it explains.
_EMPTY = frozenset("""a an the it its this that these those them they one ones thing things same to for of on in into with
and or then now again please my your our person user wants want asks asking me you i mentat worker do doing done make get go
continue carry proceed finish complete start resume keep fix solve handle update apply implement change changes merge push commit
delete remove open create run task work job request step steps issue bug problem error pr pull branch file files code
main current latest previous last earlier next recent above mentioned new existing remote local repository repo""".split())


def tools(base: list[dict]) -> list[dict]:
    """The conductor's tools, with `means` required on dispatch_worker while MEANS is on."""
    if not switches.on("MEANS"):
        return base
    out = copy.deepcopy(base)
    for t in out:
        if t["function"]["name"] == "dispatch_worker":
            p = t["function"]["parameters"]
            p["properties"] = {"means": dict(_ARG), **p["properties"]}
            p["required"] = ["means", *p["required"]]
    return out


def line(raw) -> str:
    """The model's reading as one clean line, or '' when the switch is off or the line names nothing."""
    text = " ".join(str(raw or "").split()).strip(" \"'`")
    if not switches.on("MEANS") or not text:
        return ""
    if not [w for w in re.findall(r"[\w./#-]*\w", text.lower()) if w not in _EMPTY]:
        return ""
    return text if len(text) <= MEANS_MAX else text[:MEANS_MAX].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def shown(means: str) -> str:
    """The line the person sees in place of the usual acknowledgement."""
    return f"Taking this as: {means}"


# ---------------------------------------------------------------- the forced choice

_SHORT = 160  # a longer message says what it means
_LEAD = (r"^\W*(?:(?:ok(?:ay)?|yes|yeah|now|then|and|please|just|(?:can|could|would|will) you|go ahead and|finish the|do the|"
         r"commit(?: it| this| that)? and)\W+)*")
_TAIL = r"(?=\W*$|[.,!?;]|\s+(?:now|please|when|once|after|to|into|in|and|for|so|then|process)\b)"
_THING = r"(?:\s+(?:it|this|that|the))?(?:\s+(?:changes?|branch|pr|pull request|work|fix|file))?"
_KINDS = (("merge", re.compile(_LEAD + "merge" + _THING + _TAIL, re.I)), ("push", re.compile(_LEAD + "push" + _THING + _TAIL, re.I)),
          ("delete", re.compile(_LEAD + r"delete\s+(?:it|this|that|the)(?:\s+(?:file|branch))?" + _TAIL, re.I)),
          ("format", re.compile(r"\bformat\b.*\b(?:drive|disk|usb|stick|sd ?card)\b", re.I)))
_NO = re.compile(r"\b(?:don'?t|do not|never|without|no need to)\b", re.I)
_POLITE = re.compile(r"^\W*(?:can|could|would|will|please|yes|ok)\b", re.I)
_PR = re.compile(r"(?:\bPR ?#?|\bpull request ?#?|/pull/|(?<!\w)#)(\d+)", re.I)
_NAMES_ONE = re.compile(_PR.pattern + r"|[\w.-]+/[\w./-]+|\b[\w-]+\.[a-z]\w{0,4}\b", re.I)  # a PR number, branch, path or file
_NOTHING = re.compile(r"(?:cancel|stop|no|none|neither|nothing|never ?mind|skip)\W*", re.I)
_BASES = ("origin/main", "origin/master", "main", "master")


def kind_of(text: str) -> str:
    """merge, push, delete or format when a short message asks for just that and doesn't say of what, else ''."""
    t = text.strip()
    if len(t) > _SHORT or _NAMES_ONE.search(t):
        return ""
    kind = next((k for k, rx in _KINDS if rx.search(t)), "")
    return "" if kind == "format" and (_NO.search(t) or (t.endswith("?") and not _POLITE.match(t))) else kind


def _out(args: list[str], cwd: Path, limit: float = 5) -> str:
    try:  # stdin is the panel's message stream: a child must never read it
        r = subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=limit)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout if r.returncode == 0 else ""


def _prs(root: Path) -> dict[int, tuple[str, str]] | None:
    """number -> (head branch, title) of the open PRs, or None when gh can't say (offline, not signed in)."""
    if not shutil.which("gh"):
        return None
    try:
        rows = json.loads(_out(["gh", "pr", "list", "--limit", "100", "--json", "number,headRefName,title"], root) or "null")
        return None if rows is None else {int(r["number"]): (r["headRefName"], r["title"]) for r in rows}
    except (ValueError, KeyError, TypeError):
        return None


def _branches(root: Path, talk: str) -> list[str]:
    """Branches with work main doesn't have: the one checked out here, then those the chat named."""
    base = next((b for b in _BASES if _out(["git", "rev-parse", "-q", "--verify", b], root)), "")
    if not base:
        return []
    refs = _out(["git", "for-each-ref", "--no-merged", base, "--format=%(refname:short)", "refs/heads",
                 "refs/remotes/origin"], root).split()
    ref = {r.removeprefix("origin/"): r for r in reversed(refs)}  # the local one wins
    here = _out(["git", "branch", "--show-current"], root).strip()
    # a one-word name ("test") is only a branch when the chat wrote it as code
    named = [n for n in ref if re.search(rf"(?<![\w/.-]){re.escape(n)}(?![\w/-])" if re.search("[/-]", n) else f"`{re.escape(n)}`", talk)]
    tree = _out(["git", "rev-parse", f"{base}^{{tree}}"], root).strip()
    return [n for n in dict.fromkeys([here, *named]) if n in ref and n not in ("main", "master", "HEAD")
            and _out(["git", "merge-tree", "--write-tree", base, ref[n]], root).strip() != tree]  # squash-merged already


def _drives(root: Path) -> list[tuple[str, str]]:
    """USB and other removable drives, as lsblk names them (Linux; elsewhere none, so nothing is asked)."""
    try:
        rows = json.loads(_out(["lsblk", "-J", "-d", "-o", "PATH,SIZE,VENDOR,MODEL,RM,TRAN,TYPE"], root) or "{}")["blockdevices"]
    except (ValueError, KeyError):
        return []
    return [(" ".join(str(r.get(k) or "").strip() for k in ("vendor", "model", "size")).strip(), str(r.get("path"))) for r in rows
            if r.get("type") == "disk" and (str(r.get("rm")).lower() in ("true", "1") or r.get("tran") == "usb")]


def options(kind: str, text: str, talk: str, root: Path) -> list[tuple[str, str]]:
    """What `kind` could apply to here, as (name, detail), from git, gh and lsblk. `talk` is the recent chat."""
    if kind == "format":
        return _drives(root)
    pr_only, branch_only = (re.search(rf"\b(?:{w})\b", text, re.I) for w in ("pr|pull request", "branch"))
    branches = [] if re.search(r"\bfile\b", text, re.I) else _branches(root, talk)
    if kind == "delete":
        paths = [] if branch_only else [p for p in dict.fromkeys(re.findall(r"`([\w./-]+)`", talk)) if (root / p).is_file()]
        return [(p, "file") for p in paths] + [(b, "branch") for b in branches]
    numbers = [int(n) for n in dict.fromkeys(_PR.findall(talk))]
    dirty = [] if kind == "push" or pr_only or branch_only else \
        [ln[3:] for ln in _out(["git", "status", "--porcelain"], root).splitlines()]
    if len(numbers) + len(branches) + bool(dirty) < 2:
        return [("", "")]  # at most one thing: no need to ask GitHub which PRs are open
    prs = _prs(root)
    if prs is None:  # can't tell a PR from its own branch: count one kind only
        found = [(f"PR {n}", "") for n in numbers] or [(b, "branch") for b in branches]
    else:
        mine = [n for n, (head, _) in prs.items() if n in numbers or head in branches]
        heads = {prs[n][0] for n in mine}
        found = [(f"PR {n}: {prs[n][1]}", prs[n][0]) for n in mine]
        if kind == "push" or not pr_only:
            found += [(b, "branch") for b in branches if b not in heads]
    if dirty:
        found.append(("Uncommitted changes", ", ".join(dirty[:3]) + (" …" if len(dirty) > 3 else "")))
    return found


def _label(option: tuple[str, str]) -> str:
    return f"{option[0]} ({option[1]})" if option[1] else option[0]


def choose(text: str, talk: str, root: Path, ask) -> tuple[str, bool]:
    """(the request, True), with the person's pick added when it could mean more than one thing here. (What to tell
    them, False) when they didn't pick: nothing may start. `ask` shows a question, with the options to pick from, and returns the typed answer or an option's number."""
    kind = kind_of(text) if switches.on("CHOOSE") else ""
    found = options(kind, text, talk, root) if kind else []
    words = {w.lower() for w in re.findall(r"\w+", text)} - _EMPTY - {"usb", "drive", "disk", "stick", "format"}
    if len(found) < 2 or sum(bool(words & set(re.findall(r"\w+", _label(o).lower()))) for o in found) == 1:
        return text, True
    found = found[:4]
    listed = "\n".join(f"{i}. {o}" for i, o in enumerate([*map(_label, found), "Something else"], 1))
    pick = {"options": [{"name": n, "detail": d} for n, d in found], "other": f"What should I {kind}?"}  # the panel's card
    answer = str(ask(f"“{text.strip()}” fits more than one thing here.\nWhich one?\n{listed}", pick) or "").strip()
    if answer.startswith("(no answer"):  # no terminal to ask on: go on as before
        return text, True
    m = re.fullmatch(r"#?(\d)\W*", answer)
    if m and 1 <= int(m[1]) <= len(found):
        return f"{text}\n\n(Asked which one, the person picked: {_label(found[int(m[1]) - 1])})", True
    if m or answer.lower() == "something else":
        answer = str(ask(pick["other"]) or "").strip()
    if not answer or _NOTHING.fullmatch(answer):
        return f"Nothing started. Tell me which one you mean:\n{listed}", False
    return f"{text}\n\n(Asked which one, the person said: {answer})", True
