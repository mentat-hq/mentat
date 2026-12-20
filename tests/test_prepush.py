import os
import subprocess
import sys
from pathlib import Path

from mentat import workspace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepush_lib as p  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def test_verdict_ok_warn_fail():
    assert p.verdict(82, 80, 900) == ("ok", "tests 82 s (base 80 s, +2%)")
    assert p.verdict(100, 80, 900)[0] == "warn"
    assert p.verdict(125, 80, 900)[0] == "warn"  # advisory, never fail
    assert p.verdict(790, 800, 900)[0] == "warn"  # within 2 min of the timeout
    assert p.verdict(50, None, 900) == ("ok", "tests 50 s (no baseline yet)")


def test_ui_and_docs_detection():
    assert p.ui_changed(["README.md", "vscode-extension/panel.js"])
    assert not p.ui_changed(["src/mentat/agent.py"])
    assert p.docs_only(["README.md", "docs/a.png"]) and not p.docs_only(["README.md", "src/x.py"])
    assert not p.docs_only([])


def test_hook_and_script_exist_and_parse():
    for f in (".githooks/pre-push", "scripts/prepush.sh"):
        assert (ROOT / f).stat().st_mode & 0o111
        assert subprocess.run(["bash", "-n", str(ROOT / f)]).returncode == 0


def test_hook_skips_branch_deletes():
    r = subprocess.run([str(ROOT / ".githooks/pre-push")], input="(delete) " + "0" * 40 + " refs/heads/x " + "1" * 40 + "\n",
                       text=True, capture_output=True)
    assert r.returncode == 0 and not r.stdout


def test_git_env_cleared_in_prepush_workspace_and_conftest():
    prepush = (ROOT / "scripts/prepush.sh").read_text()
    assert "unset" in prepush and "git rev-parse --local-env-vars" in prepush and "GIT_DIR" in prepush

    env = workspace.command_env({"GIT_DIR": "/repo/.git/worktrees/x", "GIT_WORK_TREE": "/repo", "PATH": "/usr/bin"})
    assert "GIT_DIR" not in env and "GIT_WORK_TREE" not in env
    assert env["PATH"] == "/usr/bin"

    assert "GIT_DIR" not in os.environ
