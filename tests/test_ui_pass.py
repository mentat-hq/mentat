"""The merge queue reuses a PR's UI pass only for the same PR head and exactly the same inputs."""
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import prepush_lib  # noqa: E402
import ui_pass  # noqa: E402

HEAD, HASH = "a" * 40, "f" * 64
REF = "refs/heads/gh-readonly-queue/main/pr-5-" + "b" * 40


class Api:
    repo = "o/r"

    def __init__(self, artifact=f"ui-pass-{HASH}", expired=False, **run):
        self.expired = expired
        self.asked = []
        self.artifact = artifact
        self.run = {"id": 9, "head_sha": HEAD, "event": "pull_request", "conclusion": "success", "path": ui_pass.WORKFLOW,
                    "head_repository": {"full_name": "o/r"}} | run

    def get(self, path):
        self.asked.append(path)
        if path.endswith("/pulls/5"):
            return {"head": {"sha": HEAD}}
        if "/artifacts" in path:
            assert "/runs/9/" in path
            return {"artifacts": [{"name": self.artifact, "expired": self.expired}]}
        return {"workflow_runs": [self.run]}


def test_the_queue_reuses_the_prs_own_pass_on_the_same_inputs():
    api = Api()
    assert ui_pass.find(api, REF, HASH) == 9
    assert any(f"head_sha={HEAD}" in p for p in api.asked)


@pytest.mark.parametrize("api", [
    Api(artifact="ui-pass-" + "0" * 64),                    # main changed an input since
    Api(expired=True),
    Api(head_sha="c" * 40),                                 # another commit
    Api(event="workflow_dispatch"), Api(conclusion="failure"),
    Api(head_repository={"full_name": "fork/r"}), Api(head_repository=None),
    Api(path=".github/workflows/other.yml"),
])
def test_anything_else_draws_again(api):
    assert ui_pass.find(api, REF, HASH) is None


def test_odd_branches_and_unknown_versions_draw_again():
    assert ui_pass.find(Api(), "refs/heads/main", HASH) is None and ui_pass.find(Api(), REF, "") is None
    assert ui_pass.input_hash("unknown", ROOT) == ""


def test_an_api_error_gives_no_answer(monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setattr(ui_pass, "input_hash", lambda v: HASH)

    def boom(*a):
        raise OSError("down")
    monkeypatch.setattr(ui_pass, "find", boom)
    assert ui_pass.main(["find", REF]) == 1 and capsys.readouterr().out.strip() == ""


def test_the_hash_follows_every_input(tmp_path):
    def git(*a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    files = [tmp_path / (p if Path(p).suffix else p + "/x") for p in ui_pass.INPUTS]
    for f in files:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("1")
    git("add", "-A"), git("commit", "-qm", "1")
    seen = {ui_pass.input_hash("1.2.3", tmp_path), ui_pass.input_hash("1.2.4", tmp_path)}
    for f in files:
        f.write_text("2")
        git("commit", "-qam", str(f))
        seen.add(ui_pass.input_hash("1.2.3", tmp_path))
    assert len(seen) == len(files) + 2 and "" not in seen
    (tmp_path / "README.md").write_text("docs")
    git("add", "-A"), git("commit", "-qm", "docs")
    assert ui_pass.input_hash("1.2.3", tmp_path) in seen


def test_every_file_that_starts_a_ui_run_is_an_input():
    for p in ui_pass.INPUTS:
        assert (ROOT / p).exists(), p
    alternatives = prepush_lib.UI_RE.pattern.removeprefix("^(").removesuffix(")").replace("\\", "").split("|")
    for a in alternatives:
        assert any(a.rstrip("/") == p or a.startswith(p + "/") for p in ui_pass.INPUTS), a


def test_only_a_full_passed_pr_run_leaves_a_pass():
    wf = (ROOT / ui_pass.WORKFLOW).read_text(encoding="utf-8")
    step = wf[wf.index("- name: Leave a pass"):][:500]
    assert "github.event_name == 'pull_request'" in step and "steps.fidelity.outcome == 'success'" in step
    assert "always()" not in step and wf.index("--gate 90") < wf.index("- name: Leave a pass")
    assert re.search(r"id: reuse\n\s+if: .*github.event_name == 'merge_group'", wf)
