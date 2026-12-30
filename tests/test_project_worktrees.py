"""One chat's worktrees over several projects (worktrees.py): made one by one, undone together, found again."""

from __future__ import annotations

import io
import json
import shutil
from pathlib import Path

import pytest

from mentat import agent, approvals, chatswitch, links, runcommits, worktree
from mentat.orchestrator import Orchestrator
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
    etl = tmp_path / "work" / "etl"
    _git(etl, "branch", "mentat/old")
    made.target = "mentat/old"
    assert made.ensure("etl", "go on")[0] and made.ensure("frontend", "go on")[0]
    assert (made.trees["etl"].branch, made.trees["frontend"].branch) == ("mentat/old", "mentat/go-on")
    made.remove(delete_branch=True)
    assert "mentat/old" in _git(etl, "branch") and "mentat/" not in _git(tmp_path / "play" / "frontend", "branch")


def test_work_on_a_branch_open_elsewhere_is_found_again(made: Trees, tmp_path: Path):
    _git(tmp_path / "work" / "etl", "switch", "-qc", "mine")
    made.target = "mine"   # the person has it checked out, so the worktree is on no branch
    made.ensure("etl", "x")
    _write(made, "x = 2\n")
    made.checkpoint("one")
    saved = made.to_dict()
    shutil.rmtree(made.trees["etl"].path)
    assert _text(adopt(saved))[0] == "x = 2\n"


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
    assert [p["n"] for p in made.points] == [1, 2, 3, 4, 5, 6] and made.mark() == made.points[-1]["sha"]
    assert made.restore("")[0] and _text(made) == ("x = 1\n", "let x = 1\n")
    assert made.restore("0" * 40) == (False, "that checkpoint is not one of this chat")


def test_the_models_own_commit_is_a_point_to_go_back_to(made: Trees):
    assert made.mark() == ""
    made.ensure("etl", "x")
    assert made.mark() == ""
    _write(made, "x = 2\n")
    _git(made.root / "etl", "commit", "-qam", "by the model")
    here = made.mark()
    _write(made, "x = 3\n")   # never a checkpoint: the undo makes it one first
    assert here == made.heads()["etl"] and made.restore(here[:7])[0] and _text(made)[0] == "x = 2\n"
    assert made.restore(made.points[-2]["sha"])[0] and _text(made)[0] == "x = 3\n"


def test_no_project_goes_back_when_one_cannot(made: Trees):
    for name in ("etl", "frontend"):
        made.ensure(name, "x")
    _write(made, "x = 2\n", "let x = 2\n")
    cp = made.checkpoint("one")
    _write(made, "x = 3\n")
    _git(made.root / "frontend", "commit", "-q", "--amend", "-m", "rewritten")
    ok, why = made.restore(cp["sha"])
    assert not ok and "frontend's branch" in why and _text(made) == ("x = 3\n", "let x = 2\n")
    shutil.rmtree(made.trees["frontend"].path)
    assert not made.restore("")[0] and (made.root / "etl" / "run.py").read_text() == "x = 3\n"


