"""Worker reports built from facts, not from the model's prose (Dec 18 review, item 3: "claims are computed").

gemma's reports said "pushed" with the commit still local, "tests pass" when none ran, and "started a worker"
when none did. A note after the claim (`(mentat check: ...)`, #136) still left the false sentence first. So the
harness now writes what happened from its own records, below the model's text:

- what changed: the files this task edited, with +/- lines measured on disk against their state before the task,
- edits mentat undid because they broke something (edittx),
- checks: each test/lint command the task ran and its real result,
- git: commits, push state from git itself (`@{u}..HEAD`), the PR link from `gh pr create`'s output, auto-merge,
- answers about data: the lines of the chart tool as they are (erg/tool.py). The model's own text under them goes (Dec 30: 3 of its
  14 held a false claim, the lines none), unless the task did other work as well, or only a script of its own could answer,
- removed claims: a sentence claiming a push, commit, PR, merge or passing tests that no record backs is dropped
  and named, so the person sees it was taken out.

The rest of the model's text stays whole, tables and code too. Cutting it to three sentences after an edit lost
right answers (Dec 26: "which tool is worst? save the script" came back without the tool).
"""

from __future__ import annotations

import difflib
import os
import re
import subprocess
from pathlib import Path

from . import links, prtext, sietch
from .erg import jslpy
from .cmdrules import GIT
from .replytext import sentences, split_keep

FILES_SHOWN = 8
CHARTS_SHOWN = 2  # answers about data: the newest search and the newest control chart, else the newest other: those before them were steps on the way
OWN_P = "only the p values of the chart tool count"
SHORT = 3  # words of a reply that is the answer itself ("press P2"), so it stands above the data behind it
_CHANCE = r"\**\s*(?:0?[.,]\d+|[01](?:[.,]0+)?)\b(?![.,]\d)\**(?!\s*(?:%|°|[µnmc]?m\b|[kM]?Pa\b|m?bar\b|psi\b|k?N\b))"  # from 0 to 1 and no pressure
_P = rf"(?:\bp\s*[=<>≤≥≈]\s*{_CHANCE}|\b[pP][- ]?values?\s*(?:of|is|was|[=<>≤≥≈:])\s*(?:about\s*|only\s*)?[=<>≤≥≈]?\s*{_CHANCE})"
_P_VALUE = re.compile(_P)
_P_ASIDE = re.compile(rf"\s*\([^()]*{_P}[^()]*\)|(?:\s*[,;–—]\s*|\s+)(?:with|at)\s+(?:an?\s+)?{_P}|\s*[,;–—]\s*(?:an?\s+)?{_P}")  # it leaves a whole sentence behind
_STOP_LEAD = re.compile(r"^Stopped(?: after|:)[^\n]*")
_SCRIPT = r"\b(?:python[\d.]*|Rscript|node|awk|duckdb|sqlite3|uv run)\b"
_FILE = re.compile(r"(?<![\w./~-])[\w./~-]{1,200}\.(?:py|ipynb|r|jsl|sql|csv|tsv|parquet|xlsx?|docx|png|jpe?g|svg|pdf|html?|md|txt|json)\b", re.I)
_STEP = re.compile(r"^\s*\d+[.)]\s", re.M)
_CODE = re.compile(r"^(```(?:sql|python|py|r|jsl|bash|sh)\n.*?\n```)$", re.M | re.S | re.I)   # what the person asked for, such as a query
LEFT_OUT = "Left out: the model's own words about the data, which mentat can't check"
_SCRATCH = re.compile(r"(?:\A|\n\n)Removed scratch files the worker left: [^\n]*\Z")

