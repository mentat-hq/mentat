import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import pr_size as ps  # noqa: E402


def f(name, a=0, d=0):
    return {"filename": name, "additions": a, "deletions": d}


class Api:
    repo = "o/r"

    def __init__(self, pr, files, events=(), comments=()):
        self.pr, self.files, self.events, self.comments, self.calls = pr, files, list(events), list(comments), []

    def get(self, path):
        if "/files" in path:
            return self.files if "page=1" in path else []
        if "/events" in path:
            return self.events
        if "/comments" in path:
            return self.comments
        return self.pr

    def call(self, method, path, body=None):
        self.calls.append((method, path, body))


def pr(branch, repo="o/r", labels=()):
    return {"head": {"ref": branch, "repo": {"full_name": repo}}, "labels": [{"name": n} for n in labels]}


def test_generated_files_and_lockfiles_do_not_count():
    assert ps.measure([f("src/a.py", 100, 20), f("uv.lock", 900), f("tests/fixtures/ci/x.txt", 500), f("a.png", 1)]) == (120, 1)


def test_only_the_compiled_views_do_not_count():
    """ui/build.mjs writes them and CI compares them with ui/src; the source, and any other views.js, still count."""
    pages = re.search(r"const PAGES = \{(.*)\}", (Path(ps.__file__).parent.parent / "ui/build.mjs").read_text())[1]
    built = ["/".join(["vscode-extension", *re.findall(r'"([^"]+)"', p)]) for p in re.findall(r"path\.join\(EXT, ([^)]+)\)", pages)]
    views = {p for p in ps.EXCLUDE if p.endswith("/views.js")}
    assert views - set(built) <= {"vscode-extension/media/chats/views.js"}  # the next pull request builds that page
    assert set(built) <= views
    assert ps.measure([f(b, 900) for b in built]) == (0, 0)
    assert ps.measure([f("ui/src/panel/views/Log.tsx", 7), f("vscode-extension/media/rail.js", 3), f("src/views.js", 2)]) == (12, 3)


def test_claude_pr_over_the_limit_fails_and_small_one_passes():
    assert ps.run(Api(pr("claude/x"), [f("a.py", 300, 101)]), 1) == 1
    assert ps.run(Api(pr("claude/x"), [f("a.py", 300, 100)]), 1) == 0
    assert ps.run(Api(pr("claude/x"), [f(f"f{i}.py", 1) for i in range(16)]), 1) == 1


def test_only_the_owners_size_exempt_label_counts():
    big = [f("a.py", 900)]
    ev = lambda who, kind="labeled": [{"event": kind, "label": {"name": "size-exempt"}, "actor": {"login": who}}]
    assert ps.run(Api(pr("claude/x", labels=["size-exempt"]), big, ev("someone")), 1) == 1
    assert ps.run(Api(pr("claude/x", labels=["size-exempt"]), big, ev("reshdesu")), 1) == 0
    assert ps.run(Api(pr("claude/x"), big, ev("reshdesu") + ev("reshdesu", "unlabeled")), 1) == 1


def test_a_fork_claiming_a_claude_branch_name_is_an_outside_pr():
    api = Api(pr("claude/x", repo="evil/r"), [f("a.py", 5000)])
    assert ps.run(api, 1) == 0
    assert any(c[0] == "POST" and c[1].endswith("/comments") for c in api.calls)


def test_outside_pr_never_fails_gets_one_comment_and_a_label_when_huge():
    api = Api(pr("fix-typo", repo="someone/r"), [f("a.py", 1200)])
    assert ps.run(api, 1) == 0
    body = [c for c in api.calls if c[1].endswith("/comments")][0][2]["body"]
    assert "Can't split it? Just say so" in body and "Nothing is blocked" in body
    assert ("POST", "/repos/o/r/issues/1/labels", {"labels": ["needs-maintainer-look"]}) in api.calls


def test_outside_comment_is_edited_in_place_and_removed_when_small():
    mine = {"id": 7, "body": ps.MARK + "x", "user": {"login": "github-actions[bot]"}}
    api = Api(pr("x", repo="s/r"), [f("a.py", 500)], comments=[mine])
    ps.run(api, 1)
    assert ("PATCH", "/repos/o/r/issues/comments/7", {"body": ps.comment(500, 1, ["(top level)"])}) in api.calls
    api = Api(pr("x", repo="s/r"), [f("a.py", 5)], comments=[mine])
    ps.run(api, 1)
    assert ("DELETE", "/repos/o/r/issues/comments/7", None) in api.calls