def test_the_other_projects_go_back_when_one_is_gone(made: Trees):
    for name in ("etl", "frontend"):
        made.ensure(name, "x")
    _write(made, "x = 2\n", "let x = 2\n")
    first = made.checkpoint("one")
    _write(made, "", "let x = 3\n")
    second = made.checkpoint("two")
    shutil.rmtree(made.trees.pop("frontend").path)
    for n in (3, 4):
        (made.root / "etl" / "run.py").write_text(f"x = {n}\n")
        made.checkpoint(f"x is {n}")
    etl = made.root / "etl" / "run.py"
    assert made.restore(made.before())[0] and etl.read_text() == "x = 3\n"
    assert made.before() == second["sha"] and made.restore(second["sha"])[0] and etl.read_text() == "x = 2\n"
    assert made.restore(first["sha"]) == (False, "frontend's worktree is gone")   # its own change since then stays
    ok, said = made.restore("")
    assert ok and "frontend stays as it is" in said and etl.read_text() == "x = 1\n"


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
    other = tmp_path / "away"
    _git(tmp_path / "play" / "frontend", "worktree", "add", "-q", str(other))
    other.rename(tmp_path / "unplugged")
    again = adopt(saved)
    assert again.root == made.root and _text(again) == ("x = 3\n", "let x = 2\n")
    (tmp_path / "unplugged").rename(other)
    assert _git(other, "status", "--short") == ""   # the person's own worktree on a drive that was away
    links.folder(list(links.of(made.home).values()))
    assert again.root.exists()   # a chat's folder stays while a worktree is there
    assert again.trees["frontend"].branch == "mentat/x" and again.restore(cp["sha"])[0] and _text(again)[0] == "x = 2\n"
    for t in again.each().values():
        assert worktree.remove(t, delete_branch=True)[0]
    assert adopt(saved) is None and adopt({}) is None
    assert adopt({**saved, "path": str(made.home)}) is None
    (made.home.parent / f"{made.home.name}-a-file").write_text("")
    assert again.root.exists()
    links.folder(list(links.of(made.home).values()))
    assert not again.root.exists() and made.home.exists()   # swept, since it leads to no worktree any more


@pytest.fixture
def ws(made: Trees):
    from test_projects import _agent
    w = _agent(made.home).ws
    w.use_worktree = True
    w.task_hint = "add a total"
    return w


def test_an_edit_goes_to_the_projects_own_worktree(ws, tmp_path: Path):
    etl, front = tmp_path / "work" / "etl", tmp_path / "play" / "frontend"
    seen = []
    ws.on_worktree = seen.append
    said = ws.write_file("etl/run.py", "x = 2\n")
    assert "etl on branch mentat/add-a-total" in said and "frontend" not in said
    assert ws.root != ws.home and links.of(ws.root)["frontend"] == front and seen == [ws.worktree]
    assert (etl / "run.py").read_text() == "x = 1\n" and _git(etl, "status", "--short") == "" and _git(etl, "branch", "--show-current") == "main"
    assert ws.read_file("etl/run.py").endswith("x = 2") or "x = 2" in ws.read_file("etl/run.py")
    (front / "notes.txt").write_text("not in git\n")
    assert "note:" in ws.write_file("frontend/notes.txt", "changed\n")   # it stayed behind in the person's folder
    assert (front / "notes.txt").read_text() == "not in git\n" and (ws.root / "frontend" / "notes.txt").read_text() == "changed\n"
    assert ws.checkpoint("both")["files"] == ["etl/run.py", "frontend/notes.txt"]
    assert "note:" not in ws.write_file("etl/run.py", "x = 3\n")


def test_the_persons_own_paths_mean_the_worktree(ws, tmp_path: Path):
    etl, front = tmp_path / "work" / "etl", tmp_path / "play" / "frontend"
    ws.write_file("etl/run.py", "x = 2\n")
    for name in (str(etl / "run.py"), "frontend/../etl/run.py", str(ws.home / "etl" / "run.py"), str(ws.worktree.trees["etl"].path / "run.py")):
        assert ws.raw_path(name) == ws.root / "etl" / "run.py", name
    assert ws.raw_path(str(front / "src")) == ws.root / "frontend" / "src"
    assert ws._in_worktree(f"cat {etl}/run.py '{front}'") == f"cat {ws.root}/etl/run.py '{ws.root}/frontend'"
    assert "x = 2" in ws.run_command(f"cd {etl} && cat run.py")
    assert "etl" in ws.list_files(".") and "x = 2" in ws.search("x = ", ".")
    ws.ui.allow = agent.split_allow(None)
    assert ws.ui.access.where(ws.root / "etl") == "project" and approvals._auto_allowed(ws.ui, "ls")


