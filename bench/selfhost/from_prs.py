"""Turn merged Claude and agy PRs into benchmark tasks (docs/self-hosting-benchmark.md, "Tasks from PRs").

    python3 bench/selfhost/from_prs.py                  # scan the last 60 merged claude/* and agy/* PRs
    python3 bench/selfhost/from_prs.py --pr 162,150     # just these
    python3 bench/selfhost/from_prs.py --limit 200 --dry-run

For each merged PR that changed tests/test_*.py (or, with --ui, a scripts/uicheck/recipes/*.json) and some code:
  base       the merge commit's parent (main just before the PR)
  hidden     the PR's test files, as merged (copied in after the agent finishes; tasks.py reads them from git);
             for --ui also its recipes and any scripts/uicheck/ changes (test infra, never scope)
  check      pytest on the tests that FAIL on base and PASS on the merge commit (fail-to-pass); with --ui also
             each recipe that fails on base and passes on the merge commit (headless, dark theme; needs Chromium,
             so those tasks carry "needs": ["chromium"]); none -> skipped
  reference  the merge commit itself (the PR's author solved it: Claude or agy)
  prompt     drafted from the linked issue (the problem, written before the fix), else the PR title;
             code blocks, file paths and "how" sentences are dropped so the solution doesn't leak

Results go to bench/selfhost/pr_tasks.json. A drafted prompt has "reviewed": false and is not run until a
person or agent reads it, rewrites anything that gives the fix away, and sets "reviewed": true. Reviewed
entries are never overwritten by a later scan.
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
OUT = HERE / "pr_tasks.json"
AUTHORS = {"claude/": "claude", "agy/": "agy"}
NOT_SCOPE = re.compile(r"(\.vsix$|^HANDOFF\.md$|^docs/|^README|\.md$|^bench/|^scripts/uicheck/|^scripts/mockups/)")
PYTEST = "uv run --group dev pytest -q -p no:cacheprovider"
RECIPE = re.compile(r"scripts/uicheck/recipes/[\w.-]+\.json$")
UICHECK = "node scripts/uicheck/run.mjs {} --theme dark"
EXT_STATIC = ["node --check vscode-extension/extension.js", "node scripts/webcheck.mjs vscode-extension/extension.js"]
PAGE_STATIC = ["node scripts/webcheck.mjs"]
UI_CODE = ("vscode-extension/", "src/mentat/page/", "ui/")  # the extension: commits before Dec 28 2026
NEW_SPLIT = "blind-heldout-v2"  # new tasks are unseen by tuning (handoff.d/heldout-split.md)


def ext_recipe(branch: str, present: set[str]) -> str | None:
    """The uicheck recipe whose name shares a word with the PR branch topic (agy/chat-dots -> chat*.json)."""
    words = {w for w in re.split(r"[^a-z0-9]+", branch.split("/", 1)[-1].lower()) if len(w) > 2}
    best = [(len(words & set(re.split(r"[^a-z0-9]+", Path(f).stem.lower()))), f)
            for f in sorted(present) if RECIPE.match(f)]
    best = [b for b in best if b[0]]
    return max(best)[1] if best else None


def run(cmd: list[str] | str, cwd: Path = REPO, timeout: int = 900) -> tuple[int, str]:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, shell=isinstance(cmd, str))
    return r.returncode, r.stdout + r.stderr


def git(*args: str, cwd: Path = REPO) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def merged_prs(limit: int, only: list[int] | None) -> list[dict]:
    fields = "number,title,body,headRefName,mergeCommit,closingIssuesReferences"
    if only:
        prs = [json.loads(run(["gh", "pr", "view", str(n), "--json", fields])[1]) for n in only]
    else:
        _, out = run(["gh", "pr", "list", "--state", "merged", "--limit", str(limit), "--json", fields])
        prs = json.loads(out)
    return [p for p in prs if p.get("mergeCommit") and any(p["headRefName"].startswith(k) for k in AUTHORS)]


def issue_text(n: int) -> tuple[str, str]:
    code, out = run(["gh", "issue", "view", str(n), "--json", "title,body"])
    if code:
        return "", ""
    d = json.loads(out)
    return d.get("title", ""), d.get("body", "") or ""


_HOW = re.compile(r"\b(fix(ed)? (by|is)|the fix|root cause|should (be changed|use)|instead of|replace|change .* to|"
                  r"patch|diff|we need to|solution|implement(ed)? by)\b", re.I)


def draft_prompt(pr: dict) -> tuple[str, str]:
    """(prompt, source). Problem statement only: the issue if there is one, else the PR title."""
    for ref in pr.get("closingIssuesReferences") or []:
        title, body = issue_text(ref["number"])
        if not title:
            continue
        body = re.sub(r"```.*?```", "", body, flags=re.S)                 # code and logs
        body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
        keep = []
        for ln in body.splitlines():
            s = ln.strip()
            if not s or s.startswith(("#", ">", "|", "_Requested by")) or _HOW.search(s):
                continue
            keep.append(s)
        text = " ".join(keep)
        text = re.sub(r"`?[\w./-]+\.(py|js|ts|css|html|json)(:\d+)?`?", "the code", text)  # no file pointers
        return (title.rstrip(".") + ". " + text)[:900].strip(), f"issue #{ref['number']}"
    return pr["title"].rstrip(".") + ".", "pr title"


def junit(path: Path) -> dict[str, str]:
    """test node id -> 'pass' | 'fail' | 'skip'. A file that fails to import shows as 'tests/x.py' -> 'broken'."""
    res: dict[str, str] = {}
    if not path.is_file():
        return res
    for tc in ET.parse(path).getroot().iter("testcase"):
        cls, name = tc.get("classname", ""), tc.get("name", "")
        tags = {c.tag for c in tc}
        if not cls:  # collection error: name is the module, e.g. tests.test_agent
            res[name.replace(".", "/") + ".py"] = "broken"
            continue
        parts = cls.split(".")
        n = next(i for i, x in enumerate(parts) if x.startswith("test_")) + 1
        nodeid = "/".join(parts[:n]) + ".py::" + "::".join(parts[n:] + [name])
        res[nodeid] = "fail" if tags & {"failure", "error"} else ("skip" if "skipped" in tags else "pass")
    return res


def fail_to_pass(merge: str, base: str, tests: list[str]) -> tuple[list[str], str]:
    with tempfile.TemporaryDirectory(prefix="mentat-prtask-") as tmp:
        clone = Path(tmp) / "c"
        git("clone", "-q", "--shared", str(REPO), str(clone))
        git("checkout", "-q", base, cwd=clone)
        git("checkout", "-q", merge, "--", *tests, cwd=clone)
        run(f"{PYTEST} --junitxml={tmp}/before.xml {' '.join(map(shlex.quote, tests))}", clone)
        before = junit(Path(tmp) / "before.xml")
        git("checkout", "-q", "-f", merge, cwd=clone)
        code, out = run(f"{PYTEST} --junitxml={tmp}/after.xml {' '.join(map(shlex.quote, tests))}", clone)
        after = junit(Path(tmp) / "after.xml")
    if code:
        return [], "tests fail on the merge commit itself:\n" + out[-800:]
    f2p = [k for k, v in after.items() if v == "pass" and
           (before.get(k) == "fail" or before.get(k.split("::")[0]) == "broken")]
    return sorted(f2p), f"{len(after)} tests, {len(f2p)} fail before and pass after"


def split_files(files: list[str], present: set[str], ui: bool) -> tuple[list[str], list[str], list[str], list[str]]:
    """(pytest files, uicheck recipes, other uicheck infra, scope) among a PR's changed files."""
    files = [f for f in files if f in present]
    tests = [f for f in files if re.match(r"tests/test_\w+\.py$", f)]
    recipes = [f for f in files if RECIPE.match(f)] if ui else []
    infra = [f for f in files if f.startswith("scripts/uicheck/") and f not in recipes] if recipes else []
    scope = [f for f in files if f not in tests and not NOT_SCOPE.search(f)]
    return tests, recipes, infra, scope


