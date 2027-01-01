"""Dev channel (`mentat try`): the list of pull requests, and one of them in a page of its own."""

import contextlib
from types import SimpleNamespace

import pytest

from mentat import cli, devchannel, hardware, release, system, web, webhost


@pytest.fixture(autouse=True)
def _online_with_tmp_dev_dir(tmp_path_factory, monkeypatch):
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setattr(devchannel, "dev_dir", lambda: home / "dev")
    # never the real machine: with an NVIDIA GPU, detect() runs nvidia-smi through the subprocess.run the tests fake
    monkeypatch.setattr(cli, "detect", lambda: system.Machine("linux", None, None, 32.0))
    monkeypatch.setattr(hardware, "detect_gpu", lambda: (None, None))


def test_a_tried_one_is_installed_beside_yours_and_opens_its_page(tmp_path, monkeypatch, capsys):
    ran = []
    (old := devchannel.dev_dir() / "0123456789ab").mkdir(parents=True)
    monkeypatch.setattr(devchannel, "resolve", lambda ref: {"pr": 7, "title": "T", "sha": "abc" * 13 + "a", "by": "ann"})
    monkeypatch.setattr(devchannel, "ci_state", lambda sha: "pass")
    monkeypatch.setattr(devchannel.shutil, "which", lambda name: name)
    venv = devchannel.dev_dir() / "abcabcabcabc" / "venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "bin" / "mentat").touch()  # an install that was stopped half way is done again
    def run(cmd, **k):
        ran.append(cmd)
        assert k["cwd"] == "/"  # a project's uv.toml could name another source
        if cmd[1] == broken:
            raise KeyboardInterrupt
        if cmd[1] == "venv":
            (venv / "bin").mkdir(parents=True)
            (venv / "bin/python").touch()
        return SimpleNamespace(returncode=0)
    broken = ""
    monkeypatch.setattr(devchannel.subprocess, "run", run)
    monkeypatch.setattr(devchannel.subprocess, "Popen", lambda cmd: ran.append(cmd) or contextlib.nullcontext(SimpleNamespace(wait=lambda: 0)))
    assert cli.main(["try", "7", "--json"]) == 0
    assert ran[0] == ["uv", "venv", "-q", *release.PYTHON, str(venv)] and ran[1][-1].endswith("mentat-hq/mentat@" + "abc" * 13 + "a") and len(ran) == 2
    assert devchannel.load_state()["label"] == "PR 7" and not old.exists()
    assert cli.main(["try", "7", "--dir", str(tmp_path)]) == 0  # not a word of --json: its page runs here
    assert ran[-1] == [str(venv / "bin" / "mentat"), "web", "--dir", str(tmp_path)] and len(ran) == 3  # installed once
    (venv / "bin/python").unlink()  # its Python went with an update
    broken = "pip"
    assert cli.main(["try", "7", "--json"]) == 130  # Ctrl+C
    broken = ""
    assert cli.main(["try", "7", "--json"]) == 0 and len(ran) == 7  # both steps again: the one that was stopped doesn't count


def test_a_tried_one_has_a_bell_of_its_own_and_leaves_your_mentat_alone(monkeypatch, capsys):
    """With yours open, `mentat web` of the tried one would only open yours."""
    monkeypatch.setattr(devchannel.sys, "prefix", str(devchannel.dev_dir() / "abc" / "venv"))
    at = []
    monkeypatch.setattr(web, "Bell", lambda folder: at.append(folder) or SimpleNamespace(held=False, ask=lambda folders: None))
    assert webhost.run([], False) == 1 and at == [devchannel.dev_dir() / "abc"]
    for command in ("update", "setup", "uninstall"):
        assert cli.main([command]) == 1 and "would change your own" in capsys.readouterr().out