def test_a_command_moves_the_projects_it_may_change(ws, tmp_path: Path):
    etl, front = tmp_path / "work" / "etl", tmp_path / "play" / "frontend"
    ws.ui.allow = agent.split_allow(None)
    ws.run_command("cat etl/run.py")
    assert ws.worktree is None   # it only reads
    assert "NOT RUN" in ws.run_command("cd etl && git switch -c mine")
    ws.run_command("cd etl && echo 'x = 5' > run.py")
    assert (etl / "run.py").read_text() == "x = 1\n" and set(ws.worktree.trees) == {"etl"}
    ws.run_command("cd etl && echo 'x = 6' > run.py")
    assert set(ws.worktree.trees) == {"etl"}   # it names no other
    ws.run_command("for d in */; do touch $d/made; done")
    assert set(ws.worktree.trees) == {"etl", "frontend"} and not (front / "made").exists() and (ws.root / "frontend" / "made").exists()
    assert "main only changes" in ws.run_command(f"cd {etl}/.mentat/worktrees/../.. && git commit -am x")


def test_a_project_without_a_worktree_is_edited_in_place(ws, tmp_path: Path):
    plain = tmp_path / "notes"
    plain.mkdir()
    ws.root = links.folder([*links.of(ws.root).values(), plain])
    for name in ("notes/a.txt", "etl/run.py", "notes/b.txt"):
        ws.write_file(name, "x = 2\n")
    assert sorted(p.name for p in plain.iterdir()) == ["a.txt", "b.txt"] and set(ws.worktree.trees) == {"etl"}


def test_a_worktree_beside_its_project_counts_as_the_project(ws, tmp_path: Path):
    mono = _repo(tmp_path / "mono", {"api/a.py": "a = 1\n"})
    ws.root = links.folder([*links.of(ws.root).values(), mono / "api"])
    ws.access.root = ws.root
    ws.write_file("api/a.py", "a = 2\n")
    path = ws.worktree.trees["api"].path
    assert (path / "api" / "a.py").read_text() == "a = 2\n" and path.parent.parent.parent == mono
    assert path in ws.access.folders and ws.access.where(path / "api" / "a.py") == "project" and ws.access.where(mono / "x") == "outside"


def test_a_project_named_by_its_real_path_moves_too(ws, tmp_path: Path):
    dots = _repo(tmp_path / ".dots", {"rc": "a\n"})
    ws.root = links.folder([*links.of(ws.root).values(), dots])
    ws.run_command(f"touch etl/z && echo b > {dots}/rc")
    assert (dots / "rc").read_text() == "a\n" and (ws.root / "dots" / "rc").read_text() == "b\n"
    assert set(ws.worktree.trees) == {"etl", "dots"}


def test_a_second_worker_goes_on_and_an_edit_can_be_undone(ws, made: Trees):
    from test_projects import _agent
    ws.write_file("etl/run.py", "x = 2\n")
    two = _agent(made.home).ws
    two.use_worktree = True
    two.adopt_worktree(ws.worktree)
    two.write_file("etl/run.py", "x = 3\n")
    two.write_file("frontend/src/main.js", "let x = 3\n")
    assert _text(ws.worktree) == ("x = 3\n", "let x = 3\n") and set(ws.worktree.trees) == {"etl", "frontend"}
    two.undo_last()
    two.undo_last()
    assert _text(ws.worktree) == ("x = 2\n", "let x = 1\n")


def test_a_folder_without_links_keeps_its_commands(tmp_path: Path):
    from mentat.workspace import cd_by_name
    (tmp_path / "sub").mkdir()
    assert cd_by_name(f"cd {tmp_path}/sub && ls", tmp_path) == f"cd {tmp_path}/sub && ls"


def test_a_projects_named_branch_that_cannot_be_opened_changes_no_other(ws, tmp_path: Path, monkeypatch):
    etl = tmp_path / "work" / "etl"
    _git(etl, "branch", "fix")
    _git(etl, "switch", "-qc", "unrelated")
    monkeypatch.setattr(worktree, "_add", lambda *_a: (1, "disk full"))
    ws.target_branch = "fix"
    for out in (ws.write_file("etl/run.py", "x = 2\n"), ws.run_command("echo y > etl/b.txt")):
        assert "NOT RUN" in out and "branch fix of etl" in out
    assert _git(etl, "status", "--short") == "" and _git(etl, "branch", "--show-current") == "unrelated"


