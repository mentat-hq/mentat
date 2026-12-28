"""Per-worker worktrees and checkpoints: the first change moves the work off the person's checkout, each finished
step is a commit the harness makes, and any checkpoint can be restored (as a new commit)."""
import json
import os
import subprocess
from pathlib import Path

import pytest

from mentat import access, agent, approvals, chatswitch, context, worktree


def _git(root, *args):
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


class UI(agent.TerminalUI):
    def __init__(self):
        super().__init__(allow=agent.split_allow(None), auto_edit=True)
        self.events = []

    def emit(self, ev):
        self.events.append(ev)

    def info(self, text):
        pass

    def approve_edit(self, *a, **k):
        return True

    def approve_command(self, command):
        return True


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.delenv("MENTAT_ALLOW_MAIN", raising=False)
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.name", "t")
    _git(tmp_path, "config", "user.email", "t@t")
    (tmp_path / "a.py").write_text("x = 1\n")
    _git(tmp_path, "add", "a.py")
    _git(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path


@pytest.fixture
def ws(repo):
    w = agent.Workspace(repo, UI())
    w.use_worktree = True
    w.task_hint = "Original request: fix the x value"
    return w


def test_first_write_moves_into_a_worktree(ws, repo):
    out = ws.write_file("a.py", "x = 2\n")
    assert ws.worktree is not None and ws.worktree.branch == "mentat/fix-the-x-value"
    assert ws.root == ws.worktree.path and ws.home == repo
    assert (ws.root / "a.py").read_text() == "x = 2\n"
    assert (repo / "a.py").read_text() == "x = 1\n"  # the person's checkout is untouched
    assert _git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    assert _git(repo, "status", "--porcelain") == ""  # the worktrees folder is excluded
    assert "worktree" in out
    assert any(e["type"] == "worktree" for e in ws.ui.events)


def test_reads_stay_in_the_checkout_until_a_change(ws, repo):
    assert "x = 1" in ws.read_file("a.py")
    ws.run_command("git status")  # allowlisted, read-only
    assert ws.worktree is None


def test_a_command_that_may_write_moves_first(ws, repo):
    ws.run_command("echo y > b.txt")
    assert ws.worktree is not None
    assert (ws.root / "b.txt").exists() and not (repo / "b.txt").exists()


def test_absolute_paths_into_the_checkout_are_mapped(ws, repo):
    ws.write_file("a.py", "x = 2\n")
    ws.write_file(str(repo / "c.py"), "c = 3\n")
    assert (ws.root / "c.py").exists() and not (repo / "c.py").exists()
    ws.run_command(f"cat {repo}/c.py > {repo}/d.py")
    assert (ws.root / "d.py").read_text() == "c = 3\n"


@pytest.fixture
def two(tmp_path, monkeypatch):
    """etl, a repository with its project in it or in etl/src, and frontend, a folder beside it."""
    etl, front = tmp_path / "etl", tmp_path / "frontend"
    for d in (etl / "src", front):
        d.mkdir(parents=True)
    monkeypatch.delenv("MENTAT_ALLOW_MAIN", raising=False)
    _git(etl, "init", "-q", "-b", "main")
    _git(etl, "config", "user.name", "t")
    _git(etl, "config", "user.email", "t@t")
    (etl / "README.md").write_text("etl\n")
    (etl / "src" / "a.py").write_text("x = 1\n")
    (front / "main.js").write_text("front\n")
    _git(etl, "add", "-A")
    _git(etl, "commit", "-q", "-m", "init")

    def start(project):
        w = agent.Workspace(project, UI())
        w.use_worktree = True
        w.access = access.Access(project)
        return w
    return etl, front, start


@pytest.mark.parametrize("project, up", [("", "../"), ("src", "../../")])
def test_a_path_to_the_folder_beside_the_project_means_the_same_after_the_move(two, project, up):
    etl, front, start = two
    w = start(etl / project)
    assert w.raw_path(up + "frontend/main.js") == front / "main.js"
    w.write_file("new.py", "n = 1\n")
    assert w.worktree is not None and w.raw_path(up + "frontend/main.js") == front / "main.js"
    w.write_file(up + "frontend/new.js", "hello\n")
    assert (front / "new.js").read_text() == "hello\n"
    assert [d.name for d in (etl / ".mentat" / "worktrees").iterdir()] == [w.worktree.path.name]
    assert w.raw_path(f"{up}etl/{project}/new.py") == w.root / "new.py"   # the project's own files stay the worktree's
    out = "../" * (len(w.root.relative_to(etl).parts) + 1)
    assert w.raw_path(out + "frontend/main.js") == front / "main.js"   # counted from the worktree, as pwd shows it


def test_a_path_further_up_means_the_same_after_the_move(tmp_path, repo):
    far = tmp_path / "dev" / "org" / "etl"   # three levels up is this project's own folder when counted from the worktree
    (tmp_path / "notes").mkdir()
    subprocess.run(["git", "clone", "-q", str(repo), str(far)], check=True, capture_output=True)
    w = agent.Workspace(far, UI())
    w.use_worktree = True
    w.write_file("a.py", "x = 2\n")
    assert w.worktree is not None
    assert w.raw_path("../../new.md") == tmp_path / "dev" / "new.md"
    assert w.raw_path("../../../notes/x.md") == tmp_path / "notes" / "x.md"
    assert w.raw_path("../../../a.py") == w.root / "a.py"   # counted from the worktree: the checkout's file, so the worktree's


def test_a_path_up_inside_the_repository_stays_in_the_worktree(two):
    etl, _front, start = two
    w = start(etl / "src")
    w.write_file("a.py", "x = 2\n")
    w.ui.approve_access = lambda path, kind, choices: "once"   # outside the project folder: as for reading it
    w.write_file("../README.md", "changed\n")
    assert (w.worktree.path / "README.md").read_text() == "changed\n" and (etl / "README.md").read_text() == "etl\n"


def test_hands_off_asks_about_a_folder_that_is_not_ticked_and_names_where_the_file_goes(two):
    etl, front, start = two
    w, asked = start(etl), []
    w.write_file("a.py", "x = 2\n")
    w.ui.access, w.ui.auto_edit, w.ui.hands_off = w.access, False, [etl]
    w.ui.approve_edit = lambda *a, **k: agent.TerminalUI.approve_edit(w.ui, *a, **k)
    w.ui._yes = lambda text, *a: asked.append(text) or False
    assert "rejected" in w.write_file("../frontend/new.js", "hello\n")
    assert len(asked) == 1 and str(front / "new.js") in asked[0] and not (front / "new.js").exists()
    w.ui.hands_off = [etl, front]
    w.write_file("../frontend/new.js", "hello\n")
    assert len(asked) == 1 and (front / "new.js").exists()


def test_uncommitted_changes_come_along(repo):
    (repo / "a.py").write_text("x = 5\n")
    w = agent.Workspace(repo, UI())
    w.use_worktree = True
    w.write_file("b.py", "b = 1\n")
    assert (w.root / "a.py").read_text() == "x = 5\n"
    assert (repo / "a.py").read_text() == "x = 5\n"


def test_checkpoints_and_restore(ws, repo):
    ws.write_file("a.py", "x = 2\n")
    cp1 = ws.checkpoint("step 1: set x to 2")
    ws.write_file("a.py", "x = 3\n")
    ws.write_file("b.py", "b = 1\n")
    cp2 = ws.checkpoint("step 2: set x to 3, add b")
    assert cp1 and cp2 and cp2["n"] == 2 and "b.py" in cp2["files"]
    assert ws.checkpoint("nothing new") is None
    assert [c["label"] for c in worktree.list_checkpoints(ws.worktree)] == ["step 1: set x to 2",
                                                                            "step 2: set x to 3, add b"]
    ok, msg = worktree.restore(ws.worktree, cp1["sha"])
    assert ok, msg
    assert (ws.root / "a.py").read_text() == "x = 2\n" and not (ws.root / "b.py").exists()
    # the undo is a commit too, so it can be undone
    ok, _ = worktree.restore(ws.worktree, cp2["sha"])
    assert ok and (ws.root / "b.py").exists()
    ok, _ = worktree.restore(ws.worktree, ws.worktree.base)
    assert ok and (ws.root / "a.py").read_text() == "x = 1\n"
    assert not worktree.restore(ws.worktree, "0" * 40)[0]
    assert _git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"


def test_checklist_step_done_is_a_checkpoint(repo):
    a = agent.Agent(repo, "m", UI())
    a.ws.use_worktree = True
    a.checklist({"steps": "change a\ncheck it", "done": 0})
    a.ws.write_file("a.py", "x = 9\n")
    assert str(a.ws.root) in a.messages[0]["content"]  # the system prompt names the worktree now
    a.checklist({"done": 1})
    cps = worktree.list_checkpoints(a.ws.worktree)
    assert [c["label"] for c in cps] == ["step 1: change a"]
    assert any(e["type"] == "checkpoint" for e in a.ui.events)


@pytest.mark.parametrize("sub", ["", "app"])
def test_what_a_worker_saves_from_its_worktree_is_in_the_projects_context(repo, monkeypatch, tmp_path_factory, sub):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path_factory.mktemp("data")))
    proj = repo / sub
    proj.mkdir(exist_ok=True)
    (proj / "b.py").write_text("y = 1\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "b")
    store = context.Store(proj)
    store.pin("b.py")
    (proj / "todo.txt").write_text("ship it\n")  # untracked, so the worktree has no copy
    store.pin("todo.txt")
    a = agent.Agent(proj, "m", UI())
    a.ws.use_worktree = True
    a.ws.write_file("b.py", "y = 2\n")
    assert a.ws.root != proj
    a.context_tool("note", {"text": "use uv"})
    a.context_tool("save_item", {"file": "plan.md", "content": "# Plan"})
    data = store.load()
    assert data["notes"][0]["text"] == "use uv" and data["saved"][0]["name"] == "plan.md"
    assert data["root"] == str(proj)
    assert a.context_tool("read_saved", {"file": "plan.md"}) == "# Plan"
    assert [d.name for d in context.base_dir().iterdir()] == [context.key(proj)]  # no second store
    # A follow-up worker that starts in the worktree gets the notes, and the pin as the file is there.
    prompt = agent.Agent(a.ws.root, "m", UI()).messages[0]["content"]
    assert "- use uv" in prompt and "Pinned file b.py:\ny = 2" in prompt
    assert "Pinned file todo.txt:\nship it" in prompt


def test_a_folder_outside_a_worktree_is_its_own_project(tmp_path):
    for sub in ("", ".mentat", ".mentat/worktrees", "worktrees/task"):
        assert worktree.project_of(tmp_path / sub) == tmp_path / sub


def test_not_a_git_repo_edits_in_place(tmp_path):
    w = agent.Workspace(tmp_path, UI())
    w.use_worktree = True
    w.write_file("a.txt", "hi\n")
    assert w.worktree is None and (tmp_path / "a.txt").exists()


def test_orchestrator_keeps_one_worktree_per_chat(repo, tmp_path):
    from mentat.orchestrator import Orchestrator

    class W:
        def __init__(self, root, model, ui=None, **kw):
            self.ws = agent.Workspace(Path(root), ui)
            self.ws.task_hint = "add things"
            self.actions = []

        def run(self, brief, images=None):
            n = len(list(self.ws.root.glob("f*.txt")))
            self.ws.write_file(f"f{n}.txt", "x\n")
            return "Done: wrote a file"

    logs = tmp_path / "logs"
    o = Orchestrator(repo, "m", ui=UI(), worker_factory=W, worktrees=True, transcript_dir=logs,
                     chat_fn=lambda *a, **k: {"message": {"content": "", "tool_calls": [
                         {"function": {"name": "dispatch_worker", "arguments": {}}}]}})
    told = []
    o.ui.emit = lambda ev: told.append(ev) if ev["type"] == "worktree" else None
    out1 = o.run("add a file")
    out2 = o.run("add another")
    wt = o.worktree
    # A second worker says which worktree it goes on in: after a reload the window doesn't know it (#801).
    assert [(e["path"], e.get("adopted", False)) for e in told] == [(str(wt.path), False), (str(wt.path), True)]
    assert told[1]["began"] == told[0]["base"] != told[1]["base"]
    assert wt is not None and (wt.path / "f0.txt").exists() and (wt.path / "f1.txt").exists()
    assert len(worktree.list_checkpoints(wt)) == 2
    assert wt.branch in out1 and "2 checkpoints, each one can be undone" in out2
    # The worker's own commit is no checkpoint: the last live run of #311 offered an undo that the steps don't have.
    (wt.path / "own.txt").write_text("x\n")
    worktree.git(wt.path, "add", "own.txt")
    assert worktree.git(wt.path, "commit", "-qm", "Add own.txt")[0] == 0
    assert "2 checkpoints" in o.worktree_line() and len(worktree.list_checkpoints(wt)) == 3
    base, wt.base = wt.base, worktree.git(wt.path, "rev-parse", "HEAD~1")[1]
    assert "undone" not in o.worktree_line() and str(wt.path.name) in o.worktree_line()
    wt.base = base
    assert not (repo / "f0.txt").exists()
    # a reloaded window picks the same worktree back up, also where it was noted before chats had records
    a = agent.Agent(repo, "m", ui=UI(), session_file=tmp_path / "s.json")
    a.messages.append({"role": "user", "content": "add a file"})
    logs.mkdir(exist_ok=True)
    (logs / "worktree.json").write_text(json.dumps(wt.to_dict()))
    o2 = Orchestrator(repo, "m", ui=UI(), worker_factory=W, worktrees=True, transcript_dir=logs)
    chatswitch.attach(a, o2, chatswitch.old_note(a, o2))
    assert o2.worktree is not None and o2.worktree.path == wt.path and not (logs / "worktree.json").exists()
    ok, msg = o2.restore_checkpoint(worktree.list_checkpoints(wt)[0]["sha"])
    assert ok, msg
    assert not (wt.path / "f1.txt").exists()
    o2.clear()
    assert o2.worktree is None and (wt.path / "f0.txt").exists()  # the work stays on its branch


def test_worktree_is_remembered_before_the_run_ends(repo, tmp_path):
    # Dec 18, mentat on #10: the run was killed mid-way (like a window reload), its worktree was never noted,
    # and "continue" started a new worktree from main while the edits sat in the old one.
    from mentat.orchestrator import Orchestrator

    class Killed(BaseException):
        pass

    class W:
        def __init__(self, root, model, ui=None, **kw):
            self.ws = agent.Workspace(Path(root), ui)
            self.ws.task_hint = "remove the old code"
            self.actions = []

        def run(self, brief, images=None):
            self.ws.write_file("half.txt", "half done\n")
            assert "remove-the-old-code" in (tmp_path / "s.chat.json").read_text()  # saved already, mid-run
            raise Killed()

    def window():
        a = agent.Agent(repo, "m", ui=UI(), session_file=tmp_path / "s.json")
        a.load_session()
        o = Orchestrator(repo, "m", ui=UI(), worker_factory=W, worktrees=True, transcript_dir=tmp_path / "logs",
                         chat_fn=lambda *a, **k: {"message": {"content": "", "tool_calls": [
                             {"function": {"name": "dispatch_worker", "arguments": {}}}]}})
        chatswitch.attach(a, o, a.chat_record.data["worktree"])
        return a, o

    a, o = window()
    a.messages.append({"role": "user", "content": "remove the old code"})
    a.save_session()
    with pytest.raises(Killed):
        o.run("remove the old code")
    _a, o2 = window()
    assert o2.worktree is not None and (o2.worktree.path / "half.txt").exists()


def test_pushed_claim_is_checked_against_git(repo, tmp_path):
    # #208: PR 207's summary said "The changes have been pushed" while the test fix was a local commit only
    from mentat.orchestrator import check_claims
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", str(origin))
    _git(repo, "remote", "add", "origin", str(origin))
    wt, _ = worktree.create(repo, "fix the thing")
    _git(wt.path, "push", "-q", "-u", "origin", wt.branch)
    assert worktree.unpushed(wt) == 0
    (wt.path / "a.py").write_text("x = 2\n")
    worktree.checkpoint(wt, "fix the test")
    assert worktree.unpushed(wt) == 1
    acts = [{"kind": "command", "what": f"git push origin {wt.branch}", "status": "ok"}]
    note = check_claims("The changes have been pushed.", acts, worktree.unpushed(wt))
    assert "1 commit on this branch is not pushed yet" in note
    assert check_claims("The changes have been pushed.", acts, 0) == ""


def test_merge_waits_for_a_passing_test_run_after_the_last_edit(ws):
    import sys

    ws.use_worktree = False
    ws.write_file("a.py", "x = 2\n")
    (ws.root / "test_ok.py").write_text("def test_ok():\n    assert True\n")
    (ws.root / "test_fail.py").write_text("def test_fail():\n    assert False\n")
    out = ws.run_command("gh pr merge 207 --auto --squash")
    assert out.startswith("error: [fix-arg] NOT RUN: run the project's tests first")
    fail_cmd = f"{sys.executable} -m pytest -q -p no:cacheprovider test_fail.py"
    pass_cmd = f"{sys.executable} -m pytest -q -p no:cacheprovider test_ok.py"
    assert ws.run_command(fail_cmd).startswith("FAILED")  # a failing test run doesn't count
    assert ws.run_command("echo gh pr merge 207 --auto").startswith("error: [fix-arg] NOT RUN")
    assert ws.run_command(pass_cmd).startswith("exit code 0")
    assert ws.run_command("echo gh pr merge 207 --auto").startswith("exit code 0")
    ws.write_file("a.py", "x = 3\n")
    assert ws.run_command("gh pr merge 207 --auto --squash").startswith("error: [fix-arg] NOT RUN")


def test_scratch_files_include_ones_a_checkpoint_already_committed(tmp_path):
    # In a worker worktree each step is committed, so a scratch file may already be in a checkpoint (#122).
    import subprocess as sp
    def g(*a):
        sp.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=tmp_path, check=True, capture_output=True)
    g("init", "-q")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("")
    g("add", "-A"); g("commit", "-qm", "base")
    base = sp.run(["git", "rev-parse", "HEAD"], cwd=tmp_path, check=True, capture_output=True, text=True).stdout.strip()
    (tmp_path / "test_fix.py").write_text("x\n")
    g("add", "-A"); g("commit", "-qm", "checkpoint")
    (tmp_path / "scratch.sh").write_text("x\n")
    assert worktree.scratch_files(tmp_path, base) == ["scratch.sh", "test_fix.py"]
    assert worktree.scratch_files(tmp_path) == ["scratch.sh"]  # no base: only untracked ones
    assert worktree.remove_scratch(tmp_path, base, keep={"scratch.sh"}) == ["test_fix.py"]


