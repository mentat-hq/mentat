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

import re
import shlex
import subprocess
import tempfile
from pathlib import Path

SUMMARY_MAX = 300     # characters of summary prose
BULLET_MAX = 160      # characters per bullet
BULLETS_MAX = 6
TITLE_MAX = 72

EXAMPLE = """Example (title, then body):
--title "Dots rail: round active dot instead of a square"
--body "The active dot looked square at 1x in VS Code. It is now an 8px circle in the spice colour.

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
_ATTRIB = re.compile(r"^\s*(?:_?Generated with mentat.*|🤖.*|Co-Authored-By:.*)$", re.I)
_TEST_HEAD = re.compile(r"\b(test(?:s|ed|ing)?|checks?|verif\w*|how .*(?:tested|checked))\b", re.I)
_FILLER = re.compile(r"^(?:this|the)\s+(?:pr|pull request|change|commit)\s+(\w+)\s+", re.I)
_VAGUE_TITLES = {"update", "updates", "fix", "fixes", "changes", "update files", "fix bug", "wip", "misc",
                 "improvements", "fix issue", "update code"}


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
        if _CLOSES.fullmatch(line.strip().rstrip(".")) or _ATTRIB.match(line):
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
        r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def base_ref(root: Path, base: str = "") -> str:
    for ref in ([f"origin/{base}", base] if base else []) + ["origin/main", "origin/master", "main", "master"]:
        if _git(root, "rev-parse", "--verify", "--quiet", ref):
            return ref
    return ""


def diff_facts(root: Path, base: str = "") -> dict:
    """{files: [(path, added, removed)], added, removed, commits: [subject], branch} for HEAD against the base."""
    ref = base_ref(root, base)
    rng = f"{ref}...HEAD" if ref else "HEAD~1..HEAD"
    files = []
    for ln in _git(root, "diff", "--numstat", rng).splitlines():
        a, r, p = (ln.split("\t", 2) + ["", "", ""])[:3]
        files.append((p, int(a) if a.isdigit() else 0, int(r) if r.isdigit() else 0))
    log_rng = f"{ref}..HEAD" if ref else "HEAD~1..HEAD"
    return {"files": files, "added": sum(f[1] for f in files), "removed": sum(f[2] for f in files),
            "commits": [c for c in _git(root, "log", "--format=%s%n%b", log_rng).splitlines() if c.strip()],
            "branch": _git(root, "rev-parse", "--abbrev-ref", "HEAD")}


def issue_refs(*texts: str) -> list[int]:
    """Issues a change closes: `closes/fixes/resolves #N` in the request, commits or the model's text."""
    found: set[int] = set()
    for t in texts:
        for m in _CLOSES.finditer(t or ""):
            found |= {int(n) for n in re.findall(r"\d+", m.group(1))}
    return sorted(found)


# Test/check commands whose results go into "How it was tested" (matched on the command the model ran).
_CHECK_CMD = re.compile(r"\b(pytest|unittest|npm (?:run )?(?:test|lint|typecheck|build)|yarn test|pnpm test|"
                        r"node --check|webcheck|vscode-real-check|uicheck|go test|cargo test|cargo check|ruff|"
                        r"mypy|tsc|eslint|compileall|py_compile|make (?:test|check))\b")
_RESULT_LINE = re.compile(r"(\d+ (?:passed|failed|error)[^\n]*|PASS[^\n]*|FAIL[^\n]*|\d+/\d+ passed[^\n]*|"
                          r"All checks passed[^\n]*|ok\b[^\n]*)", re.I)


def check_label(command: str) -> str:
    """The check a command runs, '' if it isn't one. Used as the key so a re-run replaces the older result."""
    c = re.sub(r"\s+", " ", command.strip())
    m = _CHECK_CMD.search(c)
    if not m or "gh pr" in c:
        return ""
    seg = next((s.strip() for s in re.split(r"&&|;|\|\|", c) if _CHECK_CMD.search(s)), c)
    seg = re.sub(r"^(?:cd \S+ )", "", seg).split(" | ")[0].split(" 2>")[0].strip()
    return seg[:90]


def check_result(output: str) -> tuple[bool, str]:
    """(passed, one result line) from run_command's output ("exit code 0\\n..." or "FAILED (exit code N)")."""
    ok = output.startswith("exit code 0")
    lines = [ln.strip(" =") for ln in output.splitlines()[1:] if ln.strip()]
    hits = [m.group(1).strip(" =") for ln in lines for m in [_RESULT_LINE.search(ln)] if m]
    line = hits[-1] if hits else ("OK" if ok else output.split("\n", 1)[0])
    return ok, line[:100]


# ---------- the template ----------

_TEST_WORDS = re.compile(r"\b(?:tests?|checks?|test suite|pytest|CI)\b[^.]{0,40}\b(?:pass(?:es|ed)?|green|succeed\w*)\b|"
                         r"\bverified\b|\bconfirmed\b|\btested\b", re.I)
WHY_SENTENCES = 2


def why_text(summary: str) -> str:
    """The model's part of the PR: a short why, at most 2 sentences. Claims about tests go: "How it was tested"
    holds the real results (Dec 18 review, item 3: a PR text claimed a case its code didn't handle)."""
    sents = [x for x in re.split(r"(?<=[.!?])\s+", (summary or "").strip()) if x and not _TEST_WORDS.search(x)]
    return " ".join(sents[:WHY_SENTENCES])