def _changed(saved: dict, name: str, **to) -> dict:
    return {**saved, "trees": {**saved["trees"], name: {**saved["trees"][name], **to}}}


def test_a_changed_record_moves_nothing_elsewhere(made: Trees, tmp_path: Path):
    """A chat's record names a worktree of the open project, or it has none: nothing is removed, made or opened elsewhere."""
    made.ensure("etl", "x")
    saved = json.loads(json.dumps(made.to_dict()))
    other = _repo(tmp_path / "other", {"a.txt": "a\n"})
    _git(other, "worktree", "add", "-q", str(tmp_path / "theirs"))
    theirs = {"path": str(tmp_path / "theirs"), "home": str(other), "branch": "theirs"}
    one = saved["trees"]["etl"]
    assert worktree.adopt(one) is not None
    for to in (theirs, {"path": theirs["path"]}, {"path": str(other)}, {"prefix": "../../.."}, {"prefix": str(other)}, {"branch": "--detach"}, {"base": "-x"}, {"home": 5}):
        assert worktree.adopt({**one, **to}) is None and adopt(_changed(saved, "etl", **to)) is None, to
    (tmp_path / "theirs" / "a.txt").write_text("unsaved\n")
    shutil.move(tmp_path / "theirs", tmp_path / "unplugged")
    assert adopt(_changed(saved, "etl", **theirs)) is None and "theirs" in _git(other, "worktree", "list")
    mine = {"path": str(other / worktree.DIR / "y"), "home": str(other), "branch": "main"}   # placed right, but another project's
    assert adopt(_changed(saved, "etl", **mine)) is None and not (other / ".mentat").exists()


def test_a_chat_takes_no_worktree_of_another_project(tmp_path: Path):
    mine, other = _repo(tmp_path / "mine", {"a.txt": "a\n"}), _repo(tmp_path / "other", {"a.txt": "a\n"})
    a = agent.Agent(mine, "m", ui=agent.JsonUI(out=io.StringIO()), session_file=tmp_path / "s.json")
    for repo in (mine, other):
        o = Orchestrator(mine, "m", ui=a.ui, worktrees=True)
        chatswitch.attach(a, o, worktree.create(repo, "x", None)[0].to_dict())
        assert (o.worktree is not None) == (repo == mine)


def test_a_chat_takes_no_worktrees_of_another_workspace(made: Trees, tmp_path: Path):
    made.ensure("etl", "x")
    saved = json.loads(json.dumps(made.to_dict()))
    assert chatswitch._of_project(saved, made.home) and chatswitch._of_project(saved, made.root)
    others = links.folder([_repo(tmp_path / "other", {"a.txt": "a\n"}), _repo(tmp_path / "third", {"a.txt": "a\n"})])
    assert not chatswitch._of_project(saved, others) and not chatswitch._of_project({"trees": {}}, others)
    shutil.rmtree(made.trees["etl"].path)
    points = [{"sha": "x", "label": "x", "n": 1, "heads": {"etl": "--lock"}}]
    away = _changed(saved, "etl", detached=True)
    assert adopt({**away, "points": points}) is None and not made.trees["etl"].path.exists()


def test_a_run_over_several_projects_leaves_what_the_person_saved_before_it(made: Trees):
    made.ensure("etl", "task"), made.ensure("frontend", "task")
    _write(made, "one", "one")
    start = made.checkpoint("one")["sha"]
    _write(made, "mine")
    kept = worktree.keep_before(made)
    assert list(kept) == ["etl"] and made.dirty()
    _write(made, "", "two")
    entry = {"cp": start, "cp_end": made.checkpoint("two")["sha"], "before": kept}
    assert len(got := runcommits.seen(made, entry)["files"]) == 1 and got[0]["path"].startswith("frontend/")
    assert runcommits.move(made, entry, [got[0]["path"]]).done and _text(made) == ("mine", "one")
