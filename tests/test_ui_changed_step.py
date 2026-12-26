"""real-vscode.yml "UI files changed?": a push to main that holds several PRs is judged as a whole."""

import os
import re
import subprocess
from pathlib import Path

import pytest

WORKFLOW = (Path(__file__).resolve().parents[1] / ".github/workflows/real-vscode.yml").read_text(encoding="utf-8")


def step() -> str:
    body = WORKFLOW.split("- name: UI files changed?\n        id: ui\n        run: |\n")[1]
    return "\n".join(ln[10:] for ln in re.split(r"\n {6}- ", body)[0].splitlines())


def git(repo, *args):
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null"]
    return subprocess.run(["git", *who, *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def commit(repo, name):
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(name)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", name)
    return git(repo, "rev-parse", "HEAD")


@pytest.mark.parametrize(("event", "before", "want"), [
    ("push", "start", "true"),  # the UI PR is not the last one in the push
    ("push", "ui", "false"),  # only the docs PR is new
    ("push", "gone", "true"),  # the old main can't be fetched: draw
    ("pull_request", "agent", "true"),  # what the agent answers is in the pictures (issue 1280)
    ("pull_request", "start", "false"),  # HEAD^1 is the main this PR is merged into
])
def test_ui_change_is_seen(tmp_path, event, before, want):
    git(tmp_path, "init", "-qb", "main")
    shas = {"gone": "1" * 40, "start": commit(tmp_path, "a.txt")}
    shas["ui"] = commit(tmp_path, "vscode-extension/panel.js")
    commit(tmp_path, "docs/x.md")
    if before == "agent":
        shas["agent"] = commit(tmp_path, "src/mentat/facts.py")
    script = step().replace("${{ github.event_name }}", event).replace("${{ github.event.before }}", shas[before])
    script = re.sub(r"\$\{\{.*?\}\}", "", script)
    # As on CI: only the last two commits are there, so the main before the push has to be fetched.
    ci = tmp_path / "ci"
    git(tmp_path, "clone", "-q", "--depth=2", f"file://{tmp_path}", str(ci))
    out = tmp_path / "out"
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    subprocess.run(["bash", "-e", "-c", script], cwd=ci, check=True, capture_output=True, env={**env, "GITHUB_OUTPUT": str(out)}, timeout=60)
    assert out.read_text().split() == [f"ui={want}"]