_GIT_CLAIMS = [
    # (claim in the model's text, the record that must back it, why it's removed)
    (re.compile(r"\bpushed\b|^\W*(?:fixed and )?shipped\b", re.I), "pushed", "no `git push` succeeded"),
    (re.compile(r"\bcommitted\b|\bmade (?:a )?commits?\b", re.I), "committed", "no `git commit` succeeded"),
    (re.compile(r"\b(?:created|opened|raised)\b[^.\n]{0,40}\b(?:pull request|PR)\b|\bPR\b[^.\n]{0,20}\b(?:created|opened)\b",
                re.I), "pr", "no `gh pr create` succeeded"),
    (re.compile(r"\bmerged\b(?![^.\n]{0,40}\b(?:tables?|columns?|rows?|data\w*|sheets?|csvs?)\b)", re.I), "merged", "nothing was merged in this task"),
]
_TEST_CLAIM = re.compile(r"\b(?:all\s+)?(?:the\s+)?(?:tests?|checks?|test suite|pytest|build)\b(?:[^.\n]|\.(?=\w)){0,60}"
                         r"\b(?:pass(?:es|ed)?(?![ -]rate|/)|green|succeed(?:s|ed)?|work(?:s|ed)?)\b|\bverified\b|\bconfirmed\b",
                         re.I)
# A sentence is a claim only when it reports this task's own work as done: first person ("I pushed"), a bare
# report ("Pushed the branch", "All tests pass") or the work as subject ("The changes have been pushed"). Advice,
# plans, questions and negations ("You can push it", "I haven't pushed", "Should I merge?") are not claims.
_CLAIMANT = re.compile(r"\b(?:I|I've|I'd|we|we've)\b|(?:^|:\s)\W*(?:(?:all|the|both|every|each|full|whole|entire|existing|new|ran|fixed and|\d+)\s+){0,4}"
                       r"(?:pushed|shipped|committed|merged|created|opened|"
                       r"tests?|checks?|test suite|pytest|build|verified|confirmed)\b|\b(?:changes?|branch|commits?|fix|"
                       r"work|PR|pull request|code|tests?|checks?)\s+(?:has|have|was|were|is|are|all)\b", re.I)
_HEDGE = re.compile(r"\b(?:not|never|no|if|once|should|will|would|could|can|may|might|need|needs|please|"
                    r"let me know|earlier|previously)\b|n't\b|\bby\s+(?!the\b|mentat\b|me\b)\w+|\?\s*$", re.I)
_CONDITION = re.compile(r"\b(?:if|once|unless)\b|\?\s*$", re.I)   # makes the whole sentence no claim
_AHEAD = re.compile(r"\b(?:should|will|would|can|may|might|need|needs|please)\b", re.I)   # reaches into the clauses after it
_CLAUSE = re.compile(r"(,?\s+(?:and|but|so)\s+|;\s+|\s+[—–]\s+)")
# "The test passed for 412 lots" is an answer about the person's data, not a claim about this run.
_DATA = re.compile(r"\d\s*%|\d\s+(?:lots?|wafers?|dies?|rows?|units?|parts?|samples?|batch(?:es)?|records?)\b|\bcolumns?\b", re.I)
# What the person orders mentat to do with git: "fix it, then open a PR". Strict on purpose: a miss only means no extra
# line in the report, a false hit reports a finished job as unfinished and tells a worker to push (#1007).
_SOFT = (r"(?:and|then|please|also|now|ok|okay|just|finally|let's|lets|(?:can|could|would|will) you|"
         r"(?:want|need|like) you to|remember to|be sure to|make sure to)")
_ORDER = rf"(?:(?:^|[.,;:!\n])\s*(?:(?:[-*•]|\d+[.)])\s+)?(?:{_SOFT},?\s+)*|\b{_SOFT}\s+)"
_PR = (r"(?:pull request|PR)\b(?=\s*(?:$|[.,;:!?()\n]|(?:for|with|against|to|on|when|once|after|and|then|please|if|so|too|"
       r"now)\b))")
