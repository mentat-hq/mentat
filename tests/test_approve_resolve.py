"""approve.mjs --resolve merges two sides' approvals state by state and refuses a real clash."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

REL = "scripts/mockups/approved.json"
SRC = Path(__file__).resolve().parents[1] / "scripts/mockups/approve.mjs"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def git(repo, *args, ok=True):
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null"]
    return subprocess.run(["git", *who, *args], cwd=repo, check=ok, capture_output=True, text=True)


def put(repo, states, message):
    data = {"about": "x", "default": "d0", "states": {k: {"sha": v} for k, v in sorted(states.items())}}
    (repo / REL).write_text(json.dumps(data, indent=2) + "\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "scripts/mockups").mkdir(parents=True)
    shutil.copy(SRC, tmp_path / "scripts/mockups/approve.mjs")
    git(tmp_path, "init", "-qb", "main")
    put(tmp_path, {"a/1": "s0", "b/1": "s0", "c/1": "s0"}, "base")
    git(tmp_path, "switch", "-qc", "topic")
    return tmp_path


def resolve(repo):
    cmd = ["node", "scripts/mockups/approve.mjs", "--resolve"]
    return subprocess.run(cmd, cwd=repo, check=False, capture_output=True, text=True)


@pytest.mark.parametrize("how", ["merge", "rebase"])
def test_both_sides_are_kept(repo, how):
    put(repo, {"a/1": "s0", "b/1": "mine", "new/1": "mine"}, "mine")  # c/1 removed here
    git(repo, "switch", "-q", "main")
    put(repo, {"a/1": "main", "b/1": "s0", "c/1": "s0", "d/1": "main"}, "main")
    git(repo, "switch", "-q", "topic")
    assert git(repo, how, "main", ok=False).returncode
    got = resolve(repo)
    assert got.returncode == 0, got.stderr
    states = json.loads((repo / REL).read_text())["states"]
    assert {k: v["sha"] for k, v in states.items()} == {"a/1": "main", "b/1": "mine", "d/1": "main", "new/1": "mine"}


def test_a_state_both_changed_stops(repo):
    put(repo, {"a/1": "mine", "b/1": "s0", "c/1": "s0"}, "mine")
    git(repo, "switch", "-q", "main")
    put(repo, {"a/1": "main", "b/1": "s0", "c/1": "s0"}, "main")
    git(repo, "switch", "-q", "topic")
    git(repo, "merge", "main", ok=False)
    before = (repo / REL).read_text()
    got = resolve(repo)
    assert got.returncode == 1 and "a/1" in got.stderr
    assert (repo / REL).read_text() == before


def test_without_a_conflict_it_says_so(repo):
    assert resolve(repo).returncode == 2
