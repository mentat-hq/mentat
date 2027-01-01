"""Pick the sealed tasks of the code score from mentat's own merged pull requests, by a written rule and never by choice.

    python3 bench/selfhost/sealed.py --since 2026-12-24 --name code-score-1 --out DIR     # about 40 minutes for 80 pull requests, 4 at a time

The rule (docs/self-hosting-benchmark.md, "The code score"). A pull request qualifies when it changes one or two Python files of src/ and adds at most
ADDED lines there, brings tests, touches nothing else but tests, notes and docs, and one to three of its tests fail before it and pass after it, three
times in a row, on a machine where bubblewrap can't start: a rented card can't start it either. They are ordered by the hash of NAME and their number.
DIR/candidates.json then holds them as entries for pr_tasks.json without a prompt. Write a prompt for each, in that order; one that can't be stated in
220 words without giving the fix away is left out with its reason. The first 30 are the set.
"""
import argparse
import hashlib
import json
import os
import queue
import re
import shlex
import subprocess
import tempfile
import threading
from pathlib import Path

from from_prs import PYTEST, REPO, git, junit

ADDED, TESTS, TIMES = 40, 3, 3
ALSO = re.compile(r"(tests|notes|docs|handoff\.d)/|[^/]+\.md$")


def small(since: str) -> list[dict]:
    """The merged pull requests of the right size, read from main's history."""
    found = []
    for line in git("log", "origin/main", "--first-parent", f"--since={since}T00:00:00Z", "--format=%H%x09%s").splitlines():
        sha, title = line.split("\t", 1)
        number = re.search(r"\(#(\d+)\)$", title)
        rows = [x.split("\t") for x in git("diff", "--numstat", "--no-renames", f"{sha}^1", sha).splitlines()]
        code = [(added, path) for added, _, path in rows if re.match(r"src/.*\.py$", path)]
        tests = [path for _, _, path in rows if re.match(r"tests/test_\w+\.py$", path) and not subprocess.run(["git", "cat-file", "-e", f"{sha}:{path}"], cwd=REPO, capture_output=True, check=False).returncode]
        if number and tests and 1 <= len(code) <= 2 and sum(int(a) for a, _ in code) <= ADDED and all(ALSO.match(p) or re.match(r"src/.*\.py$", p) for _, _, p in rows):
            found.append({"pr": int(number[1]), "title": title.removesuffix(number[0]).strip(), "base": git("rev-parse", f"{sha}^1"), "reference_commit": sha, "scope": [p for _, p in code], "hidden_tests": tests})
    return found


def prove(task: dict, clone: Path, env: dict) -> str:
    """Fills in the tests that fail before and pass after. Returns why it doesn't qualify, or ""."""
    def at(commit):
        for args in (["reset", "-q", "--hard"], ["clean", "-fdq", "-e", ".venv"], ["checkout", "-q", "-f", commit]):
            git(*args, cwd=clone)

    def tests(ids):
        xml = clone.with_suffix(".xml")
        xml.unlink(missing_ok=True)
        try:
            subprocess.run(f"{PYTEST} --junitxml={xml} {shlex.join(ids)}", shell=True, cwd=clone, env=env, capture_output=True, timeout=600, check=False)
        except subprocess.TimeoutExpired:
            return {}
        return junit(xml) if xml.exists() else {}
    at(task["base"])
    git("checkout", "-q", task["reference_commit"], "--", *task["hidden_tests"], cwd=clone)
    before = tests(task["hidden_tests"])
    failed = {k for k, v in before.items() if v in ("fail", "broken")}
    at(task["reference_commit"])
    runs = [tests(sorted({k.split("[")[0] for k in failed})) for _ in range(TIMES)] if failed else []
    good = sorted(k for k in (runs[0] if runs else ()) if all(r.get(k) == "pass" for r in runs) and (before.get(k) == "fail" or before.get(k.split("::")[0]) == "broken"))
    names = {k.split("::")[-1].split("[")[0] for k in good}
    if not 1 <= len(names) <= TESTS:
        return f"{len(names)} tests fail before it and pass after it"
    task |= {"fail_to_pass": good, "check": [f"{PYTEST} {shlex.join(sorted({k.split('[')[0] for k in good}))}"]}
    return ""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--since", required=True)
    ap.add_argument("--name", required=True, help="the name of the set: it decides the order")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    left: queue.Queue = queue.Queue()
    for t in small(a.since):
        left.put(t)
    good = []
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "bwrap").write_text("#!/bin/sh\nexit 1\n")
        (Path(tmp) / "bwrap").chmod(0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith("MENTAT_")} | {"PATH": f"{tmp}:{os.environ['PATH']}"}

        def work(i):
            clone = Path(tmp) / f"clone{i}"
            subprocess.run(["git", "clone", "-q", "--shared", str(REPO), str(clone)], check=True)
            while not left.empty():
                t = left.get()
                why = prove(t, clone, env)
                print(t["pr"], why or "good", flush=True)
                if not why:
                    good.append({"id": f"pr{t['pr']}", "kind": "pr", "author": "claude", **t, "split": "sealed", "heldout": True, "reviewed": False, "prompt": ""})
        crew = [threading.Thread(target=work, args=(i,)) for i in range(a.jobs)]
        for c in crew:
            c.start()
        for c in crew:
            c.join()
    good.sort(key=lambda t: hashlib.sha256(f"{a.name} {t['pr']}".encode()).hexdigest())
    (a.out / "candidates.json").write_text(json.dumps(good, indent=1) + "\n")
    print(len(good), "qualify:", " ".join(str(t["pr"]) for t in good))


if __name__ == "__main__":
    main()