def ui_fail_to_pass(merge: str, base: str, recipes: list[str], infra: list[str]) -> tuple[list[str], str]:
    """Recipes that fail on base (with the PR's recipes and uicheck changes copied in) and pass on the merge."""
    def results(clone: Path) -> dict[str, bool]:
        return {r: run(UICHECK.format(shlex.quote(r)) + f" --out {shlex.quote(str(clone.parent / 'ui'))}",
                       clone, timeout=300)[0] == 0 for r in recipes}

    with tempfile.TemporaryDirectory(prefix="mentat-prtask-ui-") as tmp:
        clone = Path(tmp) / "c"
        git("clone", "-q", "--shared", str(REPO), str(clone))
        git("checkout", "-q", base, cwd=clone)
        git("checkout", "-q", merge, "--", *recipes, *infra, cwd=clone)
        before = results(clone)
        git("checkout", "-q", "-f", merge, cwd=clone)
        after = results(clone)
    f2p = [r for r in recipes if after[r] and not before[r]]
    return f2p, f"{len(recipes)} recipe(s), {len(f2p)} fail before and pass after"


def new_names(base: str, f2p: list[str], hidden: dict[str, str]) -> list[str]:
    """Names the fail-to-pass tests use that don't exist on base: the interface the prompt has to state."""
    src = "\n".join(git("show", f"{base}:{f}") for f in git("ls-tree", "-r", "--name-only", base, "src/mentat").split("\n")
                    if f.endswith(".py"))
    names: set[str] = set()
    for path, text in hidden.items():
        imported = [n.strip() for line in re.findall(r"^\s*from mentat[.\w]* import \(?([\w, ]+)", text, re.M)
                    for n in line.split(",") if n.strip()]
        objs = {n.split(" as ")[-1] for n in imported} | {"ws", "a", "o", "orch", "agent"}
        for test in {k.split("::")[1].split("[")[0] for k in f2p if k.startswith(path + "::")}:
            m = re.search(r"\ndef " + re.escape(test) + r"\(.*?(?=\n(?:def |class |@)|\Z)", text, re.S)
            body = m.group(0) if m else ""
            names |= {n for o, n in re.findall(r"\b(\w+)\.([A-Za-z_]\w+)\b", body) if o in objs}
            names |= {n.split(" as ")[0] for n in imported if re.search(r"\b" + n.split(" as ")[-1] + r"\b", body)}
    return sorted(n for n in names if not re.search(r"\b" + re.escape(n) + r"\b", src))


