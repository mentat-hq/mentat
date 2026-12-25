"""One chat's worktrees over several projects (worktrees.py): made one by one, undone together, found again."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from mentat import links, worktree
from mentat.worktrees import Trees, adopt
from test_projects import _git, _repo


@pytest.fixture
def made(tmp_path: Path, monkeypatch) -> Trees:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    dirs = [_repo(tmp_path / "work" / "etl", {"run.py": "x = 1\n"}), _repo(tmp_path / "play" / "frontend", {"src/main.js": "let x = 1\n"})]
    for d in dirs:
        _git(d, "branch", "-m", "main")
    return Trees.start(links.folder(dirs))


def _text(t: Trees) -> tuple[str, str]:
    return (t.root / "etl" / "run.py").read_text(), (t.root / "frontend" / "src" / "main.js").read_text()


def _write(t: Trees, etl: str = "", front: str = "") -> None:
    for name, text in (("etl/run.py", etl), ("frontend/src/main.js", front)):
        if text:
            (t.root / name).write_text(text)


def test_a_project_moves_to_its_worktree_when_it_changes(made: Trees, tmp_path: Path):
    etl, front = tmp_path / "work" / "etl", tmp_path / "play" / "frontend"
    assert made.ensure("etl", "add a total") == made.ensure("etl", "again") == (True, "")
    assert links.of(made.root) == {"etl": etl / ".mentat/worktrees/add-a-total", "frontend": front}
    _write(made, "x = 2\n")
    assert (etl / "run.py").read_text() == "x = 1\n" and _git(etl, "branch", "--show-current") == "main"
    assert made.ensure("frontend", "add a total")[0] and made.trees["frontend"].branch == "mentat/add-a-total"
    assert made.dirty() and not made.unused() and made.unpushed() == 0
    made.remove(delete_branch=True)
    assert not made.root.exists() and (etl / "run.py").exists() and "mentat/" not in _git(etl, "branch")


def test_what_has_no_worktree_stays_as_it_is(made: Trees, tmp_path: Path):
    plain = tmp_path / "notes"
    plain.mkdir()
    t = Trees.start(links.folder([*links.of(made.home).values(), plain]))
    assert t.ensure("notes", "x") == (False, "not a git repository") and not t.root.exists()
    assert t.ensure("etl", "x")[0] and links.of(t.root)["notes"] == plain


def test_a_branch_that_only_one_project_has(made: Trees, tmp_path: Path):
    _git(tmp_path / "work" / "etl", "branch", "fix-it")
    assert made.ensure("etl", "go on", "fix-it")[0] and made.ensure("frontend", "go on", "fix-it")[0]
    assert (made.trees["etl"].branch, made.trees["frontend"].branch) == ("fix-it", "mentat/go-on")
    made.remove(delete_branch=True)
    assert "fix-it" in _git(tmp_path / "work" / "etl", "branch")


def test_two_projects_of_one_repository_share_a_worktree(made: Trees, tmp_path: Path):
    mono = _repo(tmp_path / "mono", {"api/a.py": "a = 1\n", "web/b.js": "let b = 1\n"})
    t = Trees.start(links.folder([mono / "api", mono / "web"]))
    assert t.ensure("web", "both")[0] and set(t.trees) == {"api", "web"} and len(t.each()) == 1
    (t.root / "api" / "a.py").write_text("a = 2\n")
    (t.root / "web" / "b.js").write_text("let b = 2\n")
    assert t.checkpoint("both")["files"] == ["api/a.py", "web/b.js"]
    assert (mono / "api" / "a.py").read_text() == "a = 1\n" and len(_git(mono, "worktree", "list").splitlines()) == 2


def test_an_undo_point_is_one_of_all_projects(made: Trees):
    made.ensure("etl", "x")
    _write(made, "x = 2\n")
    one = made.checkpoint("one")
    made.ensure("frontend", "x")
    _write(made, "x = 3\n", "let x = 3\n")
    two = made.checkpoint("two")
    _write(made, front="let x = 4\n")
    three = made.checkpoint("three")
    assert made.checkpoint("nothing new") is None
    assert (one["files"], two["files"], three["files"]) == (["etl/run.py"], ["etl/run.py", "frontend/src/main.js"], ["frontend/src/main.js"])
    assert made.restore(two["sha"])[0] and _text(made) == ("x = 3\n", "let x = 3\n")
    assert made.restore(one["sha"])[0] and _text(made) == ("x = 2\n", "let x = 1\n")
    assert made.restore(three["sha"])[0] and _text(made) == ("x = 3\n", "let x = 4\n")   # an undo can be undone
    assert [p["n"] for p in made.points] == [1, 2, 3, 4, 5, 6] and made.restore(made.heads()) == (True, "already there")
    assert made.restore("")[0] and _text(made) == ("x = 1\n", "let x = 1\n")
    assert made.restore("0" * 40) == (False, "that checkpoint is not one of this chat")


def test_no_project_goes_back_when_one_cannot(made: Trees):
    for name in ("etl", "frontend"):
        made.ensure(name, "x")
    _write(made, "x = 2\n", "let x = 2\n")
    cp = made.checkpoint("one")
    _write(made, "x = 3\n")
    _git(made.root / "frontend", "commit", "-q", "--amend", "-m", "rewritten")
    ok, why = made.restore(cp["sha"])
    assert not ok and "frontend's branch" in why and _text(made) == ("x = 3\n", "let x = 2\n")


def test_a_chat_gets_its_worktrees_back(made: Trees, tmp_path: Path):
    for name in ("etl", "frontend"):
        made.ensure(name, "x")
    _write(made, "x = 2\n", "let x = 2\n")
    cp = made.checkpoint("one")
    _write(made, "x = 3\n")
    made.checkpoint("two")
    saved = json.loads(json.dumps(made.to_dict()))
    shutil.rmtree(made.trees["frontend"].path)   # its branch still has the work
    links.clear(made.root)
    again = adopt(saved, made.home)
    assert again.root == made.root and _text(again) == ("x = 3\n", "let x = 2\n")
    assert again.trees["frontend"].branch == "mentat/x" and again.restore(cp["sha"])[0] and _text(again)[0] == "x = 2\n"
    for t in again.each().values():
        assert worktree.remove(t, delete_branch=True)[0]
    assert adopt(saved, made.home) is None and adopt({}, made.home) is None
    assert again.root.exists()
    links.folder(list(links.of(made.home).values()))
    assert not again.root.exists() and made.home.exists()   # swept, since it leads to no worktree any more
