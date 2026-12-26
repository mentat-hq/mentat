#!/usr/bin/env python3
"""PR size check (#421). Run by .github/workflows/pr-size.yml; reads the PR only through the API, never its code.

Claude PRs (same-repo branch `claude/*`): the job FAILS over LINES changed lines or FILES files, unless the
`size-exempt` label was put on by the repo owner (the label's own events say who). Everyone else (outside
contributors, the owner's own branches): the job never fails. One friendly comment, updated in place, says why small
PRs get reviewed faster and where to split; over BIG lines the PR also gets the `needs-maintainer-look` label.
Generated files, lockfiles, images and snapshots don't count.

  GITHUB_TOKEN=... GITHUB_REPOSITORY=o/r python3 scripts/pr_size.py PR_NUMBER [--dry-run]
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import re
import sys
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pr_watch as pw  # noqa: E402  (Api, the GitHub client)

LINES, FILES, BIG = 400, 15, 1000
OWNER = "reshdesu"  # approver login, not the repo owner (repo is mentat-hq): do not blind-replace
MARK = "<!-- mentat-pr-size -->"
EXEMPT, LOOK = "size-exempt", "needs-maintainer-look"
EXCLUDE = ("*.lock", "uv.lock", "package-lock.json", "*.png", "*.jpg", "*.gif", "*.svg", "*.vsix", "*.snap",
           "*/__snapshots__/*", "tests/fixtures/*", "scripts/mockups/approved.json", "*.min.js",
           # compiled from ui/src by ui/build.mjs; CI fails when they differ from their source (npm run check)
           "vscode-extension/media/views.js", "vscode-extension/media/worker/views.js", "vscode-extension/media/chats/views.js",
           "src/mentat/erg/page.js")


def counted(path: str) -> bool:
    return not any(fnmatch.fnmatch(path, pat) for pat in EXCLUDE)


def measure(files: list[dict]) -> tuple[int, int]:
    """(changed lines, files) over the files that count."""
    keep = [f for f in files if counted(f["filename"])]
    return sum(f.get("additions", 0) + f.get("deletions", 0) for f in keep), len(keep)


def is_claude(pr: dict, repo: str) -> bool:
    head = pr.get("head") or {}
    return (head.get("repo") or {}).get("full_name") == repo and str(head.get("ref", "")).startswith("claude/")


def owner_exempted(events: list[dict]) -> bool:
    """True if the LATEST size-exempt label event on the PR was `labeled` by the owner."""
    last = [e for e in events if e.get("event") in ("labeled", "unlabeled") and (e.get("label") or {}).get("name") == EXEMPT]
    return bool(last) and last[-1]["event"] == "labeled" and (last[-1].get("actor") or {}).get("login") == OWNER


def top_dirs(files: list[dict], n: int = 3) -> list[str]:
    sizes: dict[str, int] = {}
    for f in files:
        if counted(f["filename"]):
            d = f["filename"].split("/")[0] if "/" in f["filename"] else "(top level)"
            sizes[d] = sizes.get(d, 0) + f.get("additions", 0) + f.get("deletions", 0)
    return [d for d, _ in sorted(sizes.items(), key=lambda kv: -kv[1])[:n]]


def comment(lines: int, nfiles: int, dirs: list[str]) -> str:
    where = ", ".join(f"`{d}`" for d in dirs)
    return (f"{MARK}\n**Thanks for the PR!** It changes about {lines} lines in {nfiles} files (lockfiles, generated files and "
            f"snapshots not counted). Small PRs get reviewed and merged faster, and they conflict less.\n\n"
            f"If it can be split, good seams are by area ({where}) or by step (refactor first, behaviour change after).\n\n"
            f"Can't split it? Just say so here and we'll review it as it is. Nothing is blocked.\n")


def find_comment(api, pr: int) -> dict | None:
    for c in api.get(f"/repos/{api.repo}/issues/{pr}/comments?per_page=100") or []:
        if (c.get("body") or "").startswith(MARK) and (c.get("user") or {}).get("login") == pw.BOT:
            return c
    return None


def put_label(api, pr: int, name: str, want: bool, labels: set[str]) -> None:
    if (name in labels) == want:
        return
    try:
        if want:
            api.call("POST", f"/repos/{api.repo}/issues/{pr}/labels", {"labels": [name]})
        else:
            api.call("DELETE", f"/repos/{api.repo}/issues/{pr}/labels/{name}")
    except urllib.error.HTTPError as e:
        print(f"label {name} refused: {e}")


def run(api, number: int, dry: bool = False) -> int:
    pr = api.get(f"/repos/{api.repo}/pulls/{number}")
    files: list[dict] = []
    for page in range(1, 11):
        got = api.get(f"/repos/{api.repo}/pulls/{number}/files?per_page=100&page={page}") or []
        files += got
        if len(got) < 100:
            break
    lines, nfiles = measure(files)
    labels = {lb["name"] for lb in pr.get("labels") or []}
    print(f"PR #{number}: {lines} changed lines in {nfiles} files that count")
    if is_claude(pr, api.repo):
        if lines <= LINES and nfiles <= FILES:
            return 0
        events = api.get(f"/repos/{api.repo}/issues/{number}/events?per_page=100") or []
        if owner_exempted(events):
            print(f"{EXEMPT} set by {OWNER}: allowed")
            return 0
        print(f"::error::PR changes {lines} lines in {nfiles} files (limit {LINES} lines / {FILES} files). Split it, or "
              f"ask {OWNER} for the {EXEMPT} label (only the owner's label counts).")
        return 1
    old = find_comment(api, number)
    if lines > LINES or nfiles > FILES:
        body = comment(lines, nfiles, top_dirs(files))
        if not dry:
            try:
                if old:
                    api.call("PATCH", f"/repos/{api.repo}/issues/comments/{old['id']}", {"body": body})
                else:
                    api.call("POST", f"/repos/{api.repo}/issues/{number}/comments", {"body": body})
            except urllib.error.HTTPError as e:
                print(f"comment refused (fork/read-only token): {e}")
        else:
            print(body)
    elif old and not dry:
        try:
            api.call("DELETE", f"/repos/{api.repo}/issues/comments/{old['id']}")  # it shrank: the note no longer applies
        except urllib.error.HTTPError as e:
            print(f"comment delete refused (fork/read-only token): {e}")
    if not dry:
        put_label(api, number, LOOK, lines > BIG, labels)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pr", type=int)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    repo, token = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GITHUB_TOKEN", "")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or not token:
        print("set GITHUB_REPOSITORY=owner/repo and GITHUB_TOKEN", file=sys.stderr)
        return 2
    return run(pw.Api(repo, token), a.pr, a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