_THESE = r"(?:it|this|that|them|and|when|once|(?:the|your) (?:branch|changes?|commits?|fix|work|files?|result))\b"
_ASKS = {
    "pr": re.compile(rf"{_ORDER}(?P<v>open(?: up)?|create|make|raise|submit|send|file|put up)\s+"
                     rf"(?:(?:me|us|a|an|the|one|new|draft|small|separate|single)\s+){{0,3}}{_PR}|"
                     rf"\b(?P<w>as|I'd like|I want|give me)\s+(?:a|one)\s+(?:(?:new|draft|small|separate)\s+)?{_PR}|"
                     r"(?:^|[.,;:!\n])\s*(?P<x>(?:a )?(?:pull request|PR),? please)\b", re.I),
    "push": re.compile(rf"{_ORDER}(?:git\s+)?(?P<v>push)(?=\s*(?:$|[.,;!\n]|to (?!the (?:left|right))|{_THESE}))", re.I),
    "commit": re.compile(rf"{_ORDER}(?:git\s+)?(?P<v>commit)(?=\s*(?:$|[.,;!\n]|(?:on|with|everything|all of|what you)\b|"
                         rf"{_THESE}))|{_ORDER}(?P<w>make)\s+a\s+commit\b", re.I),
}
_FAR = ["", "commit", "push", "pr"]
_DENY = r"\b(?:don't|dont|do not|never|without|no|not|hold off on)\s+(?:\w+\s+){0,3}?"
_DENIED = {"pr": re.compile(_DENY + r"(?:pull request|PR)\b", re.I),
           "push": re.compile(_DENY + r"push(?:ing)?\b(?!\s+(?:\w+\s+)?to\s+(?:main|master)\b)", re.I),
           "commit": re.compile(_DENY + r"commit(?:ting)?\b(?!\s+(?:\w+\s+)?to\s+(?:main|master)\b)", re.I)}
# "I will push it myself", "before you push it", "did you push?": these name the act and don't order it.
_NOT_ME = re.compile(r"\b(?:I|we)(?:'ll|'d| will| shall| can| am going to)\b|"
                     r"\b(?:did|didn't|before|until|unless|whether|why|how|if|user|tries)\b", re.I)
_DONE_LEAD = re.compile(r"^(?:(?:all )?done|finished|completed)[.!](?:\s+|$)", re.I)
_HARNESS_LEAD = re.compile(r"^(?:NOT finished:[^\n]*?\)\.\s*|Plan check:[^\n]*?\.\s+|\(Stopped[^\n]*?\)\s*)")
_STEPS_LEAD = re.compile(r"^(?:Finished all \d+ plan steps\.|\*\*Not finished:\*\*)")
_URL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")
_ALL_TESTS = re.compile(r"\b(?:all|full|whole|entire|every|suite)\b", re.I)
_REAL_TESTS = re.compile(r"test|build|prepush|uicheck|\bmake check", re.I)   # a check that can back "tests pass"
_LOOKING = re.compile(r"\s*(?:cd|ls|pwd|git|mkdir|cp|mv|rm|chmod|touch|which|echo|cat|head|tail)\b|\s*$")   # shows that nothing was tried
_ELSEWHERE = re.compile(r"\b(?:CI|GitHub|workflow|pipeline|logs?|PR|pull request|run #?\d+)\b", re.I)   # whose tests: a run that a command looked at
_SAW = re.compile(r"\b(?:verified|confirmed)\b", re.I)
_NAMES_TESTS = re.compile(r"\b(?:tests?|pytest|build)\b", re.I)
_MARKER = re.compile(r"\s*(?:(?:[-*+]|\d+[.)])\s+|>\s*)*")   # what stands before a line's first sentence


