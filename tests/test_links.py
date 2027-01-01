"""mentat's folder as a folder of links to projects that lie anywhere: paths, edits, commands and git per project."""

from __future__ import annotations

import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest

from mentat import access, agent, approvals, checks, facts, links, modes, projects, secretscan, sietch
from test_projects import _agent, _git, _repo


@pytest.fixture
def linked(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("MENTAT_ALLOW_MAIN", raising=False)
    etl = _repo(tmp_path / "work" / "etl", {
        "AGENTS.md": "Amounts are whole cents.", "pkg/__init__.py": "", "pkg/total.py": "def total(xs):\n    return sum(xs)\n",
        "tests/test_total.py": "from pkg.total import total\n\n\ndef test_total():\n    assert total([1, 2]) == 3\n", ".gitignore": "__pycache__/\n"})
    front = _repo(tmp_path / "play" / "frontend", {"src/format.js": "export function money(x) { return x }\n"})
    for d in (etl, front):
        _git(d, "branch", "-m", "main")
    return links.folder([front, etl])


def test_the_same_projects_always_get_the_same_folder(linked: Path, tmp_path: Path):
    etl, front = tmp_path / "work" / "etl", tmp_path / "play" / "frontend"
    assert links.of(linked) == {"etl": etl, "frontend": front}
    assert links.folder([etl, front]) == links.folder([front, etl / "pkg", etl, etl]) == linked
    assert links.folder([etl]) == links.folder([etl, etl / "pkg"]) == etl and links.of(etl) == {}
    assert links.folder([etl, front, tmp_path]) == tmp_path
    (linked / "etl").unlink()
    links.folder([etl, front])
    assert (linked / "etl" / "pkg").is_dir()
    with pytest.raises(ValueError):
        links.folder([etl, tmp_path / "home"])   # it holds the folder of links


def test_two_mentats_can_start_on_the_same_projects_at_once(linked: Path, tmp_path: Path):
    dirs = [tmp_path / "work", tmp_path / "play"]
    with ThreadPoolExecutor(8) as pool:
        for _ in range(20):
            roots = set(pool.map(lambda _: links.folder(dirs), range(8)))
            assert len(roots) == 1 and len(links.of(*roots)) == 2
            shutil.rmtree(*roots)


def test_only_the_projects_that_were_opened_count(linked: Path, tmp_path: Path):
    ws, other = _agent(linked).ws, tmp_path / "other"
    other.mkdir()
    (linked / "x").symlink_to(other)
    assert ws.access.where(other / "f") == "outside" and other not in ws.access.folders
    for name in ("work/etl", "play/frontend"):
        (tmp_path / name).rename(tmp_path / name.replace("/", "-"))
    links._seen.clear()
    assert linked not in ws.access.folders   # links that lead nowhere don't open the folder itself
    assert ws.write_file("notes.md", "x\n").startswith("error:")


def test_a_big_project_leaves_room_in_the_file_list(linked: Path):
    for i in range(401):
        (linked / "etl" / f"f{i}.txt").write_text("")
    listed = _agent(linked).ws.list_files()
    assert "more files in etl (list a subfolder)" in listed and "frontend/src/format.js" in listed


def test_names_that_are_the_same_or_look_like_an_option(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    dirs = [tmp_path / x for x in ("a/app", "b/App", "-P", ".dotfiles", "build")]
    for d in dirs:
        d.mkdir(parents=True)
    root = links.folder(dirs)
    assert sorted(links.of(root)) == ["P", "a-app", "b-App", "build", "dotfiles"] == sorted(projects.inside(root))


def test_files_are_named_through_the_links(linked: Path, tmp_path: Path):
    ws = _agent(linked).ws
    real = tmp_path / "work" / "etl" / "pkg" / "total.py"
    assert ws.rel(ws.raw_path("etl/pkg/total.py")) == ws.rel(ws.raw_path(str(real))) == "etl/pkg/total.py"
    assert "def total" in ws.read_file(str(real)) and "total" in ws.outline("etl/pkg/total.py")
    listed = ws.list_files().splitlines()
    assert "etl/pkg/total.py" in listed and "frontend/src/format.js" in listed
    assert "frontend/src/format.js" in ws.search("money") and "etl/pkg/total.py" in ws.search("def total", "etl")
    seen = projects.context(linked)
    assert "each a git repository of its own: etl and frontend." in seen and "\netl/AGENTS.md:\nAmounts" in seen
    assert "etl/pkg/total.py (3 lines)" in seen and "frontend/src/format.js" in seen


def test_an_edit_lands_in_the_project_on_its_own_branch(linked: Path, tmp_path: Path):
    a = _agent(linked)
    etl = tmp_path / "work" / "etl"
    a.ws.replace_in_file("etl/pkg/total.py", "return sum(xs)", "return sum(xs) + 0")
    assert "+ 0" in (etl / "pkg" / "total.py").read_text() and a.ws.edit_check.root == linked / "etl"
    assert _git(etl, "branch", "--show-current").startswith("mentat/")
    assert _git(tmp_path / "play" / "frontend", "branch", "--show-current") == "main"
    assert [f["path"] for f in facts.gather(linked, [], a.ws.undo)["files"]] == ["etl/pkg/total.py"]
    assert a._run_checks(["etl/pkg/total.py"]) == []
    a.ws.undo_last()
    assert "+ 0" not in (etl / "pkg" / "total.py").read_text()


def test_nothing_is_written_beside_the_links(linked: Path):
    ws = _agent(linked).ws
    for path in ("notes.md", "docs/notes.md"):
        assert ws.write_file(path, "x\n").startswith("error: [fix-arg] nothing written. This folder only links the projects etl, frontend")
    assert sorted(p.name for p in linked.iterdir()) == ["etl", "frontend"]


def test_commands_ask_and_are_guarded_as_in_the_project_alone(linked: Path, tmp_path: Path):
    a = _agent(linked)
    ui, etl = a.ui, tmp_path / "work" / "etl"
    ui.allow, ui.access, ui.hands_off = agent.default_allow(), a.access, []
    for ok in ("cd etl && python3 -m pytest -q", "cat etl/pkg/total.py", f"cat {etl}/pkg/total.py"):
        assert approvals._auto_allowed(ui, ok), ok
    assert not approvals._auto_allowed(ui, "cat etl/../../../work/secret.txt")
    assert approvals.list_zones(ui) == approvals.auto_zones(ui) == [etl, tmp_path / "play" / "frontend"]
    assert a.access.where(etl / "x") == "project" and a.access.where(tmp_path / "work" / "other") == "outside"
    for bad in ("cd etl && git commit -m x", "git -C etl push origin main"):   # no remote, so it could pass for a scratch repository
        assert "NOT RUN" in a.ws.main_git_guard(bad), bad
    (etl / "new.py").write_text("x = 1\n")
    assert secretscan.scan_command("cd etl && git add new.py && git commit -m x", linked, inside=projects.inside(linked)) == []


def test_a_pinned_file_keeps_its_name_in_the_workspace(linked: Path, tmp_path: Path):
    from mentat.context import Store
    assert Store(linked)._rel(str(tmp_path / "work" / "etl" / "AGENTS.md")) == Store(linked)._rel("etl/AGENTS.md") == "etl/AGENTS.md"
    assert checks.detect(linked, ["etl/pkg/total.py"], scoped=True)[-1][1] == "cd etl && python3 -m pytest -q -x tests/test_total.py"


def test_dir_twice_opens_one_chat_for_both_projects(linked: Path, tmp_path: Path, monkeypatch, capsys):
    from mentat import banner, cli
    etl, front = tmp_path / "work" / "etl", tmp_path / "play" / "frontend"
    roots = []
    monkeypatch.setattr(cli.engine, "start", lambda: None)
    monkeypatch.setattr(agent, "json_repl", lambda a, orchestrator=None: roots.append(a.ws.root) or 0)
    run = lambda *argv: cli.cmd_agent(cli.build_parser().parse_args([cli.CHAT, "--json", "--model", "m", *argv]))
    assert run("--dir", str(front), "-C", str(etl)) == run("--dir", str(etl)) == 0
    monkeypatch.chdir(front)
    assert run() == 0 and roots == [linked, etl, front]
    assert run("--dir", str(etl), "--dir", str(tmp_path / "gone")) == run("--dir", str(etl), "--dir", str(tmp_path / "home")) == 1
    assert run("--dir", str(linked)) == 1   # a link planted there isn't a project the person opened
    said = capsys.readouterr()
    assert "not a folder" in said.out + said.err and "holds mentat's own files" in said.out + said.err
    assert "is mentat's own folder" in said.out + said.err
    assert "etl + " in banner.banner("1", "m", "http://127.0.0.1:1", linked, color=False)


@pytest.mark.parametrize("trusted, started", [(["etl", "frontend"], 1), (["etl"], 0)])
def test_each_project_is_trusted_on_its_own(linked: Path, tmp_path: Path, monkeypatch, trusted, started):
    from mentat import cli, tui
    asked, opened = [], []
    monkeypatch.setattr(tui, "trust_check", lambda d: asked.append(d) or d.name in trusted)
    monkeypatch.setattr(cli.engine, "start", lambda: opened.append(1) or (_ for _ in ()).throw(OSError("stop here")))
    for f in (sys.stdin, sys.stdout):
        monkeypatch.setattr(f, "isatty", lambda: True, raising=False)
    dirs = [tmp_path / "work" / "etl", tmp_path / "play" / "frontend"]
    argv = [cli.CHAT, "--model", "m", *(x for d in dirs for x in ("--dir", str(d)))]
    assert cli.cmd_agent(cli.build_parser().parse_args(argv)) == started   # 1: the engine's own error, 0: a "No"
    assert sorted(asked) == sorted(dirs) and len(opened) == started


def test_hands_off_lists_the_projects_not_the_folder_of_links(linked: Path, tmp_path: Path):
    from mentat.access import hands_off_folders
    front = tmp_path / "play" / "frontend"
    (front / ".git").rename(front / "git")
    rows = {r["path"]: r["on"] for r in hands_off_folders(linked, home=tmp_path / "home") if r["kind"] != "download"}
    assert rows == {str(tmp_path / "work" / "etl"): False, str(front): False}


def test_a_cd_to_a_projects_own_path_is_one_to_its_name(linked: Path, tmp_path: Path):
    from mentat.workspace import cd_by_name
    etl = tmp_path / "work" / "etl"
    assert cd_by_name(f"cd {etl} && pytest", linked) == "cd etl && pytest"
    assert cd_by_name(f"cd '{etl}/pkg' && ls", linked) == "cd etl/pkg && ls"
    for same in ("cd etl && pytest", f"cd {tmp_path} && ls", f"cd {etl}/../x && ls", "ls"):
        assert cd_by_name(same, linked) == same
    assert cd_by_name(f"cd {etl} && pytest", etl) == f"cd {etl} && pytest"


def test_hands_off_refuses_the_folder_of_links_and_names_the_projects(linked: Path, tmp_path: Path):
    """It holds no file of a project, so the mode would be on and every edit would still ask (#1296)."""
    a = _agent(linked)
    said = modes.Switch(a).command("/mode hands-off .")
    assert "mode not changed" in said and "etl, frontend" in said and not a.ws.ui.hands_off
    mode, zones, refused, _ = modes.apply_mode(a, "hands-off", [str(linked)])   # --hands-off . does the same
    assert mode == "edit" and not zones and "etl, frontend" in refused[0]
    modes.Switch(a).command("/mode hands-off etl frontend")
    assert a.ws.ui.hands_off == [tmp_path / "work" / "etl", tmp_path / "play" / "frontend"]


def test_links_in_a_circle_lead_nowhere_on_every_python(tmp_path: Path):
    """Python 3.13 and later resolve them to a path. Checks that go by where a path leads would take it for a place."""
    proj, home = tmp_path / "proj", tmp_path / "home"
    proj.mkdir(), home.mkdir()
    (proj / "loop").symlink_to("loop"), (proj / "a").symlink_to("b"), (proj / "b").symlink_to("a"), (proj / "gone").symlink_to("nowhere")
    (home / "L").symlink_to(proj / "back"), (proj / "back").symlink_to(home / "L")
    for name in ("loop", "a", "loop/x"):
        with pytest.raises(RuntimeError):
            links.real(proj / name)
    assert links.real(proj / "gone") == proj / "nowhere"  # not there yet is no circle
    acc = access.Access(proj, home=home)
    ui = SimpleNamespace(access=acc, hands_off=[proj], edit_held=False)
    assert approvals.in_hands_off(ui, "new.txt") and not approvals.in_hands_off(ui, "loop/x")
    assert acc._path_ok("./new.txt") and not acc._path_ok("./loop/x")
    assert approvals._names_other_folder(acc, "cat ../proj/loop") and not approvals._names_other_folder(acc, "cat ../proj/new.txt")
    assert sietch._plainly(str(home / "L"), proj) == [] and sietch._plainly(str(home / "x"), proj) == [home / "x"]
    assert list(approvals._folders_after_cd(ui, "cd loop && ls", proj)[("ls",)]) == [proj]