def make_task(pr: dict, ui: bool = False) -> tuple[dict | None, str]:
    merge = pr["mergeCommit"]["oid"]
    try:
        base = git("rev-parse", f"{merge}^1")
    except subprocess.CalledProcessError:
        return None, "merge commit not in this clone (git fetch origin main?)"
    files = [f for f in git("diff", "--name-only", base, merge).split("\n") if f]
    present = set(git("ls-tree", "-r", "--name-only", merge).split("\n"))
    tests, recipes, infra, scope = split_files(files, present, ui)
    if not tests and not recipes and any(f.startswith(UI_CODE) for f in scope):
        return ext_task(pr, base, merge, scope, present)
    if not tests and not recipes:
        return None, "no test file changed" + (" and no uicheck recipe" if ui else "")
    if not scope:
        return None, "no code changed"
    f2p, note = fail_to_pass(merge, base, tests) if tests else ([], "")
    ui_f2p, ui_note = ui_fail_to_pass(merge, base, recipes, infra) if recipes else ([], "")
    note = "; ".join(n for n in (note, ui_note) if n)
    if not f2p and not ui_f2p:
        return None, note
    prompt, source = draft_prompt(pr)
    hidden = {t: git("show", f"{merge}:{t}") + "\n" for t in tests + (recipes + infra if ui_f2p else [])}
    names = new_names(base, f2p, hidden) if f2p else []
    if names:
        prompt += " Use these names (tests call them): " + ", ".join(names) + "."
    author = next(v for k, v in AUTHORS.items() if pr["headRefName"].startswith(k))
    check = ([f"{PYTEST} " + " ".join(shlex.quote(t) for t in f2p)] if f2p else []) + \
        [UICHECK.format(shlex.quote(r)) for r in ui_f2p]
    task = {
        "id": f"pr{pr['number']}", "kind": "pr", "author": author, "pr": pr["number"], "title": pr["title"],
        "base": base, "reference_commit": merge, "scope": scope,
        "hidden_tests": sorted(hidden), "new_names": names, "check": check,
        "fail_to_pass": f2p + ui_f2p, "prompt": prompt, "prompt_source": source, "reviewed": False,
    }
    if ui_f2p:
        task["needs"] = ["chromium"]
    task["split"], task["heldout"] = NEW_SPLIT, True
    return task, note