def _git(root: Path, *args: str) -> tuple[int, str]:
    try:
        r = subprocess.run(sietch.git_words(args, root), cwd=root, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return 1, ""
    return r.returncode, r.stdout.strip()


def asked(request: str, before: str = "") -> str:
    """How far the person's words tell mentat to take the work: "pr", "push", "commit" or "". before: how far their
    earlier words did, for a "continue" or a message typed while the worker runs."""
    text = re.sub(r"```.*?```|`[^`]*`|\"[^\"\n]*\"|(?<!\w)'[^'\n]{12,}'|^\s*>.*$", " ", str(request or ""),
                  flags=re.S | re.M)
    parts = re.split(r"\n\s*\n", text.strip())
    text = "\n".join(parts if len(parts) < 3 else (parts[0], parts[-1]))  # a pasted issue or log sits in the middle
    far = _FAR.index(before)
    for kind, rx in _ASKS.items():
        for m in rx.finditer(text):
            at = next(m.start(g) for g, found in m.groupdict().items() if found)
            clause = re.split(r"[.,;!?\n]", text[:at])[-1]
            question = re.match(r"[^.!?\n]*\?", text[m.end():]) and not re.search(r"\byou\b|\bplease\b", clause, re.I)
            if not question and not _NOT_ME.search(clause):
                far = max(far, _FAR.index(kind))
    for kind, rx in _DENIED.items():
        if rx.search(text):
            far = min(far, _FAR.index(kind) - 1)
    return _FAR[far]


def missing(facts: dict) -> str:
    """The line for what the person asked for and no command did, "" when nothing is missing or the Git line says it."""
    want, g = facts.get("asked", ""), facts["git"]
    if want == "pr" and not g["prs"] and not g.get("pr_there"):
        return "PR: not opened" + ("" if g["commits"] or g["pushes"] else ", nothing pushed")
    if g["commits"] or g["pushes"] or g["prs"]:
        return ""
    return {"push": "Git: nothing pushed", "commit": "Git: the worker made no commit"}.get(want, "")


def _ok(actions: list[dict], rx: str) -> list[dict]:
    return [a for a in actions if a.get("kind") == "command" and a.get("status") == "ok"
            and re.search(rx, str(a.get("what", "")))]


def _branches(root: Path, actions: list[dict]) -> dict:
    """The branch and its commits that are only on this computer. In a chat with several projects: of those that git worked in."""
    of = links.of(root)
    worked = "\n".join(str(a.get("what", "")) for a in _ok(actions, GIT + r"\s+(?:commit|push)\b"))
    named = [p for name, p in of.items() if re.search(rf"(?:\bcd|\s-C)\s+[\"']?(?:\S*/)?{re.escape(name)}(?![\w.-])", worked)]
    names, upstream, unpushed = [], False, 0
    for project in named or list(of.values()) or [root]:
        code, branch = _git(project, "rev-parse", "--abbrev-ref", "HEAD")
        if code:
            continue
        names.append(branch)
        code, n = _git(project, "rev-list", "--count", "@{u}..HEAD")
        if code and of and _git(project, "remote")[1]:  # never pushed: with one project "not pushed" says it all, with several another one's push would hide it
            code, n = _git(project, "rev-list", "--count", "HEAD", "--not", "--remotes")
        upstream |= code == 0
        unpushed += int(n) if code == 0 and n.isdigit() else 0
    return {"branch": "`, `".join(dict.fromkeys(names)), "upstream": upstream, "unpushed": unpushed}


def _place(command: str) -> str | None:
    """The folder a command starts in, None when it may go on to another one."""
    if len(re.findall(r"\b(?:cd|pushd)\s", command)) > 1 or re.search(r"\bpushd\s|\(\s*cd\s|--(?:directory|project|rootdir)\b|\s-C\s", command):
        return None
    m = re.search(r"\bcd\s+(\S+)", command)
    return m.group(1) if m else ""


def _targets(label: str) -> list[str] | None:
    """What a pytest command tests, filters included, None when it is another command."""
    m = re.search(r"\bpytest\b(.*)", label)
    return sorted(w for w in re.sub(r"(-[km])\s+", r"\1=", m.group(1)).split() if w not in ("-q", "-v", "-vv", "-x", "-s", "2>&1")
                  and not w.startswith("--tb")) if m else None


def _again(before: tuple[str, str | None, str], now: tuple[str, str | None, str]) -> bool:
    """now is the failed run before once more: the same tests in the same folder, or all of them, and at least as many."""
    (a, there, red), (b, here, green) = before, now
    x, y = _targets(a), _targets(b)
    n = re.search(r"(\d+) passed", green)
    if x is None or y is None or here is None or there != here or not n or "deselected" in green:
        return False
    return (not y or x == y) and int(n.group(1)) >= max(1, sum(map(int, re.findall(r"(\d+) (?:passed|failed|errors?)\b", red))))


def gather(root: Path, actions: list[dict], undo: list[tuple[Path, str | None]] | None = None,
           reverts: list[dict] | None = None, asked: str = "") -> dict:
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
            rel = links.back(root.resolve(), p.resolve()).relative_to(root.resolve()).as_posix()
        except ValueError:
            rel = str(p)
        files.append({"path": rel, "added": add, "removed": rem, "created": old is None, "deleted": now is None})
    reverted = list(reverts or []) or [{"path": a.get("what"), "why": ""} for a in actions if a.get("kind") == "edit"
                                       and str(a.get("detail", "")).startswith("REVERTED")]
    checks: dict[str, tuple[bool, str]] = {}
    ran_in: dict[str, str | None] = {}
    not_run: dict[str, str] = {}   # mentat's own checks that could not run (#827), and test runs whose end was cut off
    for a in actions:
        if a.get("kind") != "command":
            continue
        what = str(a.get("what", ""))
        label = (what[len("check: "):] if what.startswith("check: ")
                 else (str(a.get("check") or "") or prtext.check_label(what)))
        if label and a.get("status") in ("ok", "failed", "timed out"):
            how = prtext.passed(a)
            if how is None:
                not_run[label] = str(a.get("result") or prtext.UNSEEN)
            else:
                line = str(a.get("result") or a.get("detail", ""))
                if how and not what.startswith("check: "):
                    checks = {k: v for k, v in checks.items() if v[0] or not _again((k, ran_in.get(k), v[1]), (label, _place(what), line))}
                    if label in checks and not checks[label][0] and _targets(label) is not None:   # the same words, but elsewhere or fewer tests
                        checks[f"{label} (before)"] = checks[label]
                checks[label] = (how, line)
                ran_in[label] = _place(what)
        elif what.startswith("check: ") and a.get("status") in ("declined", "unfinished"):
            not_run[label] = str(a.get("detail", ""))
    git = {"commits": len(_ok(actions, GIT + r"\s+commit\b")), "pushes": len(_ok(actions, GIT + r"\s+push\b")),
           "prs": [a.get("url") or "" for a in _ok(actions, r"\bgh\s+pr\s+create\b")],
           # gh refused a second one and named the one that is there
           "pr_there": [a["url"] for a in actions if a.get("url") and a.get("status") == "failed"],
           "auto_merge": bool(_ok(actions, r"\bgh\s+pr\s+merge\b.*--auto")),
           "merged": bool([a for a in _ok(actions, r"\b(?:gh\s+pr\s+merge|git\s+merge)\b") if "--auto" not in a["what"]]),
           "branch": "", "upstream": False, "unpushed": 0}
    git |= _branches(root, actions)
    ran = sum(1 for a in _ok(actions, r"\S") if not a["what"].startswith("check: ")
              and not all(_LOOKING.match(p) for p in re.split(r"&&|\|\|?|;", a["what"])))
    looked = bool(_ok(actions, r"\bgh\s+(?:run\s+(?:view|list|watch)|pr\s+(?:checks|view))\b|\b(?:cat|head|tail|grep|less)\s[^|;&]*\.log\b"))
    charts, searched = answers(actions)
    return {"asked": asked, "ran": ran, "looked": looked, "charts": charts, "searched": searched, "scripts": len(_ok(actions, _SCRIPT)), "root": root, "data": {Path(a["what"]).name for a in actions if a.get("kind") == "chart"}, "files": files, "reverted": reverted, "checks": checks, "git": git,
            "not_run": {k: v for k, v in not_run.items() if k not in checks}}


def answers(actions: list[dict]) -> tuple[list[str], bool]:
    """The chart tool's answers that the person gets to read, and whether the search over the whole file is one."""
    said = {a["lines"]: a for a in reversed(actions) if a.get("kind") == "chart" and a.get("lines")}   # the newest first
    first = [next((x for x in said if said[x].get(kind)), None) for kind in ("control", "why")]   # both are made because of the question; a look at one group comes after them
    asked = sorted((x for x in first if x), key=lambda x: actions.index(said[x]))
    rest = sorted((x for x in said if not said[x].get("why") and x not in asked), key=lambda x: not said[x].get("control"))   # an earlier control chart, then the newest
    return [*asked, *rest][:CHARTS_SHOWN], bool(first[1])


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
    if _TEST_CLAIM.search(sentence) and not _DATA.search(sentence):
        checks = facts["checks"]
        named = _NAMES_TESTS.search(sentence)
        if facts.get("not_run") and not any(ok and "test" in label for label, (ok, _) in checks.items()):
            return "how the tests ended was cut off (see Checks)" if prtext.UNSEEN in facts["not_run"].values() else "the tests did not run (see Checks)"
        if _ALL_TESTS.search(sentence) and any(d.startswith("NOT FINISHED") for d in facts.get("not_run", {}).values()):
            return "the run of all tests did not finish (see Checks)"
        if _ALL_TESTS.search(sentence) and any("failed in the full run" in line for _, line in checks.values()):
            return "some tests failed in the full run (see Checks)"
        if not all(ok for ok, _ in checks.values()):
            return "a check failed (see Checks)"
        if facts.get("looked") and _ELSEWHERE.search(sentence):
            return ""
        if facts.get("ran") and _SAW.search(sentence) and not named:
            return ""  # "verified by running the script": a command did run
        if not checks:
            return "no test or check ran in this task"
        if named and not any(_REAL_TESTS.search(label) for label in checks):
            return "only syntax or style checks ran (see Checks)"
    return ""


def _backed_part(sentence: str, facts: dict) -> tuple[str, list[tuple[str, str]]]:
    """(the sentence without the clauses that nothing backs, [(removed clause, reason)]), so that "CMP04 is worst, and all
    tests pass" keeps its answer."""
    bits = split_keep(_CLAUSE, sentence)   # clause, joint, clause, ...
    jsl, condition = facts.get("jsl"), _CONDITION.search(sentence)
    if condition and not jsl:
        return sentence, []
    kept, removed, gone = [], [], -2
    for i in range(0, len(bits), 2):
        before = "".join(bits[:i])
        reason = "" if condition else unbacked(bits[i], facts)
        if reason and (_AHEAD.search(before) or _HEDGE.search(before) and not _TEST_CLAIM.search(bits[i])):
            reason = ""   # "you can commit and push it", "I haven't committed it and pushed it"
        if jsl and not reason:
            bits[i], cut = jslpy.cut(bits[i], jsl, facts.get("jmp_asked", False))
            if cut or 0 <= gone == i - 2 and len(bits[i].split()) < 3 and not re.search(r"\d", bits[i]):   # "these same rows and values": the rest of it
                removed += [(cut, jslpy.NO_MATCH)] * bool(cut)
                if not cut or not bits[i].strip():
                    gone = i
                    continue
        if reason:
            removed.append((bits[i].strip(), reason))
        else:
            kept += [bits[i - 1] if i and kept else "", bits[i]]
    if not removed:
        return sentence, []
    said = "".join(kept).strip()
    if len(said.split()) < 3 and not re.search(r"\d", said):   # "Result" says nothing alone, "ETCH02" may be the answer
        return "", [(sentence.strip(), removed[0][1])]
    if not jsl or re.match(r"\w+(?![\w.])", said):   # limits.py keeps its name
        said = said[0].upper() + said[1:]
    if jsl and any(c.count(")") > c.count("(") for c, _ in removed):
        said += ")"
    return said if said[-1] in ".!?:" else said + ".", removed


def did_work(facts: dict) -> bool:
    g = facts["git"]
    return bool(facts["files"] or facts["reverted"] or g["commits"] or g["pushes"] or g["prs"] or g["auto_merge"])


def why(prose: str, facts: dict) -> tuple[str, list[tuple[str, str]]]:
    """(the model's text without claims that no record backs, [(removed sentence, reason)]). Tables and code stay as they are."""
    removed: list[tuple[str, str]] = []
    kept_lines = []
    fence = ""
    for line in str(prose or "").splitlines():
        mark = re.match(r"\s*(```+|~~~+)", line)
        if fence or mark or line.lstrip().startswith("|"):
            if mark and not fence:
                fence = mark.group(1)
            elif mark and mark.group(1).startswith(fence) and not line.strip().strip(fence[0]):
                fence = ""
            kept_lines.append(line)
            continue
        marker = _MARKER.match(line).group(0)
        parts = sentences(line[len(marker):])
        if facts.get("charts") and not facts.get("scripts"):   # no script of its own worked out another one
            told, parts = parts, [p for p in (_P_ASIDE.sub("", p) for p in parts) if not _P_VALUE.search(p)]
            if parts != told:
                line = marker + " ".join(parts)
            if len(parts) < len(told) and ("p = …", OWN_P) not in removed:
                removed.append(("p = …", OWN_P))
            if told and not parts:
                continue
        said = [_backed_part(p, facts) for p in parts]
        if facts.get("jsl"):   # "Does it match JMP? Yes."
            said = [(jslpy.NOT_COMPARED, cs) if cs and not p and i and jslpy.asks(parts[i - 1]) else (p, cs) for i, (p, cs) in enumerate(said)]
        if claims := [c for _, cs in said for c in cs]:
            removed += claims
            line = " ".join(p for p, _ in said if p)
            if not line:
                continue
            line = marker + line
        kept_lines.append(line)
    if fence:
        kept_lines.append(fence)  # or the facts below would stand inside the code
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept_lines)).strip(), removed


