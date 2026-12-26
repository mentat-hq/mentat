"""The merge queue takes over a PR's CI pass only for exactly the same files."""
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import ci_pass  # noqa: E402

HEAD, TREE = "a" * 40, "f" * 40
REF = "refs/heads/gh-readonly-queue/main/pr-5-" + "b" * 40
NOW = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
CI = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")


class Api:
    repo = "o/r"

    def __init__(self, artifact=f"ci-pass-{TREE}", expired=False, age=timedelta(hours=1), **run):
        self.artifact, self.expired = artifact, expired
        self.run = {"id": 9, "head_sha": HEAD, "event": "pull_request", "conclusion": "success", "path": ci_pass.WORKFLOW, "run_attempt": 1,
                    "run_started_at": (NOW - age).strftime("%Y-%m-%dT%H:%M:%SZ"), "head_repository": {"full_name": "o/r"}} | run

    def get(self, path):
        if path.endswith("/pulls/5"):
            return {"head": {"sha": HEAD}}
        if "/artifacts" in path:
            return {"artifacts": [{"name": self.artifact, "expired": self.expired}]}
        assert "/workflows/ci.yml/runs?" in path and f"head_sha={HEAD}" in path
        return {"workflow_runs": [self.run]}


def test_the_queue_takes_over_the_prs_pass_on_the_same_files():
    assert ci_pass.find(Api(), REF, TREE, NOW) == 9


@pytest.mark.parametrize("api", [
    Api(artifact="ci-pass-" + "0" * 40),  # main moved: other files
    Api(expired=True), Api(run_attempt=2), Api(age=timedelta(hours=6)), Api(age=timedelta(hours=-1)),
    Api(head_sha="c" * 40), Api(event="workflow_dispatch"), Api(event="merge_group"), Api(conclusion="failure"),
    Api(head_repository={"full_name": "fork/r"}), Api(head_repository=None), Api(path=".github/workflows/real-vscode.yml"),
])
def test_anything_else_runs_everything(api):
    assert ci_pass.find(api, REF, TREE, NOW) is None


def test_a_pass_from_before_midnight_doesnt_count():
    """An experiment's end date turns the tests red at midnight UTC."""
    night = datetime(2026, 12, 27, 0, 30, tzinfo=timezone.utc)
    assert ci_pass.find(Api(run_started_at="2026-12-26T23:50:00Z"), REF, TREE, night) is None
    assert ci_pass.find(Api(run_started_at="2026-12-27T00:01:00Z"), REF, TREE, night) == 9


def test_odd_input_and_errors_run_everything(monkeypatch, capsys):
    assert ci_pass.find(Api(), "refs/heads/main", TREE, NOW) is None and ci_pass.find(Api(), REF, "", NOW) is None
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_TOKEN", "t")

    def boom(*a):
        raise OSError("down")
    monkeypatch.setattr(ci_pass, "find", boom)
    assert ci_pass.main(["find", REF]) == 1 and capsys.readouterr().out == ""


def test_one_changed_file_is_another_tree(tmp_path):
    def git(*a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q")
    seen = []
    for text in ("1", "2", "1"):
        (tmp_path / "x").write_text(text)
        git("add", "-A"), git("commit", "-qm", text)
        seen.append(ci_pass.tree(tmp_path))
    assert seen[0] == seen[2] != seen[1]


@pytest.mark.parametrize("event, changes, python, ui, reuse, code", [
    ("pull_request", "success", "success", "success", "", 0), ("merge_group", "success", "success", "skipped", "", 0),
    ("merge_group", "success", "skipped", "skipped", "9", 0),
    ("merge_group", "success", "skipped", "skipped", "", 1), ("pull_request", "success", "skipped", "skipped", "9", 1),
    ("merge_group", "failure", "skipped", "skipped", "9", 1), ("merge_group", "success", "failure", "skipped", "9", 1),
    ("merge_group", "success", "cancelled", "skipped", "", 1), ("pull_request", "success", "success", "failure", "", 1),
])
def test_the_required_job_is_green_only_for_a_real_pass(tmp_path, event, changes, python, ui, reuse, code):
    step = CI[CI.index("- name: Verify required checks passed"):].split("run: |\n", 1)[1].split("      # Only after", 1)[0]
    for job, result in (("changes", changes), ("python-and-syntax", python), ("uicheck", ui)):
        step = step.replace("${{ needs.%s.result }}" % job, result)
    assert "${{" not in step
    env = {"PATH": "/usr/bin:/bin", "REUSE": reuse, "GITHUB_EVENT_NAME": event, "GITHUB_SERVER_URL": "u", "GITHUB_REPOSITORY": "o/r",
           "GITHUB_STEP_SUMMARY": str(tmp_path / "s")}
    assert subprocess.run(["bash", "-e", "-c", step], env=env, capture_output=True).returncode == code


def step(name):
    """A step of ci.yml, from its first line to the next step or job."""
    return re.split(r"\n      - |\n\n", CI[CI.index(name):], maxsplit=1)[0]


def test_only_a_first_try_on_a_pr_leaves_a_pass_and_only_after_the_check():
    checks = CI[CI.index("- name: Verify required checks passed"):CI.index("\n  ssh-hosts:")]
    ifs = re.findall(r"\n        if: (.*)", checks)
    # No always(): a step after a failed check is skipped by itself.
    assert ifs == ["github.event_name == 'pull_request' && github.run_attempt == 1 && needs.changes.outputs.tree != ''"] * 2
    assert "ci-pass-" not in CI.replace(checks, "").replace("ci-pass artifact", "")


def test_only_the_queue_looks_for_a_pass_and_both_jobs_mind_it():
    look = step("- name: Already passed on the PR?")
    assert "if: github.event_name == 'merge_group'" in look and "timeout 60" in look and '=~ ^[0-9]+$ ]] || run=""' in look
    for job in ("python-and-syntax", "uicheck"):
        head = re.search(rf"\n  {job}:\n(.*?)\n    steps:", CI, re.S)[1]
        assert re.search(r"needs: \[?changes", head) and re.search(r"if: .*!needs\.changes\.outputs\.reuse", head), job


def test_the_pr_names_the_tree_the_queue_looks_for():
    assert "tree=$(python3 scripts/ci_pass.py tree)" in step("- name: The files this run tests")
    said = subprocess.run([sys.executable, "scripts/ci_pass.py", "tree"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    assert re.fullmatch(r"[0-9a-f]{40}\n", said) and said.strip() == ci_pass.tree(ROOT)