def ext_task(pr: dict, base: str, merge: str, scope: list[str], present: set[str]) -> tuple[dict, str]:
    """A screen PR without tests: check with the matching uicheck recipe, else webcheck."""
    recipe = ext_recipe(pr["headRefName"], present)
    check = [UICHECK.format(shlex.quote(recipe))] if recipe else list(EXT_STATIC if "vscode-extension/extension.js" in present else PAGE_STATIC)
    prompt, source = draft_prompt(pr)
    task = {
        "id": f"pr{pr['number']}", "kind": "pr", "author": next(v for k, v in AUTHORS.items()
                                                             if pr["headRefName"].startswith(k)),
        "pr": pr["number"], "title": pr["title"], "base": base, "reference_commit": merge, "scope": scope,
        "hidden_tests": [recipe] if recipe else [], "new_names": [], "check": check,
        "fail_to_pass": [], "prompt": prompt, "prompt_source": source, "reviewed": False,
        "split": NEW_SPLIT, "heldout": True,
    }
    if recipe:
        task["needs"] = ["chromium"]
    return task, f"screen PR, check: {recipe or 'webcheck'} (not verified fail-to-pass)"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=60, help="merged PRs to scan (default 60)")
    ap.add_argument("--pr", help="comma-separated PR numbers instead of a scan")
    ap.add_argument("--max-files", type=int, default=12, help="skip PRs touching more code files (not 'scoped')")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--ui", action="store_true",
                    help="also take PRs whose uicheck recipes fail on base and pass on merge (needs node + Chromium)")
    a = ap.parse_args()
    have = {t["id"]: t for t in json.loads(OUT.read_text())} if OUT.is_file() else {}
    for pr in merged_prs(a.limit, [int(x) for x in a.pr.split(",")] if a.pr else None):
        tid = f"pr{pr['number']}"
        if have.get(tid, {}).get("reviewed"):
            print(f"keep  {tid}: reviewed")
            continue
        t, note = make_task(pr, ui=a.ui)
        if t and len(t["scope"]) > a.max_files:
            t, note = None, f"{len(t['scope'])} code files, not a scoped task"
        print(f"{'add ' if t else 'skip'}  {tid} ({pr['headRefName']}): {note}", flush=True)
        if t:
            have[tid] = t
    if not a.dry_run:
        OUT.write_text(json.dumps(sorted(have.values(), key=lambda t: -t["pr"]), indent=1, ensure_ascii=False) + "\n")
        print(f"wrote {OUT} ({len(have)} tasks, {sum(t['reviewed'] for t in have.values())} reviewed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