def data(facts: dict) -> str:
    """The answers of the chart tool, word for word. What stood in one block of lines becomes bullets, which replytext.tidy leaves alone."""
    out = []
    for answer in facts.get("charts") or []:
        for block in answer.split("\n\n"):
            rows = block.split("\n")
            out.append(block if block.startswith("|") or block == answer.split("\n\n")[0] else "\n".join(f"  {r}" if r.startswith("- ") else f"- {r}" for r in rows))
    return "\n\n".join(out)


def _only_data(text: str, facts: dict) -> bool:
    """The chart tool answered and the task did nothing else that only the model's text could tell, such as a plan in Ask mode. A script of its own beside the
    search looked at the same question again; without the search it may hold the only answer."""
    return bool(facts.get("charts")) and not (did_work(facts) or facts["checks"] or facts.get("plan") and len(_STEP.findall(text)) > 1) and bool(facts.get("searched") or not facts.get("scripts"))


def _made(sentence: str, facts: dict) -> bool:
    """Whether it names a file that a script of this run wrote."""
    named = [os.path.join(facts["root"], os.path.expanduser(f)) for f in _FILE.findall(sentence) if Path(f).name not in facts["data"]] if facts.get("scripts") else []
    return any(os.path.isfile(f) and os.path.getmtime(f) >= facts.get("since", 0) for f in named)


