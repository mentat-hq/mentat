#!/usr/bin/env python3
"""PR size check (#421). Run by .github/workflows/pr-size.yml; reads the PR only through the API, never its code.

What counts: added lines that match no removed line of the same PR (whitespace ignored). Deleted and moved lines, tests,
generated files, lockfiles, images and snapshots don't count. The counted lines are printed, so that a small edit inside
moved code is easy to find.

Claude PRs (same-repo branch `claude/*`): the job FAILS over LINES counted lines or FILES files with such lines, and over SAFE_LINES when
the PR touches Sietch, approvals or secrets. A refactor has no limit: at most MOVE_LINES counted lines, and the tests that
were there only moved or changed imports. The check decides that by itself. Above the limits only the `size-exempt`
label helps, put on by the repo owner (the label's own events say who). Everyone else (outside contributors, the owner's
own branches): the job never fails. One friendly comment, updated in place, says why small PRs get reviewed faster and
where to split; over BIG lines the PR also gets the `needs-maintainer-look` label.

  GITHUB_TOKEN=... GITHUB_REPOSITORY=o/r python3 scripts/pr_size.py PR_NUMBER [--dry-run]
"""
from __future__ import annotations

import argparse
import base64
import fnmatch
import os
import re
import secrets
import sys
import urllib.error
import urllib.parse
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pr_watch as pw  # noqa: E402  (Api, the GitHub client)

LINES, FILES, BIG = 800, 25, 1000
SHOWN = 200  # removed lines printed
SAFE_LINES = 400  # for a PR that touches SAFE
MOVE_LINES = 100  # a refactor has at most this many counted lines
REVIEW_LINES, REVIEW_MOVED = 400, 1000  # above: Fable reviews it before it merges (counted lines; a refactor's changed lines)
OWNER = "reshdesu"  # approver login, not the repo owner (repo is mentat-hq): do not blind-replace
MARK = "<!-- mentat-pr-size -->"
EXEMPT, LOOK = "size-exempt", "needs-maintainer-look"
EXCLUDE = ("*.lock", "uv.lock", "package-lock.json", "*.png", "*.jpg", "*.gif", "*.svg", "*.snap",
           "*/__snapshots__/*", "tests/fixtures/*", "scripts/mockups/approved.json", "*.min.js",
           # compiled from ui/src by ui/build.mjs; CI fails when they differ from their source (npm run check)
           "src/mentat/page/media/views.js", "src/mentat/page/app.js")

# A changed one is a changed expectation, also where it is generated.
TESTS = ("tests/*", "scripts/uicheck/recipes/*", "scripts/mockups/approved.json", "*.snap", "*/__snapshots__/*")
TEST_NAMES = ("test_*", "*_test.*", "*.test.*", "*.spec.*")  # anywhere but in src/ and ui/src/, which is what ships
# Sietch, approvals and secrets (docs/security.md says what each does)
SAFE = (*(f"src/mentat/{m}.py" for m in (
    "access", "approvals", "blocked", "boxsetup", "cmdrules", "databases", "envrc", "filesave", "ghcard", "holds", "main_guard", "modes",
    "netgate", "other_agents", "outside", "ownfolders", "ownterminal", "plaincurl", "presets", "private", "pushing", "roomnet", "scope", "secretscan",
    "sietch", "signin", "sites", "skipped", "suggest", "terminal", "typedanswer", "typedgh", "typedgit", "uploads", "webdrop")),
    "src/mentat/guard/*", "src/mentat/packagehosts.json", "ui/src/panel/views/Allowed.tsx", "ui/src/panel/views/Cards.tsx",
    "ui/src/panel/views/Secret.tsx", "ui/src/app/GhBox.tsx", "ui/src/term/*", "scripts/secret-scan.sh", ".gitleaks.toml")
IMPORT = re.compile(r"""from\s+[\w.]+\s+import\s+[\w., ()*]+(\#.*)?|import\s+[\w., ]+(\#.*)?   # Python
    |import\s+[\w{}$*, ]+\s+from\s+["'][^"']+["'];?                                          # JavaScript""", re.X)


def matches(path: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatchcase(path, pat) for pat in patterns)


def is_test(path: str) -> bool:
    return matches(path, TESTS) or (not path.startswith(("src/", "ui/src/")) and runs(path))


def runs(path: str) -> bool:
    return matches(path.rsplit("/", 1)[-1], TEST_NAMES)


def counted(path: str) -> bool:
    return not matches(path, EXCLUDE) and not is_test(path)


def squeeze(line: str) -> str:
    return "".join(line.split())


