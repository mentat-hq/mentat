"""The merge queue and main reuse a UI pass only for the same commit and exactly the same inputs."""
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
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


def test_the_queue_takes_the_mockups_of_the_prs_own_passed_run_whatever_main_changed():
    assert ui_pass.mockups(Api(artifact="mockups"), REF, HASH) == 9
    for api in (Api(), Api(artifact="mockups", expired=True), Api(artifact="mockups", conclusion="failure"), Api(artifact="mockups", head_sha="c" * 40),
                Api(artifact="mockups", head_repository={"full_name": "fork/r"})):
        assert ui_pass.mockups(api, REF, HASH) is None
    assert ui_pass.mockups(Api(artifact="mockups"), "refs/heads/main", HASH) is None and ui_pass.mockups(Api(artifact="mockups"), REF, "") is None


def test_odd_branches_and_unknown_versions_draw_again():
    assert ui_pass.find(Api(), "refs/heads/main", HASH) is None and ui_pass.find(Api(), REF, "") is None
    assert ui_pass.input_hash("unknown", ROOT) == ""


MAIN = "c" * 40


class MainApi(Api):
    """Main's commit was tested by queue run 7, which drew everything (drew) or took over the PR's run 9."""

    def __init__(self, drew=True, queue=None, shards=ui_pass.SHARDS, shards_expired=False, **kw):
        super().__init__(**kw)
        self.shards = [{"name": f"shard-{i + 1}", "expired": shards_expired} for i in range(shards)]
        self.drew = drew
        self.queue = {"id": 7, "head_sha": MAIN, "event": "merge_group", "conclusion": "success", "path": ui_pass.WORKFLOW,
                      "head_repository": {"full_name": "o/r"}, "head_branch": REF.removeprefix("refs/heads/")} | (queue or {})

    def get(self, path):
        if path.endswith("/artifacts?per_page=100"):
            return {"artifacts": self.shards}
        if "/runs/7/artifacts" in path:
            return {"artifacts": [{"name": self.artifact, "expired": self.expired}] if self.drew else []}
        if f"head_sha={MAIN}&event=merge_group" in path:
            return {"workflow_runs": [self.queue]}
        return super().get(path)


def test_main_reuses_the_queues_run_or_the_pass_the_queue_took_over():
    assert ui_pass.merged(MainApi(), MAIN, HASH) == 7
    assert ui_pass.merged(MainApi(drew=False), MAIN, HASH) == 9


@pytest.mark.parametrize("api", [
    MainApi(artifact="ui-pass-" + "0" * 64), MainApi(drew=False, artifact="ui-pass-" + "0" * 64), MainApi(expired=True),
    MainApi(queue={"head_sha": HEAD}), MainApi(queue={"event": "pull_request"}), MainApi(queue={"conclusion": "failure"}),
    MainApi(queue={"head_repository": {"full_name": "fork/r"}}), MainApi(queue={"path": ".github/workflows/other.yml"}),
    MainApi(shards=11), MainApi(shards_expired=True), MainApi(drew=False, queue={"head_branch": "main"}), MainApi(drew=False, head_repository={"full_name": "fork/r"}),
])
def test_main_draws_again_without_a_pass_on_the_same_code(api):
    assert ui_pass.merged(api, MAIN, HASH) is None


def test_main_needs_a_commit_and_a_known_version():
    assert ui_pass.merged(MainApi(), "main", HASH) is None and ui_pass.merged(MainApi(), MAIN, "") is None


def test_an_api_error_gives_no_answer(monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setattr(ui_pass, "input_hash", lambda v: HASH)

    def boom(*a):
        raise OSError("down")
    monkeypatch.setattr(ui_pass, "find", boom)
    monkeypatch.setattr(ui_pass, "mockups", boom)
    monkeypatch.setattr(ui_pass, "merged", boom)
    for argv in (["find", REF], ["mockups", REF], ["merged", MAIN]):
        assert ui_pass.main(argv) == 1 and capsys.readouterr().out.strip() == ""
    monkeypatch.setattr(ui_pass, "merged", lambda api, sha, want: 7)
    assert ui_pass.main(["merged", MAIN]) == 0 and capsys.readouterr().out.strip() == "7"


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
    regex = re.search(r"regex='\^\((.+)\)'", (ROOT / ui_pass.WORKFLOW).read_text(encoding="utf-8"))[1]
    alternatives = regex.replace("\\", "").split("|")
    for a in alternatives:
        assert any(a.rstrip("/") == p or a.startswith(p + "/") for p in ui_pass.INPUTS), a


def test_only_a_full_passed_run_leaves_a_pass():
    wf = (ROOT / ui_pass.WORKFLOW).read_text(encoding="utf-8")
    step = wf[wf.index("- name: Leave a pass"):][:500]
    assert "github.event_name == 'pull_request' || github.event_name == 'merge_group')" in step and "steps.fidelity.outcome == 'success'" in step
    assert "always()" not in step and wf.index("--gate 90") < wf.index("- name: Leave a pass")
    assert re.search(r"id: reuse\n\s+if: .*\(github.event_name == 'merge_group' \|\| github.event_name == 'push'\)\n", wf)


def test_a_reused_run_draws_nothing_and_only_main_scores_its_pictures():
    wf = (ROOT / ui_pass.WORKFLOW).read_text(encoding="utf-8")
    assert "if: needs.changes.outputs.ui == 'true' && !needs.changes.outputs.reuse\n    runs-on" in wf
    assert "score: ${{ steps.ui.outputs.ui == 'true' && (!steps.reuse.outputs.run || github.event_name == 'push') }}" in wf
    assert "if: needs.changes.outputs.score == 'true' && needs.changes.outputs.reuse\n" in wf
    assert "run-id: ${{ needs.changes.outputs.reuse }}" in wf and "merge_group/skipped|push/skipped) ;;" in wf
    assert f"shard: [{', '.join(str(i + 1) for i in range(ui_pass.SHARDS))}]" in wf


def test_mockups_go_from_a_passed_pr_run_to_the_queue_only():
    wf = (ROOT / ui_pass.WORKFLOW).read_text(encoding="utf-8")
    take, leave = (next(s for s in re.split(r"\n      (?=- |# )", wf) if s.startswith(f"- uses: actions/{k}-artifact") and "name: mockups\n" in s) for k in ("download", "upload"))
    assert "run-id: ${{ needs.changes.outputs.mockups }}" in take and wf.index(take) < wf.index("--draw-only")
    assert "steps.fidelity.outcome == 'success' && github.event_name == 'pull_request'" in leave and "overwrite: true" in leave
    assert all("continue-on-error: true" in s and "path: ~/.cache/mentat-mockups\n" in s for s in (take, leave))
    assert '[ "$GITHUB_EVENT_NAME" = merge_group ] || exit 0\n' in wf