def _short_answer(text: str, facts: dict) -> bool:
    """Whether the text is a word or two that the lines name, so the answer itself."""
    named = {"yes", "no", "none", *re.findall(r"\w+", " ".join(ln for x in facts["charts"] for ln in x.splitlines()[1:] if ln.startswith("|")).lower())}
    return 0 < len(text.split()) <= SHORT and bool(named & set(re.findall(r"\w+", text.lower())))


def _said(text: str, facts: dict) -> tuple[str, bool]:
    """(what stays of the model's text under an answer about data, whether more than a word or two went). It keeps the short answer, code,
    the sentence about a file it made, and the question at its end, which the chat waits on."""
    gone = _SCRATCH.search(text)   # mentat's own line
    text = (text[:gone.start()] if gone else text).strip()
    kept = []
    lines = [] if (short := _short_answer(text, facts)) else _CODE.split(text)   # words, code, words, ...
    for n, part in enumerate(lines):
        if n % 2:
            kept.append(part)
            continue
        said = [s for ln in part.splitlines() for s in sentences(ln[len(_MARKER.match(ln).group(0)):])]
        kept += [s for i, s in enumerate(said) if _made(s, facts) or n == len(lines) - 1 and i == len(said) - 1 and s.endswith("?")]
    kept = [text] if short else kept
    left = len(text.split()) - sum(len(k.split()) for k in kept) > SHORT
    return "\n\n".join([*kept, *([gone.group(0).strip()] if gone else [])]), left