def _mentions(bullet: str, path: str) -> bool:
    p = Path(path)
    low = bullet.lower()
    return path.lower() in low or p.name.lower() in low or (len(p.stem) > 3 and re.search(
        rf"(?<![\w-]){re.escape(p.stem.lower())}(?![\w-])", low) is not None)


def changed_bullets(bullets: list[str], files: list) -> list[str]:
    """"What changed" from the diff: one line per changed file (git's numbers), with the model's bullets that
    name that file nested under it. With one file, every bullet is about it. Bullets that name no changed file
    are dropped: the list is the diff, not the model's account of it."""
    out = []
    used: set[int] = set()
    for path, a, r in files[:8]:
        notes = [i for i, b in enumerate(bullets) if i not in used and (len(files) == 1 or _mentions(b, path))]
        used.update(notes)
        out.append(f"`{path}` (+{a} −{r})" + "".join(f"\n  - {bullets[i]}" for i in notes[:3]))
    if len(files) > 8:
        out.append(f"and {len(files) - 8} more files")
    return out


def compose(title: str, parts: dict, facts: dict, checks: dict, issues: list[int], attribution: str = "") -> str:
    """The PR body. checks: {command label: (passed, result line)}. The model's text is only the why and notes
    on the changed files; what changed and how it was tested come from git and the checks that really ran."""
    out = [why_text(parts["summary"]) or parts["summary"].strip()]
    files = facts.get("files") or []
    bullets = changed_bullets(parts["bullets"], files) if files else parts["bullets"]
    out += ["", "## What changed"] + [f"- {b}" for b in bullets]
    if files:
        out.append(f"- Total: {len(files)} file{'s' if len(files) != 1 else ''} "
                   f"(+{facts.get('added', 0)} −{facts.get('removed', 0)})")
    out += ["", "## How it was tested"]
    if checks:
        out += [f"- `{cmd}`: {line if ok else 'FAILED: ' + line}" for cmd, (ok, line) in checks.items()]
    else:
        out.append("- Not tested: no tests or checks ran in this task.")
    if issues:
        out += ["", " ".join(f"Closes #{n}." for n in issues)]
    if attribution:
        out += ["", attribution]
    return "\n".join(out).strip() + "\n"


def tidy_title(title: str) -> str:
    t = re.sub(r"\s+", " ", (title or "").strip().strip("\"'")).rstrip(".")
    t = _FILLER.sub(lambda m: m.group(1)[:1].upper() + m.group(1)[1:] + " ", t)
    return t[:1].upper() + t[1:]


# ---------- applying it to `gh pr create` ----------

_GH_CREATE = re.compile(r"\bgh\s+pr\s+create\b")


def is_pr_create(command: str) -> bool:
    return bool(_GH_CREATE.search(command))


def rewrite_gh_create(command: str, root: Path, checks: dict, task_hint: str = "", attribution: str = "",
                      lenient: bool = False) -> tuple[str, str, str]:
    """(new command, body, error). error is a fix-it message for the model when the text is a wall or too thin
    (unless lenient: then it is cleaned up as well as possible). The body goes in a temp file (--body-file),
    so no shell quoting can break it."""
    m = _GH_CREATE.search(command)
    if not m:
        return command, "", ""
    start = command.rfind("&&", 0, m.start())
    head = command[:start + 2] + " " if start >= 0 else command[:m.start()]
    rest_end = min([i for i in (command.find("&&", m.end()), command.find(";", m.end()),
                                command.find("|", m.end())) if i >= 0] or [len(command)])
    seg, tail = command[m.start():rest_end], command[rest_end:]
    if "$(" in seg or "<<" in seg or "`" in seg:
        return command, "", ("pass the title and body as plain quoted strings (no $(...), heredoc or backticks).\n"
                             + EXAMPLE)
    try:
        words = shlex.split(seg)
    except ValueError as e:
        return command, "", f"the command doesn't parse ({e}).\n" + EXAMPLE
    title, body, keep, i = "", None, [], 3
    while i < len(words):
        w = words[i]
        key, _, val = w.partition("=")
        has_val = bool(_) and key.startswith("--")
        nxt = val if has_val else (words[i + 1] if i + 1 < len(words) else "")
        step = 1 if has_val else 2
        if key in ("--title", "-t"):
            title = nxt
        elif key in ("--body", "-b"):
            body = nxt
        elif key in ("--body-file", "-F"):
            try:
                body = (Path(nxt) if Path(nxt).is_absolute() else root / nxt).read_text(errors="replace")
            except OSError:
                return command, "", f"can't read the body file {nxt}.\n" + EXAMPLE
        elif key in ("--fill", "-f", "--fill-first", "--fill-verbose", "--web", "-w"):
            step = 1  # the harness writes the text: drop these
        else:
            keep.append(w)
            step = 1
        i += step
    parts = split_body(body or "")
    title = tidy_title(title)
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
    facts = diff_facts(root)
    issues = sorted(set(parts["closes"]) | set(issue_refs(task_hint, facts["branch"].replace("-", " "),
                                                          *facts["commits"])))
    text = compose(title, parts, facts, checks, issues, attribution)
    fd, path = tempfile.mkstemp(prefix="mentat-pr-", suffix=".md")
    with open(fd, "w") as fh:
        fh.write(text)
    new = " ".join(["gh", "pr", "create", "--title", shlex.quote(title), "--body-file", shlex.quote(path)]
                   + [shlex.quote(w) for w in keep])
    return head + new + tail, text, ""