def diff(f: dict) -> tuple[list[str], list[str]] | None:
    """(added, removed) lines without the blank ones, or None when GitHub leaves the patch out or cuts it."""
    if "texts" in f:  # (before, after), see fill_in
        before, after = (Counter(ln for ln in t.split("\n") if ln.strip()) for t in f["texts"])
        return list((after - before).elements()), list((before - after).elements())
    got = (f.get("patch") or "").split("\n")
    added, removed = ([ln[1:] for ln in got if ln[:1] == sign] for sign in "+-")
    if (len(added), len(removed)) != (f.get("additions", 0), f.get("deletions", 0)):
        return None
    return [ln for ln in added if ln.strip()], [ln for ln in removed if ln.strip()]


@dataclass
class Size:
    lines: int = 0  # that count
    files: int = 0  # with lines that count
    changed: int = 0  # added and deleted, moved ones too
    new: dict[str, list[str]] = field(default_factory=dict)  # the counted lines of each file
    lost: list[str] = field(default_factory=list)  # removed lines that came back nowhere
    unseen: dict[str, int] = field(default_factory=dict)  # files whose patch GitHub leaves out: every added line counts
    tests_changed: list[str] = field(default_factory=list)
    safe: list[str] = field(default_factory=list)

    @property
    def refactor(self) -> bool:
        return self.lines <= MOVE_LINES and not self.tests_changed

    @property
    def limit(self) -> int:
        return SAFE_LINES if self.safe else LINES

    @property
    def fits(self) -> bool:
        return self.refactor or (self.lines <= self.limit and self.files <= FILES)


def unmatched(lines: list[str], pool: Counter) -> list[str]:
    """The lines with no partner in pool. Each one there is used up once."""
    left = []
    for ln in lines:
        key = squeeze(ln)
        if pool[key] > 0:
            pool[key] -= 1
        else:
            left.append(ln)
    return left


def changed_tests(files: list[dict]) -> list[str]:
    """Test files that were there before and did more than move or change imports. A new conftest.py changes them too."""
    tests = [(f, diff(f)) for f in files if is_test(f["filename"]) or is_test(f.get("previous_filename") or "")]
    came = Counter(squeeze(ln) for f, d in tests if d and is_test(f["filename"]) for ln in d[0])
    went = Counter(squeeze(ln) for _, d in tests if d for ln in d[1])
    out = []
    for f, d in tests:
        name = f["filename"]
        if f.get("status") == "added":
            if name.endswith("conftest.py"):
                out.append(name)
            continue
        was = f.get("previous_filename") or name
        moved_out = Path(was).suffix != Path(name).suffix or (  # still there, but maybe never run again
            matches(was, TESTS) and not matches(name, TESTS)) or (runs(was) and not runs(name))
        picture = d is not None and not f.get("patch") and f.get("status") != "renamed"  # changed, with no lines to compare
        if d is None or moved_out or picture or any(
                not IMPORT.fullmatch(ln.strip()) for ln in unmatched(d[1], came) + unmatched(d[0], went)):
            out.append(name)
    return out


def measure(files: list[dict]) -> Size:
    size = Size(tests_changed=changed_tests(files))
    diffs = {f["filename"]: diff(f) for f in files}
    gone = Counter(squeeze(ln) for f in files if (d := diffs[f["filename"]]) and (counted(f["filename"]) or is_test(f["filename"]))
                   for ln in d[1])
    for f in files:
        name = f["filename"]
        if not counted(name):
            continue
        size.changed += f.get("additions", 0) + f.get("deletions", 0)
        if matches(name, SAFE) or matches(f.get("previous_filename") or "", SAFE):
            size.safe.append(name)
        d = diffs[name]
        if d is None:
            if f.get("additions"):
                size.unseen[name] = f["additions"]
        elif new := unmatched(d[0], gone):
            size.new[name] = new
    size.files = len(size.new) + len(size.unseen)
    came = Counter(squeeze(ln) for f in files if counted(f["filename"]) for ln in (diffs[f["filename"]] or [[]])[0])
    size.lost = [ln for f in files if counted(f["filename"]) for ln in unmatched((diffs[f["filename"]] or [[], []])[1], came)]
    size.lines = sum(map(len, size.new.values())) + sum(size.unseen.values())
    return size


def show(size: Size) -> None:
    """The counted lines, for the reviewer. They are the PR's own text: GitHub must not read a command in them."""
    clean = lambda ln: "".join(c if c.isprintable() else " " for c in ln)
    token = secrets.token_hex(16)
    print(f"::group::The {size.lines} lines that count\n::stop-commands::{token}")
    if size.tests_changed:
        print(clean(f"no refactor, these tests changed: {', '.join(size.tests_changed)}"))
    for name, new in size.new.items():
        print(f"{name} ({len(new)})")
        for ln in new:
            print("  + " + clean(ln))
    for name, n in size.unseen.items():
        print(f"{name}: GitHub leaves its patch out, so all {n} added lines count, and so do lines moved out of it")
    if size.lost:
        print(f"Removed and not moved ({len(size.lost)}, the first {SHOWN} at most)")
        for ln in size.lost[:SHOWN]:
            print("  - " + clean(ln))
    print(f"::{token}::\n::endgroup::")