def _no_copy(text: str, facts: dict) -> str:
    """The model's text without lines of the chart tool, which it repeats all the same."""
    copied = {ln.strip() for answer in facts.get("charts") or [] for ln in answer.splitlines()}
    tails = tuple(answer.split("\n")[0] for answer in facts.get("charts") or [])  # its last sentences without the one that says which rows they cover
    copy = lambda ln: ln in copied or any(head.endswith(f". {ln}") for head in tails)
    return "\n".join(ln for ln in text.splitlines() if not ln.strip() or not copy(ln.strip(" -*")) and not copy(ln.strip()))


def heads(actions: list[dict]) -> list[str]:
    """What the chart tool has found in this request, a sentence each, for the next worker."""
    return list(dict.fromkeys(a["lines"].split("\n")[0] for a in actions if a.get("lines")))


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
    out += [f"PR: {url} (was already open)" for url in ([] if g["prs"] else g.get("pr_there", [])[:1])]
    if left := missing(facts):
        out.append(left)
    if facts.get("jsl"):
        out.append(jslpy.line(facts["jsl"]))
    for s, r in (removed or [])[:3]:
        out.append(f"Removed claim \"{_short(s, 60)}\": {r}")
    if len(removed or []) > 3:
        out.append(f"Removed claims: {len(removed) - 3} more like these")
    return out


