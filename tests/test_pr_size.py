import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import pr_size as ps  # noqa: E402


def f(name, a=0, d=0, **more):
    """A changed file as GitHub lists it. a and d are lines, or how many different ones."""
    a, d = ([f"{sign} {name} {i}" for i in range(n)] if isinstance(n, int) else n for sign, n in (("new", a), ("old", d)))
    patch = "\n".join(["@@ -1 +1 @@", *("-" + ln for ln in d), *("+" + ln for ln in a), "\\ No newline at end of file"])
    return {"filename": name, "additions": len(a), "deletions": len(d), "status": "modified", "patch": patch, **more}


def size(*files):
    s = ps.measure(list(files))
    return s.lines, s.files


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
    assert size(f("src/a.py", 100, 20), f("uv.lock", 900), f("tests/fixtures/ci/x.txt", 500), f("a.png", 1)) == (100, 1)
    assert size(f("tests/test_a.py", 900), f("bench/x/raw_test.go", 9), f("scripts/uicheck/recipes/a.json", 9)) == (0, 0)
    assert size(f("src/mentat/test_a.py", 9)) == (9, 1)  # code that ships isn't a test, whatever its name


def test_moved_lines_do_not_count_whatever_their_indent_and_each_removed_line_covers_one():
    assert size(f("a.py", 0, ["def x():", "    return 1"]), f("b.py", ["", "    def x():", "        return 1", "    return 1"])) == (1, 1)
    assert ps.measure([f("b.py", ["y = 2", "z"], ["y = 1", "z"])]).new == {"b.py": ["y = 2"]}


def test_a_patch_that_github_leaves_out_or_cuts_counts_in_full():
    s = ps.measure([f("big.py", 700, patch=None), f("cut.py", 5, additions=50), f("old.py", 0, ["new big.py 1"])])
    assert (s.lines, s.unseen) == (750, {"big.py": 700, "cut.py": 50})


def test_only_the_compiled_views_do_not_count():
    """ui/build.mjs writes them and CI compares them with ui/src; the source, and any other views.js, still count."""
    pages = re.search(r"const PAGES = \{(.*?)\}", (Path(ps.__file__).parent.parent / "ui/build.mjs").read_text(), re.S)[1]
    built = ["/".join([*(["src/mentat/page"] if at == "PAGE" else []), *(w for w in re.findall(r'"([^"]+)"', p) if w != "..")]) for at, p in re.findall(r"path\.join\((PAGE), ([^)]+)\)", pages)]
    assert sorted(built) == sorted(p for p in ps.EXCLUDE if p.endswith(("/views.js", "/app.js")))
    assert size(*[f(b, 900) for b in built]) == (0, 0)
    assert size(f("ui/src/panel/views/Log.tsx", 7), f("src/mentat/page/media/rail.js", 3), f("src/views.js", 2)) == (12, 3)


def test_claude_pr_over_the_limit_fails_and_small_one_passes():
    assert ps.run(Api(pr("claude/x"), [f("a.py", 801)]), 1) == 1
    assert ps.run(Api(pr("claude/x"), [f("a.py", 800, 5000)]), 1) == 0
    assert ps.run(Api(pr("claude/x"), [f(f"f{i}.py", 5) for i in range(26)]), 1) == 1
    assert ps.run(Api(pr("claude/x"), [f(f"f{i}.py", 5) for i in range(25)]), 1) == 0


def test_sietch_approvals_and_secrets_keep_the_lower_limit():
    for name in ("src/mentat/sietch.py", "src/mentat/approvals.py", "src/mentat/guard/git"):
        assert ps.run(Api(pr("claude/x"), [f("a.py", 400), f(name, 1)]), 1) == 1
        assert ps.run(Api(pr("claude/x"), [f("a.py", 399), f(name, 1)]), 1) == 0
    root = Path(ps.__file__).parent.parent
    assert [pat for pat in ps.SAFE if not list(root.glob(pat))] == []  # a renamed file must stay on the list


def test_every_file_that_the_security_page_names_is_known():
    named = set(re.findall(r"\b(\w+)\.py", (Path(ps.__file__).parent.parent / "docs/security.md").read_text()))
    broad = {"agent", "llm", "settings", "web", "webhost", "workspace"}  # mostly other code: 800 lines, and the review
    assert [n for n in sorted(named - broad) if not n.startswith("test_") and n != "FILE" and not any(ps.matches(f"src/mentat/{at}{n}.py", ps.SAFE) for at in ("", "erg/"))] == []