def is_claude(pr: dict, repo: str) -> bool:
    head = pr.get("head") or {}
    return (head.get("repo") or {}).get("full_name") == repo and str(head.get("ref", "")).startswith("claude/")


def owner_exempted(events: list[dict]) -> bool:
    """True if the LATEST size-exempt label event on the PR was `labeled` by the owner."""
    last = [e for e in events if e.get("event") in ("labeled", "unlabeled") and (e.get("label") or {}).get("name") == EXEMPT]
    return bool(last) and last[-1]["event"] == "labeled" and (last[-1].get("actor") or {}).get("login") == OWNER


def top_dirs(size: Size, n: int = 3) -> list[str]:
    sizes: Counter = Counter()
    for name, k in [*((name, len(new)) for name, new in size.new.items()), *size.unseen.items()]:
        sizes[name.split("/")[0] if "/" in name else "(top level)"] += k
    return [d for d, _ in sizes.most_common(n)]


def comment(lines: int, nfiles: int, dirs: list[str]) -> str:
    where = ", ".join(f"`{d}`" for d in dirs)
    return (f"{MARK}\n**Thanks for the PR!** It has about {lines} new lines in {nfiles} files (tests, moved and deleted lines "
            f"and generated files not counted). Small PRs get reviewed and merged faster, and they conflict less.\n\n"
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


def fill_in(api, pr: dict, files: list[dict]) -> None:
    """GitHub leaves out the patch of a big file (about 100 KB): compare its text before and after instead."""
    todo = [f for f in files if f.get("changes") and diff(f) is None and (counted(f["filename"]) or is_test(f["filename"]))]
    try:
        head = pr["head"]["sha"] if todo else ""
        base = api.get(f"/repos/{api.repo}/compare/{pr['base']['sha']}...{head}?per_page=1")["merge_base_commit"]["sha"] if todo else ""
        for f in todo:
            sides = ((f.get("previous_filename") or f["filename"], base, "added"), (f["filename"], head, "removed"))
            f["texts"] = ["" if f["status"] == gone else base64.b64decode(api.get(
                f"/repos/{api.repo}/contents/{urllib.parse.quote(name)}?ref={ref}")["content"], validate=False).decode("utf-8", "replace")
                for name, ref, gone in sides]
    except (urllib.error.URLError, KeyError) as e:
        print(f"no text for a big file, so all its added lines count: {type(e).__name__}")


def run(api, number: int, dry: bool = False) -> int:
    pr = api.get(f"/repos/{api.repo}/pulls/{number}")
    files: list[dict] = []
    for page in range(1, 31):  # GitHub lists 3,000 files at most
        got = api.get(f"/repos/{api.repo}/pulls/{number}/files?per_page=100&page={page}") or []
        files += got
        if len(got) < 100:
            break
    fill_in(api, pr, files)
    size = measure(files)
    lines, nfiles = size.lines, size.files
    labels = {lb["name"] for lb in pr.get("labels") or []}
    print(f"PR #{number}: {lines} lines and {nfiles} files count, {size.changed} lines changed in them")
    show(size)
    if is_claude(pr, api.repo):
        if len(files) < pr.get("changed_files", 0):
            print(f"::error::GitHub lists only {len(files)} of the {pr['changed_files']} files, so the size is unknown.")
            fits = False
        else:
            fits = size.fits
        if fits:
            if lines > REVIEW_LINES or (size.refactor and size.changed > REVIEW_MOVED):
                print("::notice::Fable reviews a PR of this size before it merges (CLAUDE.md).")
            return 0
        events = api.get(f"/repos/{api.repo}/issues/{number}/events?per_page=100") or []
        if owner_exempted(events):
            print(f"{EXEMPT} set by {OWNER}: allowed")
            return 0
        why = " because it touches Sietch, approvals or secrets" if size.safe else ""
        print(f"::error::{lines} lines and {nfiles} files count (limit {size.limit} lines{why}, {FILES} files). Split it, or "
              f"ask {OWNER} for the {EXEMPT} label (only the owner's label counts).")
        return 1
    old = find_comment(api, number)
    if not size.refactor and (lines > LINES or nfiles > FILES):
        body = comment(lines, nfiles, top_dirs(size))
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