def _python_came(text: str, facts: dict) -> bool:
    return any(f["path"].endswith((".py", ".ipynb")) and not f["deleted"] for f in facts["files"]) or bool(re.search(r"^\s*```(?:python|py)\b", text, re.M | re.I))


def report(prose: str, facts: dict) -> str:
    """The worker report the person reads: harness lead lines kept, then the model's text, then fact bullets."""
    text = str(prose or "").strip()
    if facts.get("jsl"):
        facts = facts | ({"jmp_asked": jslpy.asks(text)} if _python_came(text, facts) else {"jsl": None})
    if _STEPS_LEAD.match(text):
        # A step-by-step run: the harness wrote the head and the step notes are each worker's own report. Facts go
        # right under the head; the notes stay (they say what each step did), minus claims nothing backs.
        head, _, rest = text.partition("\n\n")
        notes, removed = why(_no_copy(rest, facts), facts)
        fb = bullets(facts, removed)
        return "\n\n".join(x for x in (head.strip(), "\n".join(f"- {b}" for b in fb), data(facts), notes) if x)
    m = _HARNESS_LEAD.match(text) or facts.get("charts") and _STOP_LEAD.match(text)
    lead = m.group(0).strip() if m else ""
    text = text[m.end():] if m else text
    if missing(facts):
        text = _DONE_LEAD.sub("", text)
    text, left = _said(_no_copy(text, facts), facts) if _only_data(text, facts) else (_no_copy(text, facts), False)
    w, removed = why(text, facts)
    fb, found = bullets(facts, removed) + [LEFT_OUT] * left, data(facts)
    if not fb and not removed and not found:
        return str(prose or "").strip()
    done = "Done." if did_work(facts) and not missing(facts) else ""
    # The panel shows only the start of a long text: what went wrong stands above it, the rest of the facts below.
    first = [b for b in fb if b == missing(facts) or b.startswith("Checks: ") and re.search(r"FAILED|NOT RUN|NOT FINISHED|NOT SEEN", b)
             or facts.get("jsl") and facts["jsl"].spots and b == jslpy.line(facts["jsl"])]
    top, body = ("\n".join(f"- {b}" for b in fb if (b in first) == up) for up in (True, False))
    if found:
        w = f"{w}\n\n{found}" if _short_answer(w, facts) else f"{found}\n\n{w}"
    return "\n\n".join(x for x in (lead, top, w.strip() or ("" if lead else done), body) if x)


def pr_url(result: str) -> str:
    m = _URL.search(result or "")
    return m.group(0) if m else ""