def test_a_big_file_without_a_patch_is_compared_by_its_text():
    text = {"base1": "a\nb\n\nc\n", "head1": "c\na\nnew\n"}
    class Big(Api):
        def get(self, path):
            if "/compare/" in path:
                return {"merge_base_commit": {"sha": "base1"}}
            if "/contents/" in path:
                return {"content": ps.base64.encodebytes(text[path.split("ref=")[1]].encode()).decode()}
            return super().get(path)
    files = [f("big.py", 9, 9, patch=None, changes=18), f("b.py", ["b"])]
    ps.fill_in(Big({"base": {"sha": "x"}, "head": {"sha": "head1"}}, files), {"base": {"sha": "x"}, "head": {"sha": "head1"}}, files)
    assert ps.measure(files).new == {"big.py": ["new"]}


def test_a_deletion_with_its_tests_fits_and_shows_what_went(capsys):
    assert ps.run(Api(pr("claude/x"), [*[f(f"f{i}.py", 0, 5) for i in range(30)], f("tests/test_a.py", 0, 9)]), 1) == 0
    assert "  - old f0.py 0" in capsys.readouterr().out


def test_a_refactor_has_no_limit_and_an_ordinary_pr_does(capsys):
    moved = [f(f"src/{i}.py", [f"{i} {j}" for j in range(99)], [f"{(i + 1) % 60} {j}" for j in range(99)]) for i in range(60)]
    imports = f("tests/test_a.py", ["from b import x, y"], ["from a import (x, y)  # both"])
    lines = lambda n: [f(f"src/z{i}.py", n) for i in range(26)]
    assert ps.run(Api(pr("claude/x"), [*moved, *lines(1), imports]), 1) == 0
    assert "Fable reviews" in capsys.readouterr().out
    assert ps.run(Api(pr("claude/x"), [*moved, *lines(4)]), 1) == 1  # 104 lines are new
    assert ps.run(Api(pr("claude/x"), [*moved, *lines(1), f("tests/test_a.py", ["assert x"], ["assert y"])]), 1) == 1


def test_which_changes_to_the_tests_end_a_refactor():
    ends = lambda *files: bool(ps.measure(list(files)).tests_changed)
    old = ["def test_x():", "    assert x == 1"]
    assert not ends(f("tests/test_a.py", 0, old, status="removed"), f("tests/test_b.py", old, status="added"))
    assert not ends(f("tests/test_new.py", 50, status="added"))
    assert not ends(f("tests/x.test.mjs", ['import { b } from "./b.mjs";'], ['import { b } from "./a.mjs";']))
    assert ends(f("tests/test_a.py", 0, old, status="removed"))
    assert ends(f("tests/test_a.py", 0, old, status="removed"), f("src/b.py", old))
    assert ends(f("tests/test_a.py", ["    pytest.skip()"]))
    assert ends(f("tests/test_a.py", ["import a; a.x = 1"]))
    assert ends(f("tests/conftest.py", 1, status="added"))
    assert ends(f("tests/fixtures/x.txt", 1, 1))
    assert ends(f("tests/shot.png", patch=None)) and ends(f("tests/test_a.py", 9, 9, patch=None))
    assert ends(f("scripts/mockups/approved.json", 1, 1))
    for to, end in (("tests/test_b.py", False), ("tests/b.py", True), ("tests/test_a.txt", True), ("docs/test_a.py", True)):
        assert ends(f(to, status="renamed", previous_filename="tests/test_a.py", patch=None)) == end, to


def test_a_pr_with_more_files_than_github_lists_does_not_pass():
    assert ps.run(Api({**pr("claude/x"), "changed_files": 3001}, [f("a.py", 1)]), 1) == 1


def test_the_counted_lines_are_printed_and_cannot_give_github_a_command(capsys):
    ps.run(Api(pr("claude/x"), [f("a.py", ["::error::x", "a\r::error::y", "ok()\x0c; evil()"], ["ok()"]), f("tests/##[error]a.py", 0, 1)]), 1)
    out = capsys.readouterr().out
    stop = re.search(r"^::stop-commands::(\w{32})$", out, re.M)
    assert out.index(stop[0]) < out.index("  + ::error::x") < out.index(f"::{stop[1]}::")
    assert out.index(stop[0]) < out.index("##[error]") and "ok() ; evil()" in out and "\r" not in out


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
    api = Api(pr("x", repo="s/r"), [f("a.py", 900)], comments=[mine])
    ps.run(api, 1)
    assert ("PATCH", "/repos/o/r/issues/comments/7", {"body": ps.comment(900, 1, ["(top level)"])}) in api.calls
    api = Api(pr("x", repo="s/r"), [f("a.py", 5)], comments=[mine])
    ps.run(api, 1)
    assert ("DELETE", "/repos/o/r/issues/comments/7", None) in api.calls
