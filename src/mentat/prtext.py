"""Pull request text written by the harness, not left to the model's taste.

Small models write PR descriptions like "This PR fixes the dots style to ensure proper alignment." (PR 126):
one vague sentence, no tests, no issue link. Claude's read: a short summary, what changed as bullets, how it
was checked with real results, and "Closes #N". So the harness owns the layout and the facts:

- the model gives only a title, a 1-3 sentence summary and 2-6 bullets (`wall_problems` rejects anything else),
- the harness adds the diff stat (git), the checks it saw run in this task (`Workspace.checks_seen`, with their
  real result lines) and the issues it closes (from the request, the branch, commits and the model's text),
- `compose` lays it out in one fixed template.

`rewrite_gh_create` applies this to a `gh pr create` command before it runs.
"""

from __future__ import annotations

import atexit
import os
import re
import shlex
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from . import sietch

SUMMARY_MAX = 300     # characters of summary prose
BULLET_MAX = 160      # characters per bullet
BULLETS_MAX = 6
TITLE_MAX = 72

EXAMPLE = """Example (title, then body):
--title "Dots rail: round active dot instead of a square"
--body "The active dot looked square at 1x in Firefox. It is now an 8px circle in the spice colour.

- panel.css: active dot is an 8px circle, no box-shadow ring
- uicheck recipe rail-styles asserts the width, height and radius
Closes #134"
Only the summary and bullets: mentat adds How it was tested, the files changed and the attribution."""

PR_HINT = ("\nPull requests: `gh pr create --title \"<the specific change, under 72 chars>\" --body \"<body>\"`. The body "
           "is only a 1-3 sentence summary, a blank line, then 2-6 short bullets of what changed and why: no headings, "
           "no test claims. mentat adds the test results, files changed and issue links. Example body: \"The active dot "
           "looked square at 1x. It is now an 8px spice circle.\\n\\n- panel.css: 8px circle, no box-shadow ring\\n- "
           "rail-styles recipe asserts its size and radius\"")