def test_a_tried_one_whose_page_runs_is_not_cleared_away():
    bell = web.Bell(devchannel.dev_dir() / "aaaaaaaaaaaa")
    (devchannel.dev_dir() / "bbbbbbbbbbbb").mkdir()
    devchannel.prune("c" * 40)
    assert [d.name for d in devchannel.dev_dir().iterdir()] == ["aaaaaaaaaaaa"]
    bell.close()
    devchannel.prune("c" * 40)
    assert not list(devchannel.dev_dir().iterdir())


def test_a_pull_request_from_another_repository_is_not_tried(monkeypatch):
    for repo in ({"full_name": "ann/mentat"}, None):
        monkeypatch.setattr(devchannel, "_api", _fake_api([], {**PULL, "state": "open", "head": {**PULL["head"], "repo": repo}}))
        with pytest.raises(RuntimeError, match="another repository"):
            devchannel.resolve("7")
    monkeypatch.setattr(devchannel, "_api", _fake_api([], {**PULL, "state": "open", "user": {"login": "ann"}, "head": {**PULL["head"], "repo": {"full_name": "mentat-hq/mentat"}}}))
    assert devchannel.resolve("7")["by"] == "ann"


def _fake_api(pulls, single=None, ci="pass"):
    def api(path):
        if path.startswith(f"repos/{devchannel.REPO}/pulls?"):
            return pulls
        if "/check-runs" in path:
            return {"check_runs": [{"status": "completed", "conclusion": "success" if ci == "pass" else "failure", "started_at": "x"}]}
        if "/pulls/" in path:
            return single
        raise AssertionError(path)
    return api


PULL = {"number": 7, "title": "T", "head": {"sha": "abc", "ref": "claude/t"}, "draft": False, "updated_at": "2026-12-19T10:00:00Z"}


def test_list_prs_gives_branch_update_time_and_ci(monkeypatch):
    monkeypatch.setattr(devchannel, "_api", _fake_api([PULL]))
    assert devchannel.list_prs() == [{"number": 7, "title": "T", "sha": "abc", "branch": "claude/t", "draft": False,
                                      "updated": "2026-12-19T10:00:00Z", "ci": "pass"}]


def test_merged_or_closed_pr_is_refused_at_install(monkeypatch):
    monkeypatch.setattr(devchannel, "_api", _fake_api([], {**PULL, "state": "closed", "merged_at": "2026-12-19"}))
    with pytest.raises(RuntimeError, match="PR 7 is merged"):
        devchannel.resolve("7")
    monkeypatch.setattr(devchannel, "_api", _fake_api([], {**PULL, "state": "closed", "merged_at": None}))
    with pytest.raises(RuntimeError, match="PR 7 is closed"):
        devchannel.resolve("7")


def test_a_word_that_is_no_number_is_answered_with_what_to_type(capsys):
    assert cli.main(["try", "my-branch"]) == 1
    said = capsys.readouterr().out
    assert "'my-branch' is not a pull request's number" in said and "mentat try --list" in said and "int()" not in said


def test_current_pr_reports_merged_and_new_commits(monkeypatch):
    monkeypatch.setattr(devchannel, "load_state", lambda: {"label": "PR 7", "pr": 7, "sha": "old"})
    monkeypatch.setattr(devchannel, "_api", _fake_api([], {**PULL, "state": "closed", "merged_at": "x"}))
    assert devchannel.current_with_status([])["status"] == "merged"
    cur = devchannel.current_with_status([{"number": 7, "sha": "new"}])
    assert (cur["status"], cur["head"], cur["sha"]) == ("open", "new", "old")
    monkeypatch.setattr(devchannel, "load_state", lambda: {"label": "main"})
    assert devchannel.current_with_status([]) == {"label": "main"}


def test_a_try_without_mentats_python_says_what_to_copy(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(devchannel.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(devchannel.subprocess, "run", lambda cmd, **k: SimpleNamespace(returncode=2, stderr="error: Failed to download"))
    with pytest.raises(RuntimeError, match="(?s)Failed to download.*Copy the folder .*mentat/python from a computer"):
        devchannel.install_cli("a" * 40, log=lambda m: None)