def test_scratch_files_catch_check_and_repro_unless_requested(tmp_path):
    import subprocess as sp
    sp.run(["git", "init", "-q"], cwd=tmp_path, check=True, capture_output=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("")
    (tmp_path / "check_extensions.py").write_text("x\n")
    (tmp_path / "repro_bug.py").write_text("x\n")
    assert worktree.scratch_files(tmp_path) == ["check_extensions.py", "repro_bug.py"]
    assert worktree.scratch_files(tmp_path, request="keep check_extensions.py and repro_bug.py") == []
    assert worktree.scratch_files(tmp_path, request="only keep check_extensions.py") == ["repro_bug.py"]


def test_worktree_strips_git_rules_and_blocks_branch_switch(ws):
    from mentat import agent

    ws.use_worktree = True
    stripped = ws.rules_for(agent.DEFAULT_RULES)
    assert "Never work directly on main" not in stripped
    assert "isolated worktree" in stripped
    assert "Warnings and errors" in stripped
    assert ("do not switch or create branches, commit, push, or run destructive git commands. Just edit files and run "
            "tests.") in stripped
    for ws.asked, has, not_ in (("commit", "do not push", "git push"), ("push", "git push -u origin HEAD", "gh pr create"),
                                ("pr", "gh pr create", "do not push")):
        rules = ws.rules_for(agent.DEFAULT_RULES)
        assert has in rules and not_ not in rules and "Do not switch or create branches" in rules
        assert "Never skip hooks" in rules and "Just edit files" not in rules
    ws.target_branch = "fix/x"
    assert "git push origin HEAD:fix/x" in ws.rules_for(agent.DEFAULT_RULES)
    out = ws.run_command("git fetch && git checkout -b mentat/hijack origin/main")
    assert out.startswith("error: [fix-arg] NOT RUN:") and "isolated worktree" in out
    assert worktree.branch_switch_blocked("git switch -c other")
    assert worktree.branch_switch_blocked("git checkout origin/main")
    assert worktree.branch_switch_blocked("git checkout -q -b foo")
    assert worktree.branch_switch_blocked("git branch --move renamed")
    assert not worktree.branch_switch_blocked('echo "do not run git switch -c foo"')
    assert not worktree.branch_switch_blocked('git commit -m "block git switch in worktrees"')
    assert not worktree.branch_switch_blocked("git checkout -- a.py")


def test_create_with_branch_not_checked_out(repo):
    _git(repo, "checkout", "-q", "-b", "pr/feat")
    (repo / "pr.txt").write_text("from pr\n")
    _git(repo, "add", "pr.txt")
    _git(repo, "commit", "-q", "-m", "pr commit")
    tip = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", "main")

    wt, why = worktree.create(repo, "fix pr feat", branch="pr/feat")
    assert why == "" and wt is not None
    assert wt.branch == "pr/feat" and not wt.detached and wt.base == tip
    assert _git(wt.path, "rev-parse", "--abbrev-ref", "HEAD") == "pr/feat"
    assert (wt.path / "pr.txt").read_text() == "from pr\n"
    assert _git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"

    missing, err = worktree.create(repo, "missing", branch="pr/does-not-exist")
    assert missing is None and "not found" in err


def test_create_with_branch_checked_out_uses_detached_worktree(ws, repo):
    _git(repo, "checkout", "-q", "-b", "pr/active")
    (repo / "active.txt").write_text("active\n")
    _git(repo, "add", "active.txt")
    _git(repo, "commit", "-q", "-m", "active commit")
    tip = _git(repo, "rev-parse", "HEAD")

    ws.target_branch = "pr/active"
    out = ws.write_file("b.py", "y = 1\n")
    wt = ws.worktree
    assert wt is not None and wt.detached is True and wt.branch == "pr/active" and wt.base == tip
    assert _git(wt.path, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD"
    assert _git(wt.path, "rev-parse", "HEAD") == tip
    assert (wt.path / "active.txt").read_text() == "active\n"
    assert _git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "pr/active"
    assert "detached" in out and "HEAD:pr/active" in out
    assert worktree.adopt(wt.to_dict()).detached is True
    # note is shown only once (when the worktree is created)
    out2 = ws.write_file("c.py", "z = 1\n")
    assert "HEAD:pr/active" not in out2


def test_already_checked_out_hint_appended(repo, tmp_path):
    import sys

    other_wt = tmp_path / "other-wt"
    _git(repo, "worktree", "add", "-q", "-b", "pr/busy", str(other_wt))
    ws = agent.Workspace(repo, UI())
    ws.use_worktree = False

    out = ws.run_command("git checkout pr/busy")
    assert out.startswith("FAILED")
    assert "checked out in another worktree" in out
    assert "don't retry checkout/switch" in out
    assert "git push origin HEAD:pr/busy" in out

    # Also cover git's alternate phrasing ("is already checked out at").
    out2 = ws.run_command(
        f"{sys.executable} -c \"import sys; print(\\\"fatal: 'pr/alt' is already checked out at '/x'\\\"); sys.exit(128)\""
    )
    assert out2.startswith("FAILED")
    assert "checked out in another worktree" in out2
    assert "git push origin HEAD:pr/alt" in out2


def test_orchestrator_dispatch_branch_reaches_create(repo, tmp_path):
    from mentat.orchestrator import ORCHESTRATOR_SYSTEM, ORCHESTRATOR_TOOLS, Orchestrator

    dispatch = next(t for t in ORCHESTRATOR_TOOLS if t["function"]["name"] == "dispatch_worker")["function"]
    assert "branch" in dispatch["parameters"]["properties"]
    assert "branch" not in dispatch["parameters"]["required"]
    assert "branch=" in ORCHESTRATOR_SYSTEM

    # 1) PR branch checked out in main -> detached worktree and HEAD:<branch> note.
    _git(repo, "checkout", "-q", "-b", "pr/627")
    seen = []

    class W:
        def __init__(self, root, model, ui=None, **kw):
            self.ws = agent.Workspace(Path(root), ui)
            self.actions = []

        def run(self, brief, images=None):
            seen.append(self.ws.target_branch)
            self.ws.write_file("fix.txt", "ok\n")
            return "Done"

    o = Orchestrator(repo, "m", ui=UI(), worker_factory=W, worktrees=True, transcript_dir=tmp_path / "logs",
                     chat_fn=lambda *a, **k: {"message": {"content": "", "tool_calls": [
                         {"function": {"name": "dispatch_worker",
                                       "arguments": {"notes": "fix conflict", "branch": "pr/627"}}}]}})
    out = o.run("fix PR 627")
    assert seen == ["pr/627"]
    assert o.worktree is not None and o.worktree.branch == "pr/627" and o.worktree.detached is True
    assert "HEAD:pr/627" in out
    assert _git(o.worktree.path, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD"
    assert _git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "pr/627"

    # 2) Unused worktree on a non-mentat branch: clear() must not delete that branch.
    _git(repo, "checkout", "-q", "main")
    _git(repo, "branch", "pr/idle")

    class IdleW:
        def __init__(self, root, model, ui=None, **kw):
            self.ws = agent.Workspace(Path(root), ui)
            self.actions = []

        def run(self, brief, images=None):
            self.ws.ensure_worktree()
            return "Done"

    o2 = Orchestrator(repo, "m", ui=UI(), worker_factory=IdleW, worktrees=True, transcript_dir=tmp_path / "logs2",
                      chat_fn=lambda *a, **k: {"message": {"content": "", "tool_calls": [
                          {"function": {"name": "dispatch_worker",
                                        "arguments": {"notes": "check PR", "branch": "pr/idle"}}}]}})
    o2.run("check PR idle")
    assert o2.worktree is not None and o2.worktree.branch == "pr/idle" and not o2.worktree.detached
    o2.clear()
    assert o2.worktree is None
    assert _git(repo, "rev-parse", "--verify", "refs/heads/pr/idle")


def test_orchestrator_mid_chat_branch_replaces_mentat_worktree(repo, tmp_path):
    from mentat.orchestrator import Orchestrator

    _git(repo, "branch", "pr/correct")
    calls = iter([
        {"notes": "first try"},
        {"notes": "use PR branch", "branch": "pr/correct"},
        {"notes": "follow-up on PR branch"},
    ])

    n_calls = 0

    class W:
        def __init__(self, root, model, ui=None, **kw):
            self.ws = agent.Workspace(Path(root), ui)
            self.actions = []

        def run(self, brief, images=None):
            nonlocal n_calls
            self.ws.write_file(f"f{n_calls}.txt", "x\n")
            n_calls += 1
            return "Done"

    o = Orchestrator(repo, "m", ui=UI(), worker_factory=W, worktrees=True, transcript_dir=tmp_path / "logs",
                     chat_fn=lambda *a, **k: {"message": {"content": "", "tool_calls": [
                         {"function": {"name": "dispatch_worker", "arguments": next(calls)}}]}})
    o.run("first task")
    first_wt = o.worktree
    assert first_wt is not None and first_wt.branch.startswith("mentat/")

    o.run("second task on PR")
    second_wt = o.worktree
    assert second_wt is not None and second_wt.branch == "pr/correct" and not second_wt.detached
    assert second_wt.path != first_wt.path
    assert first_wt.path.exists()  # used worktree is kept, not deleted
    assert (second_wt.path / "f1.txt").exists() and not (second_wt.path / "f0.txt").exists()

    # Subsequent dispatch without branch stays on the PR worktree.
    o.run("third task")
    assert o.worktree is not None and o.worktree.path == second_wt.path

    # Switching away from an unused mentat/ worktree removes it and deletes its mentat/ branch.
    _git(repo, "branch", "pr/other")
    calls2 = iter([{"notes": "empty"}, {"notes": "switch", "branch": "pr/other"}])

    class EmptyFirstW:
        def __init__(self, root, model, ui=None, **kw):
            self.ws = agent.Workspace(Path(root), ui)
            self.actions = []

        def run(self, brief, images=None):
            self.ws.ensure_worktree()
            return "Done"

    o2 = Orchestrator(repo, "m", ui=UI(), worker_factory=EmptyFirstW, worktrees=True, transcript_dir=tmp_path / "logs2",
                      chat_fn=lambda *a, **k: {"message": {"content": "", "tool_calls": [
                          {"function": {"name": "dispatch_worker", "arguments": next(calls2)}}]}})
    o2.run("empty first")
    empty_wt = o2.worktree
    assert empty_wt is not None and empty_wt.branch.startswith("mentat/")
    o2.run("switch to pr/other")
    assert o2.worktree is not None and o2.worktree.branch == "pr/other"
    assert not empty_wt.path.exists()


def test_a_cd_to_the_checkout_or_the_worktree_runs_in_the_worktree(repo):
    ui = agent.TerminalUI(allow=["cat"], color=False)
    ui._yes = lambda q: False
    w = agent.Workspace(repo, ui)
    w.use_worktree = True
    assert "x = 1" in w.run_command(f"cd {repo} && cat a.py") and w.worktree is None  # only reads: no worktree yet
    w.ensure_worktree()
    (w.root / "a.py").write_text("x = 2\n")
    for folder in (repo, w.root):
        assert "x = 2" in w.run_command(f"cd {folder} && cat a.py"), folder
    (repo / "sub").mkdir()
    assert "NOT RUN" in w.run_command(f"cd {repo}/sub && cat ../a.py")


@pytest.mark.parametrize("dirty", [False, True])
def test_submodules_stay_in_a_new_worktree(ws, repo, tmp_path_factory, dirty):
    lib = tmp_path_factory.mktemp("lib")
    _git(lib, "init", "-q", "-b", "main")
    _git(lib, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "lib")
    _git(repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(lib), "vendor/sub")
    _git(repo, "commit", "-qm", "with a submodule")
    _git(repo, "config", "submodule.recurse", "true")
    if dirty:
        (repo / "a.py").write_text("x = 5\n")
    ws.write_file("a.py", "x = 2\n")
    assert _git(ws.root, "status", "--porcelain") == "M a.py"
    one = ws.checkpoint("one")
    assert one["files"] == ["a.py"]
    ws.write_file("a.py", "x = 3\n")
    ws.checkpoint("two")
    assert worktree.restore(ws.worktree, one["sha"])[0]
    assert (ws.root / "a.py").read_text() == "x = 2\n" and _git(ws.root, "status", "--porcelain") == ""
    assert ws.worktree.path.joinpath("vendor/sub").is_dir() and "160000" in _git(ws.root, "ls-tree", "HEAD", "vendor/sub")


@pytest.fixture
def lib(repo, tmp_path_factory, monkeypatch):
    """A submodule vendor/sub in the project, whose `lib` has a second commit."""
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    lib = tmp_path_factory.mktemp("lib")
    _git(lib, "init", "-q", "-b", "main")
    for n in "12":
        (lib / "f.py").write_text(f"v = {n}\n")
        _git(lib, "add", ".")
        _git(lib, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", n)
    _git(repo, "submodule", "--quiet", "add", str(lib), "vendor/sub")
    _git(repo, "commit", "-qm", "with a submodule")
    return lib


@pytest.mark.parametrize("other", [False, True])
def test_a_moved_and_a_new_submodule_come_along(ws, repo, lib, other):
    old = _git(lib, "rev-parse", "HEAD~1")
    _git(repo / "vendor/sub", "checkout", "-q", old)
    _git(repo, "submodule", "--quiet", "add", str(lib), "new one")
    if other:
        (repo / "a.py").write_text("x = 5\n")
    before = _git(repo, "status", "--porcelain")
    ws.write_file("b.py", "y = 1\n")
    assert ws.checkpoint("one")
    assert f"160000 commit {old}\tvendor/sub" in _git(ws.root, "ls-tree", "HEAD", "vendor/sub")
    assert "160000 commit" in _git(ws.root, "ls-tree", "HEAD", "new one") and "new one" in (ws.root / ".gitmodules").read_text()
    assert worktree.restore(ws.worktree, ws.worktree.base)[0]   # back to the start: with what the person had
    assert old in _git(ws.root, "ls-tree", "HEAD", "vendor/sub") and "160000" in _git(ws.root, "ls-tree", "HEAD", "new one")
    assert not (ws.root / "b.py").exists() and _git(repo, "status", "--porcelain") == before


def test_odd_names_and_folders_beside_submodules(ws, repo, lib):
    (repo / "d").mkdir()
    (repo / "d/x").write_text("x")
    Path(os.fsdecode(bytes(repo) + b"/caf\xe9.txt")).write_text("x")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "a folder, and a name that is no UTF-8")
    _git(repo, "rm", "-qr", "d")
    _git(repo, "submodule", "--quiet", "add", str(lib), "d")   # a submodule in place of the folder
    _git(repo, "submodule", "--quiet", "deinit", "-f", "vendor/sub")
    (repo / "vendor/sub/.git").mkdir(parents=True)   # empty: git answers for the project around it
    ws.write_file("a.py", "x = 2\n")
    assert ws.checkpoint("one")
    assert "160000 commit" in _git(ws.root, "ls-tree", "HEAD", "d") and _git(lib, "rev-parse", "HEAD") in _git(ws.root, "ls-tree", "HEAD", "vendor/sub")


@pytest.mark.parametrize("boxed", [True, False])
def test_a_worktree_with_edits_inside_a_submodule_is_kept(ws, lib, monkeypatch, boxed):
    ws.ensure_worktree()
    assert worktree.unused(ws.worktree)
    _git(ws.root, "submodule", "--quiet", "update", "--init")
    if boxed:
        assert worktree.unused(ws.worktree) or not approvals.sandbox_ready()
    else:
        monkeypatch.setattr(approvals, "sandbox_argv", lambda *a, **k: None)
    (ws.root / "vendor/sub/f.py").write_text("v = 3\n")
    worktree.drop_unused(ws.worktree)
    assert (ws.root / "vendor/sub/f.py").read_text() == "v = 3\n"


def test_a_hard_reset_leaves_an_empty_submodule_alone(ws, repo, lib):
    _git(repo, "config", "submodule.recurse", "true")
    ws.write_file("a.py", "x = 2\n")
    assert "fatal" not in ws.run_command("git reset --hard")
    assert _git(ws.root, "status", "--porcelain") == "" and (ws.root / "a.py").read_text() == "x = 1\n"
    assert worktree.submodule_env(ws.worktree, {"GIT_CONFIG_COUNT": "2"})["GIT_CONFIG_KEY_2"] == "submodule.recurse"
    _git(ws.root, "submodule", "--quiet", "update", "--init")
    assert worktree.submodule_env(ws.worktree, {}) == {}   # git can follow the setting in a filled one


@pytest.mark.parametrize("boxed", [True, False])
def test_a_new_repository_inside_keeps_the_undo_points(ws, monkeypatch, boxed):
    if not boxed:
        monkeypatch.setattr(approvals, "sandbox_argv", lambda *a, **k: None)
    ws.write_file("a.py", "x = 2\n")
    for name in ("sub [1]", "deep/er"):   # `git init` and no commit yet: `git add -A` stops there
        (sub := ws.root / name).mkdir(parents=True)
        _git(sub, "init", "-q")
        (sub / "n.py").write_text("n = 1\n")
    first = ws.checkpoint("one")
    assert first["files"] == ["a.py"] and not worktree.dirty(ws.worktree) and ws.checkpoint("nothing new") is None
    (ws.root / "deep/b.py").write_text("y = 1\n")
    ws.write_file("a.py", "x = 3\n")
    assert ws.checkpoint("two")["files"] == ["a.py", "deep/b.py"]
    assert worktree.restore(ws.worktree, first["sha"])[0] and (ws.root / "a.py").read_text() == "x = 2\n"
    assert (ws.root / "deep/er/n.py").exists()


def test_a_worktree_with_only_a_new_repository_is_kept(ws):
    ws.ensure_worktree()
    assert worktree.unused(ws.worktree)
    _git(ws.root, "init", "-q", "new")
    (ws.root / "new/n.py").write_text("n = 1\n")
    worktree.drop_unused(ws.worktree)
    assert (ws.root / "new/n.py").exists()


@pytest.mark.parametrize("how", ["merge", "rebase", "cherry-pick"])
def test_no_checkpoint_in_the_middle_of_a_merge(ws, repo, how):
    said = []
    ws.ui.info = said.append
    for name in ("a.py", "b.py"):
        (repo / name).write_text("x = 1\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "both files")
    ws.write_file("a.py", "x = 2\n")
    ws.write_file("b.py", "x = 2\n")
    first = ws.checkpoint("mine")
    for name in ("a.py", "b.py"):
        (repo / name).write_text("x = 3\n")
    _git(repo, "commit", "-qam", "theirs")
    subprocess.run(["git", how, "main"], cwd=ws.root, capture_output=True)
    (ws.root / "a.py").write_text("x = 5\n")
    _git(ws.root, "add", "a.py")
    head = _git(ws.root, "rev-parse", "HEAD")
    assert ws.checkpoint("first file resolved") is None and how in said[-1]
    assert worktree.restore(ws.worktree, first["sha"])[0] is False
    (ws.root / "b.py").write_text("x = 5\n")
    _git(ws.root, "add", "b.py")
    assert ws.checkpoint("all resolved") is None and _git(ws.root, "rev-parse", "HEAD") == head
    _git(ws.root, *(["commit", "-qm", "merged"] if how == "merge" else ["-c", "core.editor=true", how, "--continue"]))
    ws.read_file("a.py")
    ws.write_file("a.py", "x = 6\n")
    assert ws.checkpoint("after it")["files"] == ["a.py"]


@pytest.fixture
def two_remotes(repo, tmp_path_factory):
    """`fix` is a branch of both origin and upstream, with other files in it, and there is no local one."""
    for name in ("upstream", "origin"):
        bare = tmp_path_factory.mktemp(name)
        _git(bare, "init", "-q", "--bare")
        _git(repo, "remote", "add", name, str(bare))
        _git(repo, "switch", "-qc", "fix", "main")
        (repo / "from.txt").write_text(name)
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", name)
        _git(repo, "push", "-q", name, "fix")
        _git(repo, "switch", "-q", "main")
        _git(repo, "branch", "-qD", "fix")
    _git(repo, "switch", "-qc", "unrelated")
    return repo


def test_a_branch_of_two_remotes_opens_origins(ws, two_remotes):
    ws.target_branch = "fix"
    ws.write_file("a.py", "x = 2\n")
    assert ws.worktree.branch == "fix" and (ws.root / "from.txt").read_text() == "origin"
    assert _git(ws.root, "rev-parse", "--abbrev-ref", "fix@{u}") == "origin/fix"
    assert (two_remotes / "a.py").read_text() == "x = 1\n"


def test_a_branch_that_only_another_remote_has(ws, two_remotes):
    _git(two_remotes, "update-ref", "-d", "refs/remotes/origin/fix")
    ws.target_branch = "fix"
    ws.write_file("a.py", "x = 2\n")
    assert (ws.root / "from.txt").read_text() == "upstream"


def test_a_named_branch_that_cannot_be_opened_changes_no_other(ws, two_remotes, monkeypatch):
    monkeypatch.setattr(worktree, "_add", lambda *_a: (1, "disk full"))
    ws.target_branch = "fix"
    for out in (ws.write_file("a.py", "x = 2\n"), ws.run_command("echo y > b.txt"), ws.write_file("a.py", "x = 2\n")):
        assert "NOT RUN" in out and "branch fix" in out and "disk full" in out
    assert _git(two_remotes, "status", "--porcelain") == "" and ws.worktree is None


def test_a_named_branch_that_does_not_exist_is_a_new_one(ws, repo):
    _git(repo, "switch", "-qc", "unrelated")
    ws.target_branch = "nowhere"
    out = ws.write_file("a.py", "x = 2\n")
    assert "There is no branch 'nowhere' here" in out and ws.worktree.branch.startswith("mentat/")
    assert (repo / "a.py").read_text() == "x = 1\n"
    _git(repo, "branch", "nowhere")   # pushed or fetched later: the chat's work is still here
    again = worktree.adopt(ws.worktree.to_dict())
    assert worktree.made_for(again, "nowhere") and not worktree.made_for(again, "main")
    ws.asked = "push"
    assert "HEAD:nowhere" not in ws.rules_for("Git\n1. x\n")


def test_a_branch_of_several_remotes_without_origins_is_not_guessed(ws, two_remotes):
    _git(two_remotes, "remote", "rename", "origin", "fork")
    ws.target_branch = "fix"
    assert "several remotes" in ws.write_file("a.py", "x = 2\n") and _git(two_remotes, "status", "--porcelain") == ""


def test_a_named_branch_from_inside_another_chats_worktree(ws, repo):
    _git(repo, "branch", "fix")
    ws.write_file("a.py", "x = 2\n")
    inner = agent.Workspace(ws.root, UI())
    inner.use_worktree, inner.target_branch = True, "fix"
    assert "NOT RUN" in inner.write_file("a.py", "x = 3\n")
    inner.target_branch = ws.worktree.branch
    assert "NOT RUN" not in inner.write_file("a.py", "x = 3\n")


def test_a_worktree_that_is_gone_is_in_no_merge(ws, repo):
    ws.write_file("a.py", "x = 2\n")
    _git(repo, "worktree", "remove", "--force", str(ws.worktree.path))
    assert worktree.unfinished(ws.worktree) == ""