_BULLET = re.compile(r"^\s*(?:[-*•+]|\d+[.)])\s+(.*\S)\s*$")
_HEADING = re.compile(r"^\s*(?:#{1,6}\s+|\*\*[^*]+\*\*:?\s*$|[A-Z][A-Za-z /]{2,30}:\s*$)")
_CLOSES = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s*:?\s*((?:#\d+[,\s]*(?:and\s+)?)+)", re.I)
_REFS = re.compile(r"\b(?:refs?|related\s+to)\s*:?\s*((?:#\d+[,\s]*(?:and\s+)?)+)", re.I)
_LEFT_ON = re.compile(r"\bleft\s+on\s+#(\d+)\s*:\s*([^\n]+)", re.I)
_ATTRIB = re.compile(r"^\s*(?:_?Generated with mentat.*|🤖.*|Co-Authored-By:.*)$", re.I)
_TEST_HEAD = re.compile(r"\b(test(?:s|ed|ing)?|checks?|verif\w*|how .*(?:tested|checked))\b", re.I)
_FILLER = re.compile(r"^(?:this|the)\s+(?:pr|pull request|change|commit)\s+(\w+)\s+", re.I)
_VAGUE_TITLES = {"update", "updates", "fix", "fixes", "changes", "update files", "fix bug", "wip", "misc",
                 "improvements", "fix issue", "update code"}
_GENERIC_STEMS = {"init", "__init__", "main", "test", "tests", "index", "config", "utils", "helpers", "types"}


def _sentences(text: str) -> int:
    return len([s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s])


def split_body(body: str) -> dict:
    """The model's body as {summary, bullets, closes, extra}: prose before the bullets is the summary, list
    items are bullets, `Closes #N` lines become issue numbers, headings/attribution/test sections are dropped
    (test results come from the harness). `extra` is any other prose (counted by wall_problems)."""
    summary: list[str] = []
    bullets: list[str] = []
    extra: list[str] = []
    closes: list[int] = []
    in_tests = False
    for raw in (body or "").replace("\\n", "\n").splitlines():
        line = raw.rstrip()
        for m in _CLOSES.finditer(line):
            closes += [int(n) for n in re.findall(r"\d+", m.group(1))]
        stripped_line = line.strip().rstrip(".")
        if (_CLOSES.fullmatch(stripped_line) or _REFS.fullmatch(stripped_line)
                or _LEFT_ON.fullmatch(line.strip()) or _ATTRIB.match(line)):
            continue
        if _HEADING.match(line):
            in_tests = bool(_TEST_HEAD.search(line))
            continue
        if in_tests or not line.strip():
            if not line.strip() and summary and not bullets:
                summary.append("")  # paragraph break
            continue
        m = _BULLET.match(line)
        if m:
            bullets.append(m.group(1).strip())
        elif bullets and raw.startswith(("  ", "\t")):
            bullets[-1] += " " + line.strip()  # wrapped bullet
        elif not bullets:
            summary.append(line.strip())
        else:
            extra.append(line.strip())
    paras = [p.strip() for p in " ".join(x if x else "\n" for x in summary).split("\n") if p.strip()]
    first = paras[0] if paras else ""
    extra = paras[1:] + extra
    first = _FILLER.sub(lambda m: m.group(1)[:1].upper() + m.group(1)[1:] + " ", first)
    return {"summary": first, "bullets": bullets, "closes": sorted(set(closes)), "extra": extra}


def wall_problems(title: str, parts: dict) -> list[str]:
    """What makes this PR text a wall or too thin, as short fix instructions. [] = fine."""
    out = []
    t = (title or "").strip()
    if not t:
        out.append("the title is empty")
    elif len(t) > TITLE_MAX:
        out.append(f"the title is {len(t)} characters (max {TITLE_MAX})")
    elif t.lower().rstrip(".") in _VAGUE_TITLES or len(t.split()) < 3:
        out.append("the title is too vague: say what changed, e.g. \"Dots rail: round active dot\"")
    s = parts["summary"]
    if not s:
        out.append("there is no summary sentence before the bullets")
    elif len(s) > SUMMARY_MAX or _sentences(s) > 3:
        out.append(f"the summary is {len(s)} characters / {_sentences(s)} sentences (max {SUMMARY_MAX} and 3)")
    if sum(len(x) for x in parts["extra"]) > 200:
        out.append("there is more prose after the summary: keep one short paragraph, then bullets")
    b = parts["bullets"]
    if len(b) < 2:
        out.append("give 2-6 bullets of what changed (file or behaviour, and why)")
    elif len(b) > BULLETS_MAX:
        out.append(f"{len(b)} bullets (max {BULLETS_MAX}): merge the small ones")
    long = [i + 1 for i, x in enumerate(b) if len(x) > BULLET_MAX]
    if long:
        out.append(f"bullet {', '.join(map(str, long))} is over {BULLET_MAX} characters")
    return out


# ---------- facts the harness gathers ----------

def _git(root: Path, *args: str) -> str:
    try:
        r = subprocess.run(sietch.git_words(args, root), cwd=root, capture_output=True, text=True, errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def base_ref(root: Path, base: str = "") -> str:
    """What HEAD is compared with: the branch asked for, else the remote's default branch, else main or master."""
    default = _git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    for ref in ([f"origin/{base}", base] if base else []) + ([default] if default else []) + ["origin/main", "origin/master", "main", "master"]:
        if _git(root, "rev-parse", "--verify", "--quiet", ref):
            return ref
    return ""


_HUNK_SYM = re.compile(r"(?:async\s+)?(?:def|class|function)\s+([A-Za-z_]\w*)|(?:const|let|var)\s+([A-Za-z_]\w*)\s*=")
_DEBUG_ADD = re.compile(r"\b(?:console\.log|breakpoint)\s*\(")


def _diff_symbols(diff_text: str) -> dict[str, list[str]]:
    """Extract modified symbol names per file from `git diff -U0` hunk headers."""
    syms: dict[str, list[str]] = {}
    cur = ""
    for ln in diff_text.splitlines():
        if ln.startswith("+++ b/"):
            cur = ln[6:].strip()
        elif ln.startswith("@@") and cur:
            parts = ln.split("@@", 2)
            ctx = parts[2].strip() if len(parts) >= 3 else ""
            if not ctx:
                continue
            m = _HUNK_SYM.search(ctx)
            if m:
                name = m.group(1) or m.group(2)
                lst = syms.setdefault(cur, [])
                if name and name not in lst and len(lst) < 4:
                    lst.append(name)
    return syms


def debug_artifacts(root: Path, base: str = "") -> list[str]:
    """Return `path: marker` entries for added `console.log(` or `breakpoint(` in non-test source files."""
    ref = base_ref(root, base)
    rng = f"{ref}...HEAD" if ref else "HEAD~1..HEAD"
    diff_text = _git(root, "diff", "-U0", rng)
    found: list[str] = []
    cur = ""
    for ln in diff_text.splitlines():
        if ln.startswith("+++ b/"):
            cur = ln[6:].strip()
            continue
        if not cur or not ln.startswith("+") or ln.startswith("+++"):
            continue
        low = cur.lower()
        if low.startswith("tests/") or "/tests/" in low or Path(cur).name.startswith("test_") or low.endswith((".md", ".json")):
            continue
        m = _DEBUG_ADD.search(ln[1:])
        if m:
            entry = f"{cur}: {m.group(0).strip()}"
            if entry not in found:
                found.append(entry)
    return found


def diff_facts(root: Path, base: str = "") -> dict:
    """{files: [(path, added, removed)], added, removed, commits: [subject], branch, symbols} for HEAD against base."""
    ref = base_ref(root, base)
    rng = f"{ref}...HEAD" if ref else "HEAD~1..HEAD"
    files = []
    for ln in _git(root, "diff", "--numstat", rng).splitlines():
        a, r, p = (ln.split("\t", 2) + ["", "", ""])[:3]
        files.append((p, int(a) if a.isdigit() else 0, int(r) if r.isdigit() else 0))
    log_rng = f"{ref}..HEAD" if ref else "HEAD~1..HEAD"
    symbols = _diff_symbols(_git(root, "diff", "-U0", rng))
    return {"files": files, "added": sum(f[1] for f in files), "removed": sum(f[2] for f in files),
            "commits": [c for c in _git(root, "log", "--format=%s%n%b", log_rng).splitlines() if c.strip()],
            "branch": _git(root, "rev-parse", "--abbrev-ref", "HEAD"),
            "symbols": symbols}


def issue_refs(*texts: str) -> list[int]:
    """Issues a change closes: `closes/fixes/resolves #N` in the request, commits or the model's text."""
    found: set[int] = set()
    for t in texts:
        for m in _CLOSES.finditer(t or ""):
            found |= {int(n) for n in re.findall(r"\d+", m.group(1))}
    return sorted(found)


_NAMED = re.compile(r"(?:(?<![\w/.-])|(?<=issues/)|(?<=issue-))#?(\d+)\b", re.I)   # "#12", "issue 12", "issues/12"; not "issue12/"


def extract_issue_meta(*texts: str) -> tuple[list[int], list[int], dict[int, str]]:
    """Extract (closes, refs_only, left_on_by_issue) across title, body, task_hint, branch and commits."""
    closes: set[int] = set()
    refs: set[int] = set()
    left_on: dict[int, str] = {}
    for t in texts:
        s = (t or "").replace("\\n", "\n")
        for m in _CLOSES.finditer(s):
            closes |= {int(n) for n in re.findall(r"\d+", m.group(1))}
        for m in _REFS.finditer(s):
            refs |= {int(n) for n in re.findall(r"\d+", m.group(1))}
        for m in _LEFT_ON.finditer(s):
            n = int(m.group(1))
            val = m.group(2).strip().rstrip(".")
            if val:
                left_on[n] = val
    return sorted(closes), sorted(refs - closes), left_on


def strip_issue_links(text: str) -> str:
    """Remove `Closes/Fixes/Resolves/Refs #N` and `Left on #N: ...` fragments (e.g. leaked into a PR title)."""
    s = _LEFT_ON.sub("", text or "")
    s = re.sub(r"\(\s*" + _CLOSES.pattern + r"\s*\)", "", s, flags=re.I)
    s = re.sub(r"\(\s*" + _REFS.pattern + r"\s*\)", "", s, flags=re.I)
    s = _CLOSES.sub("", s)
    s = _REFS.sub("", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = s.strip(" .:-–—;,")
    while (s.endswith("(") and s.count("(") > s.count(")")) or (s.endswith("[") and s.count("[") > s.count("]")):
        s = s[:-1].rstrip(" .:-–—;,")
    return s


# Test/check commands whose results go into "How it was tested" (anchored to executable verbs).
_NON_CHECK_VERBS = {
    "grep", "egrep", "fgrep", "rg", "ag", "ls", "find", "cat", "head", "tail", "git",
    "echo", "printf", "sed", "awk", "wc", "stat", "file", "which", "type", "gh",
}
_ANCHORED_CHECK = re.compile(
    r"^(?:(?:[A-Z_][A-Z0-9_]*=\S+\s+)*)"
    r"(?:(?:timeout\s+(?:-\S+\s+)*\S+\s+)*)"
    r"(?:(?:(?:\S*/)?uv\s+run\s+(?:--\S+(?:\s+\S+)?\s+)*|(?:\S*/)?python(?:\d+(?:\.\d+)*)?\s+-m\s+|(?:\S*/)?npx\s+)*)"
    r"(?:(?:\S*/)?(?:pytest|unittest|ruff|mypy|tsc|eslint|webcheck|uicheck)|"
    r"npm\s+(?:run\s+)?(?:test|lint|typecheck|build)|yarn\s+test|pnpm\s+test|"
    r"(?:\S*/)?node\s+(?:--check|\S*(?:webcheck|uicheck)\S*)|"
    r"go\s+test|cargo\s+(?:test|check)|compileall|py_compile|"
    r"make\s+(?:test|check)|(?:bash\s+|sh\s+|\./)?scripts/prepush\.sh)\b"
)
_ASKS_ABOUT = re.compile(r"\s(?:--version|--help|-V|-h|--co|--collect-only|--fixtures|--markers|--setup-plan|--setup-only|--cache-show)(?=\s|$)")   # about the tool or its tests: nothing is checked
_RESULT_LINE = re.compile(r"(\d+ (?:passed|failed|error)[^\n]*|(?-i:\b(?:PASS|FAIL)(?:ED)?\b)[^\n]*|\d+/\d+ passed[^\n]*|"
                          r"All checks passed[^\n]*|(?:^|(?<=\s))ok(?:\s|$)(?![\"'|])[^\n]*)", re.I)

_COMMIT_LINE = re.compile(r"\[(?:detached HEAD|\S+) (?:\(root-commit\) )?[0-9a-f]{7,40}\] ")   # git's own: "[fix/failure 1a2b3c4] Title"


def _split_check_segments(command: str) -> list[str]:
    """Split a shell command on unquoted &&, ||, ;, and newlines (ignoring quoted text like commit messages)."""
    segs: list[str] = []
    n = len(command)
    seg_start = 0
    in_s = in_d = esc = False
    i = 0
    while i < n:
        ch = command[i]
        if esc:
            esc = False
        elif not in_s and not in_d and ch == "#" and (i == 0 or command[i - 1] in " \t\n;&|<>()"):
            while i < n and command[i] != "\n":
                i += 1
            continue
        elif ch == "\\" and not in_s:
            esc = True
        elif ch == "'" and not in_d:
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif not in_s and not in_d:
            if command[i:i + 2] in ("&&", "||"):
                segs.append(command[seg_start:i])
                i += 2
                seg_start = i
                continue
            if ch in (";", "\n"):
                segs.append(command[seg_start:i])
                i += 1
                seg_start = i
                continue
        i += 1
    segs.append(command[seg_start:n])
    return segs


def check_labels(command: str) -> list[str]:
    """The checks a command runs. Anchored to executable verbs (excludes grep/ls/git/etc.)."""
    raw = (command or "").strip()
    if not raw or "gh pr" in raw:
        return []
    found = []
    for raw_seg in _split_check_segments(raw):
        stripped = raw_seg.strip()
        if not stripped or stripped.startswith("#"):
            continue
        norm = re.sub(r"\s+", " ", stripped.replace("\\\n", " ")).strip()
        seg = re.sub(r"^(?:cd \S+ )", "", norm).split(" | ")[0].split(" 2>")[0].strip()
        if not seg:
            continue
        verb = Path(seg.split()[0]).name
        if verb in _NON_CHECK_VERBS:
            continue
        if _ANCHORED_CHECK.match(seg) and not _ASKS_ABOUT.search(seg):
            found.append(seg[:300])
    return found


def check_label(command: str) -> str:
    """The check a command runs, the first of several. '' for none."""
    return next(iter(check_labels(command)), "")


# A failure in a check's own words, a line each. A pipe ends with the exit code of its last command, so
# `pytest | tail -5` says 0 whatever the tests did (Dec 28: "FAILED (failures=7, errors=4)" was kept as passed).
_RED_LINE = re.compile(
    r"^(?:=*[ \t]*(?:\d+ [a-z]+, )*[1-9]\d* (?:failed|errors?)\b[^\n]*\bin \d[\d.]*s\b.*"  # pytest
    r"|FAILED \(.*"                                # unittest
    r"|[ \t]*--- FAIL: .*|FAIL(?:[ \t].*)?|test result: FAILED.*"                                # go, cargo
    r"|[ \t]*(?:Tests|Test Suites|Test Files):?\s+[1-9]\d* failed.*|[#ℹ] fail [1-9]\d*|[ \t]*[1-9]\d* failing"  # jest, vitest, node, mocha
    r"|Found [1-9]\d* errors?(?:\.| in \d.*| \(\d+ fixed, [1-9]\d* remaining\)\.?)"      # ruff, mypy
    r"|.*\berror TS\d+: .*|.*✖ \d+ problems? \([1-9]\d* errors?.*|make(?:\[\d+\])?: \*\*\* .*|prepush: FAIL: .*)$", re.M)  # tsc, eslint
# Signs of one, when the last line of the tests is cut off or never came. Tests that pass may print such lines too.
_RED_SIGN = re.compile(
    r"^(?:(?:FAILED|ERROR) \S+(?:\.py|::)\S*(?: - .*)?|\S+::\S+ (?:FAILED|ERROR)\b.*"
    r"|\S+\.py:\d+: (?:\w+\.)*(?:\w*(?:Error|Exception)|Failed)|(?:FAIL|ERROR): \S+ \(.*|npm (?:ERR!|error) .*"
    r"|ERROR: (?:file or directory not found|not found|usage): .*|(?:\S*/)?python[\d.]*: (?:No module named|can't open file) .*"
    r"|(?:\S*/)?(?:ba|da|z)?sh: .*not found)$", re.M)
_CRASH = re.compile(r"^(?:[\w.]+\.)?\w*(?:Error|Exception)\b(?::.*)?$")   # as the last line: the check itself broke off
_NO_TESTS = re.compile(r"^=*[ \t]*(?:Ran 0 tests|no tests ran|collected 0 items)\b.*", re.M)
_ALL_WELL = re.compile(r"^=*[ \t]*[1-9]\d* passed\b.*\bin \d|^Ran [1-9]\d* tests? in .*\n+OK\b|^test result: ok|^ok[ \t]+\S+[ \t]+[\d.(]"
                       r"|^[ \t]*Tests:?[ \t]+(?:\d+ (?:skipped|todo), )*[1-9]\d* passed|^[#ℹ] fail 0$|^[ \t]*[1-9]\d* passing\b", re.M)
_GREEN_LINE = re.compile(r"\b[1-9]\d* passed\b|^Ran [1-9]\d* tests? in |^OK\b|^ok\s|^PASS\b|^test result: ok", re.M)
UNSEEN = "RESULT NOT SEEN: the command cut off how the tests ended"
_REFUSED = re.compile(r"error: (?:\[[\w-]+\] )?NOT RUN\b")
_SAYS_SO = re.compile(r"\b(?:pytest|unittest|go test|cargo test)\b")   # these always end with a line on how it went


def red_line(output: str) -> str:
    """The last line in a check's output that says it failed or tested nothing, "" when there is none."""
    body = output.partition("\n")[2].rstrip()
    red = _RED_LINE.findall(body)
    if not red and not _ALL_WELL.search(body):
        last = body.rsplit("\n", 1)[-1]
        red = _NO_TESTS.findall(body) or _RED_SIGN.findall(body) or [last] * bool(_CRASH.match(last))
    return red[-1].strip(" =") if red else ""


def check_result(output: str, alone: bool = False) -> tuple[bool, str]:
    """(passed, one result line) from run_command's output ("exit code 0\\n..." or "FAILED (exit code N)").
    alone: nothing in the command could hide the check's own exit code, so 0 stands whatever the tests print."""
    ok = output.startswith("exit code 0")
    if ok and not alone and (red := red_line(output)):
        return False, red[:100]
    lines = [ln.strip(" =") for ln in output.splitlines()[1:] if ln.strip() and not _COMMIT_LINE.match(ln)]
    hits = [m.group(1).strip(" =") for ln in lines for m in [_RESULT_LINE.search(ln)] if m]
    line = hits[-1] if hits else ("OK" if ok else output.split("\n", 1)[0])
    return ok, line[:100]


# A label of check_label that runs tests: `ruff check src tests` only has them in its path.
_TESTS = re.compile(r"\b(?:pytest|unittest|(?:go|cargo|yarn|pnpm|npm(?: run)?) test|make (?:test|check)|prepush\.sh)\b")
_PREPUSH_OK = re.compile(r"^prepush: (?:ok$|docs-only push, )", re.M)


def hides_exit(command: str) -> bool:
    """Can the command end well after failed tests? With a pipe, `||`, `;` or `&` after them, or `||` before (they may never run)."""
    bare = re.sub(r"\\.|'[^'\n]*'|\"(?:\\.|[^\"\\\n])*\"", "Q", re.sub(r"(?:\\\n|[ \t])+", " ", command.strip()))
    tests = _TESTS.search(bare)
    before, after = (bare[:tests.start()], bare[tests.start():]) if tests else ("", bare)
    return "||" in before or re.search(r"[|;\n]|(?<![&>])&(?![&>])", after) is not None


def check_seen(command: str, output: str) -> tuple[bool | None, str]:
    """check_result for the action log: None when nobody can know. mentat refused the command, the tool isn't there, `pytest | head -5` cut the
    last line off, or `pytest | grep FAILED` found nothing and grep's own exit code stands for the tests."""
    first, _, body = output.partition("\n")
    if _REFUSED.match(first):
        return None, "NOT RUN: mentat refused the command"
    if not _GREEN_LINE.search(body) and not _RED_LINE.search(body) and not _RED_SIGN.search(_NEVER_RAN.sub("", body)) and (gone := _NEVER_RAN.search(body)):
        return None, "NOT RUN: " + gone.group(0)[:90]
    masked = hides_exit(command)
    ok, line = check_result(output, alone=not masked)
    quiet = ok or not body.strip() and re.search(r"\|\s*[ef]?grep\b", command)
    if masked and quiet and _SAYS_SO.search(check_label(command)) and not _GREEN_LINE.search(body):
        return None, UNSEEN
    return ok, line


def test_labels(command: str) -> list[str]:
    return [label for label in check_labels(command) if _TESTS.search(label)]


def check_proven(command: str, output: str) -> tuple[bool | None, str]:
    """check_seen for what a merge waits for. An exit code that nothing can hide decides alone. Behind a pipe, tests count as
    passed only when each run's own last line says so: running them again costs less than merging failed ones."""
    if not hides_exit(command):
        return check_result(output, alone=True)
    green, line = check_seen(command, output)
    body = output.partition("\n")[2]
    needed = [_PREPUSH_OK if "prepush.sh" in label else _ALL_WELL for label in test_labels(command)]
    if green and any(len(rx.findall(body)) < needed.count(rx) for rx in needed):
        return None, UNSEEN
    return green, line


_LEAD = re.compile(r"^\s*(?:[A-Z_][A-Z0-9_]*=\S+\s+|(?:time|uv\s+run|timeout\s+\S+)\s+)*")   # what may stand before a program
_SCRIPT_RUN = re.compile(r"(?:(?:\S*/)?(?:python[\d.]*|Rscript|node|bun|ruby|perl|php|julia|bash|sh)\s+(?:-(?!m\b|c\b|e\b|n\b|-check\b)[^\s;|&]+\s+)*|\./)"
                         r"[\"']?((?:[\w.-]*/)*[\w-]+\.\w+)(?=[\"'\s;|&)]|$)")


_NEVER_RAN = re.compile(r"^(?:\S*/)?(?:python[\d.]*: No module named \S+|(?:ba|da|z)?sh: .*not found)$", re.M)


_BROKE = re.compile(r"Traceback \(most recent call last\)|^\S+: error: |^Execution halted|^\s+at .*:\d+:\d+\)?$|^\w*Error\b.*:", re.M)


def scripts_run(command: str, output: str) -> list[str]:
    """Names of the script files that a command ran without an error. `python a.py | head` ends well when a.py breaks off,
    so its words count too."""
    body = output.partition("\n")[2]
    if not body.strip() or _BROKE.search(body) or red_line(output) or re.search(r"\|\|\s*true|\s(?:--help|-h|--version)(?=\s|$)", command):
        return []   # no output: `2>/dev/null` may have hidden why
    found = [m.group(1) for seg in _split_check_segments(command) for m in [_SCRIPT_RUN.match(_LEAD.sub("", seg))] if m]
    return list(dict.fromkeys(Path(f).name for f in found))


def passed(action: dict) -> bool | None:
    """How the check of one action went, None when its output didn't show it."""
    return action["passed"] if "passed" in action else action.get("status") == "ok"


# ---------- the template ----------

_TEST_WORDS = re.compile(r"\b(?:tests?|checks?|test suite|pytest|CI)\b[^.]{0,40}\b(?:pass(?:es|ed)?|green|succeed\w*)\b|"
                         r"\bverified\b|\bconfirmed\b|\btested\b", re.I)
WHY_SENTENCES = 2


def why_text(summary: str) -> str:
    """The model's part of the PR: a short why, at most 2 sentences. Claims about tests go: "How it was tested"
    holds the real results (Dec 18 review, item 3: a PR text claimed a case its code didn't handle)."""
    sents = [x for x in re.split(r"(?<=[.!?])\s+", (summary or "").strip()) if x and not _TEST_WORDS.search(x)]
    return " ".join(sents[:WHY_SENTENCES])


def _is_dotpath(path: str) -> bool:
    return any(part.startswith(".") for part in Path(path).parts)


def _mentions_exact(bullet: str, path: str) -> bool:
    p = Path(path)
    low = bullet.lower()
    if path.lower() in low:
        return True
    if _is_dotpath(path):
        return False
    return p.name.lower() in low


def _mentions_stem(bullet: str, path: str) -> bool:
    if _is_dotpath(path):
        return False
    p = Path(path)
    stem = p.stem.lower()
    if len(stem) <= 3 or stem in _GENERIC_STEMS:
        return False
    return re.search(rf"(?<![\w-]){re.escape(stem)}(?![\w-])", bullet.lower()) is not None


def changed_bullets(bullets: list[str], files: list, symbols: dict | None = None) -> list[str]:
    """"What changed" from the diff: one line per changed file (git's numbers), with the model's bullets that
    name that file nested under it (two-pass: full path/filename before stems; dotfiles never match by stem)."""
    shown = files[:8]
    by_idx: list[list[int]] = [[] for _ in shown]
    used: set[int] = set()
    if len(shown) == 1:
        by_idx[0] = list(range(len(bullets)))
        used.update(by_idx[0])
    else:
        for fi, (path, _, _) in enumerate(shown):
            notes = [i for i, b in enumerate(bullets) if i not in used and _mentions_exact(b, path)]
            by_idx[fi].extend(notes)
            used.update(notes)
        for fi, (path, _, _) in enumerate(shown):
            notes = [i for i, b in enumerate(bullets) if i not in used and _mentions_stem(b, path)]
            by_idx[fi].extend(notes)
            used.update(notes)
    out = []
    for fi, (path, a, r) in enumerate(shown):
        syms = (symbols or {}).get(path) or []
        sym_str = " (" + ", ".join(f"`{s}`" for s in syms[:4]) + ")" if syms else ""
        out.append(f"`{path}` (+{a} −{r}){sym_str}" + "".join(f"\n  - {bullets[i]}" for i in by_idx[fi][:3]))
    if len(files) > 8:
        out.append(f"and {len(files) - 8} more files")
    return out


def compose(title: str, parts: dict, facts: dict, checks: dict, issues: list[int], attribution: str = "", *,
            refs: list[int] | None = None, left_on: dict[int, str] | None = None,
            not_run: list[str] | None = None) -> str:
    """The PR body. checks: {command label: (passed, result line)}. The model's text is only the why and notes
    on the changed files; what changed and how it was tested come from git and the checks that really ran."""
    out = [why_text(parts["summary"]) or parts["summary"].strip()]
    files = facts.get("files") or []
    bullets = changed_bullets(parts["bullets"], files, facts.get("symbols")) if files else parts["bullets"]
    out += ["", "## What changed"] + [f"- {b}" for b in bullets]
    if files:
        out.append(f"- Total: {len(files)} file{'s' if len(files) != 1 else ''} "
                   f"(+{facts.get('added', 0)} −{facts.get('removed', 0)})")
    out += ["", "## How it was tested"]
    if checks:
        out += [f"- `{cmd}`: {line if ok else 'FAILED: ' + line}" for cmd, (ok, line) in checks.items()]
    else:
        out.append("- Not tested: no tests or checks ran in this task.")
    if not_run:
        out.append(f"- Not run: {', '.join(not_run)}")
    issue_lines: list[str] = []
    if issues:
        issue_lines.append(" ".join(f"Closes #{n}." for n in issues))
    closed_set = set(issues)
    ref_only = [n for n in (refs or []) if n not in closed_set]
    if ref_only:
        issue_lines.append(" ".join(f"Refs #{n}." for n in ref_only))
    for n, txt in sorted((left_on or {}).items()):
        if n not in closed_set:
            issue_lines.append(f"Left on #{n}: {txt}")
    if issue_lines:
        out += ["", "## Issue"] + issue_lines
    if attribution:
        out += ["", attribution]
    return "\n".join(out).strip() + "\n"


def tidy_title(title: str) -> str:
    t = strip_issue_links(title or "")
    t = re.sub(r"\s+", " ", t.strip().strip("\"'")).rstrip(".")
    t = _FILLER.sub(lambda m: m.group(1)[:1].upper() + m.group(1)[1:] + " ", t)
    return t[:1].upper() + t[1:]


# ---------- applying it to `gh pr create` ----------

def _gh_create_span(command: str) -> tuple[int, int] | None:
    """Locate an unquoted `gh pr create` shell segment as (start, end), ignoring quoted strings like commit messages."""
    spans: list[tuple[int, int]] = []
    n = len(command)
    seg_start = 0
    in_s = in_d = esc = False
    i = 0
    while i < n:
        ch = command[i]
        if esc:
            esc = False
        elif not in_s and not in_d and ch == "#" and (i == 0 or command[i - 1] in " \t\n;&|<>()"):
            while i < n and command[i] != "\n":
                i += 1
            continue
        elif ch == "\\" and not in_s:
            esc = True
        elif ch == "'" and not in_d:
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif not in_s and not in_d:
            if command[i:i + 2] in ("&&", "||"):
                spans.append((seg_start, i))
                i += 2
                seg_start = i
                continue
            if ch in (";", "|", "\n"):
                spans.append((seg_start, i))
                i += 1
                seg_start = i
                continue
        i += 1
    spans.append((seg_start, n))
    for s, e in spans:
        raw = command[s:e]
        stripped = raw.lstrip()
        if not stripped:
            continue
        lead = len(raw) - len(stripped)
        try:
            words = shlex.split(stripped)
        except ValueError:
            words = stripped.split()
        idx = 0
        while idx < len(words) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[idx]):
            idx += 1
        if words[idx:idx + 3] == ["gh", "pr", "create"]:
            return s + lead, e
    return None


def gh_create_at(command: str) -> int:
    """Where the `gh pr create` segment starts."""
    return (_gh_create_span(command) or (0, 0))[0]


def is_pr_create(command: str) -> bool:
    return _gh_create_span(command) is not None


def _extract_labels(keep: list[str]) -> set[str]:
    labels: set[str] = set()
    i = 0
    while i < len(keep):
        w = keep[i]
        if w.startswith(("--label=", "-l=")):
            labels |= {x.strip().lower() for x in w.split("=", 1)[1].split(",") if x.strip()}
        elif w in ("--label", "-l") and i + 1 < len(keep):
            labels |= {x.strip().lower() for x in keep[i + 1].split(",") if x.strip()}
            i += 1
        i += 1
    return labels


def create_base(command: str) -> str:
    """The branch that a `gh pr create` command names with --base or -B, '' if none."""
    span = _gh_create_span(command)
    try:
        words = shlex.split(command[span[0]:span[1]]) if span else []
    except ValueError:
        return ""
    base = ""
    for w, nxt in zip(words, [*words[1:], ""]):
        if w in ("--base", "-B"):
            base = nxt
        elif w.startswith("--base="):
            base = w[7:]
        elif w.startswith("-B"):
            base = w[2:].removeprefix("=")
    return base


OWN_BODY_FILES: set[str] = set()  # harness-owned temp files created by rewrite_gh_create (trusted by approvals)
_BAD_ISSUE_FLAGS = {"--close", "--closes", "--fix", "--fixes", "--issue"}
_ATEXIT_REGISTERED = False


def cleanup_body_file(path: str) -> None:
    """Unlink a harness-owned PR body temp file and drop it from OWN_BODY_FILES."""
    try:
        os.unlink(path)
    except OSError:
        pass
    OWN_BODY_FILES.discard(path)


def _cleanup_body_files() -> None:
    """Remove any harness-owned PR body temp files still tracked in OWN_BODY_FILES."""
    for path in list(OWN_BODY_FILES):
        cleanup_body_file(path)


_TAKES_VALUE = set("-a -B -H -l -m -p -r -R -T --assignee --base --head --label --milestone --project --reviewer --repo --template --recover".split())


def _apart(word: str) -> list[str]:
    """`-dFbody.md` as gh reads it: -d, -F, body.md."""
    m = re.fullmatch(r"-([defw]*)(?:([aBbFHlmpRrTt])=?(.*))?", word, re.S)
    return [*(f"-{c}" for c in m[1]), *(x for x in (m[2] and f"-{m[2]}", m[3]) if x)] if m and len(word) > 2 else [word]


def rewrite_gh_create(command: str, root: Path, checks: dict, task_hint: str = "", attribution: str = "",
                      lenient: bool = False, *, require_issue: bool = False, looked_up: str = "",
                      opens: Callable[[Path], str | None] | None = None) -> tuple[str, str, str]:
    """(new command, body, error). error is a fix-it message for the model when the text is a wall or too thin
    (unless lenient: then it is cleaned up as well as possible). The body goes in a temp file (--body-file),
    so no shell quoting can break it. `opens`: reads a body file, None when it may not."""
    span = _gh_create_span(command)
    if not span:
        return command, "", ""
    seg_start, seg_end = span
    head, seg, tail = command[:seg_start], command[seg_start:seg_end], command[seg_end:]
    if "$(" in seg or "<<" in seg or "`" in seg:
        return command, "", ("pass the title and body as plain quoted strings (no $(...), heredoc or backticks).\n"
                             + EXAMPLE)
    try:
        words = shlex.split(seg)
    except ValueError as e:
        return command, "", f"the command doesn't parse ({e}).\n" + EXAMPLE
    raw_title, body, keep, flag_closes, i = "", None, [], [], 3
    while i < len(words):
        words[i:i + 1] = _apart(words[i])
        w = words[i]
        key, _, val = w.partition("=")
        has_val = bool(_) and key.startswith("--")
        nxt = val if has_val else (words[i + 1] if i + 1 < len(words) else "")
        step = 1 if has_val else 2
        if key in ("--title", "-t"):
            raw_title = nxt
        elif key in ("--body", "-b"):
            body = nxt
        elif key in ("--body-file", "-F"):
            try:
                body = opens(root / nxt) if opens is not None else (root / nxt).read_text(errors="replace")
                if body is None:
                    return command, "", f"{nxt} can't be the body file: only a plain text file of this project can. Pass the text with --body.\n" + EXAMPLE
            except (OSError, ValueError):
                return command, "", f"can't read the body file {nxt}.\n" + EXAMPLE
        elif key in _BAD_ISSUE_FLAGS:
            # gh pr create has no --close/--fix/--issue flag: harvest issue numbers into Closes #N and drop the flag.
            if not has_val and nxt.startswith("-"):
                step = 1
            else:
                flag_closes.extend(int(m) for m in re.findall(r"\d+", nxt))
        elif key in ("--fill", "-f", "--fill-first", "--fill-verbose", "--web", "-w"):
            step = 1  # the harness writes the text: drop these
        elif key in _TAKES_VALUE and not has_val:
            keep += words[i:i + 2]
        else:
            keep.append(w)
            step = 1
        i += step
    parts = split_body(body or "")
    title = tidy_title(raw_title)
    problems = wall_problems(title, parts)
    if problems and not lenient:
        return command, "", ("PR NOT OPENED: " + "; ".join(problems) + ".\n" + EXAMPLE)
    if problems:  # second try: clean up rather than loop
        s = parts["summary"]
        if len(s) > SUMMARY_MAX:
            cut = s[:SUMMARY_MAX]
            parts["summary"] = cut[:cut.rfind(". ") + 1] if ". " in cut else cut.rsplit(" ", 1)[0] + "…"
        parts["bullets"] = [b if len(b) <= BULLET_MAX else b[:BULLET_MAX - 1].rsplit(" ", 1)[0] + "…"
                            for b in parts["bullets"]][:BULLETS_MAX]
        title = title[:TITLE_MAX]
        if not parts["summary"]:
            parts["summary"] = title + "."
    facts = diff_facts(root, create_base(command))
    closes, refs, left_on = extract_issue_meta(raw_title, body or "", task_hint,
                                               facts["branch"].replace("-", " "), *facts["commits"])
    issues = sorted(set(parts["closes"]) | set(closes) | set(flag_closes))
    labels = _extract_labels(keep)
    if require_issue and task_hint:   # #311: a worker took the number out of the name of its folder
        known = {int(n) for n in _NAMED.findall(f"{task_hint}\n{looked_up}") + re.findall(r"\d+", facts["branch"])}
        own_closes, own_refs, _ = extract_issue_meta(raw_title, body or "")
        made_up = [n for n in [*parts["closes"], *own_closes, *flag_closes, *own_refs] if n not in known]
        if made_up:
            return command, "", (f"PR NOT OPENED: nobody named issue #{made_up[0]} in this task. Take it out of the "
                                 "title and body. If the task has no issue, pass --label no-issue.")
    if require_issue and "no-issue" not in labels:
        if not issues and not refs:
            return command, "", ("PR NOT OPENED: missing issue link. Add 'Closes #N' or 'Refs #N' (with "
                                 "'Left on #N: ...') to the body, or pass --label no-issue.")
        if not issues and refs and not any(n in left_on for n in refs):
            return command, "", ("PR NOT OPENED: a 'Refs #N' PR must include a 'Left on #N: ...' line "
                                 "describing what remains.")
    if facts.get("branch", "").startswith("mentat/") and "needs-review" not in labels:
        keep += ["--label", "needs-review"]
    text = compose(title, parts, facts, checks, issues, attribution,
                   refs=refs, left_on=left_on)
    global _ATEXIT_REGISTERED
    fd, path = tempfile.mkstemp(prefix="mentat-pr-", suffix=".md")
    with open(fd, "w") as fh:
        fh.write(text)
    OWN_BODY_FILES.add(path)
    if not _ATEXIT_REGISTERED:
        atexit.register(_cleanup_body_files)
        _ATEXIT_REGISTERED = True
    new = " ".join(["gh", "pr", "create", "--title", shlex.quote(title), "--body-file", shlex.quote(path)]
                   + [shlex.quote(w) for w in keep])
    return head + new + tail, text, ""
