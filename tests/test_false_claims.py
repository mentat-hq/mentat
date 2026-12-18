"""#136: replies can't report work that no worker did, and worker summaries can't claim unbacked git actions."""
from __future__ import annotations

from pathlib import Path

from mentat import orchestrator as orch_mod
from mentat.orchestrator import Orchestrator, check_claims


class _Worker:
    runs: list[str] = []
    summary = "Done."

    def __init__(self, root: Path, model: str, **kwargs):
        pass

    def run(self, brief: str, images=None) -> str:
        _Worker.runs.append(brief)
        return _Worker.summary


def _orch(tmp_path, content):
    def chat(model, messages, tools):
        return {"message": {"role": "assistant", "content": content}}
    _Worker.runs.clear()
    return Orchestrator(tmp_path, "gemma4:12b", worker_factory=_Worker, chat_fn=chat)


def test_front_claim_without_worker_becomes_a_dispatch(tmp_path):
    # Dec 17: "update handoff for next agent" got "I have updated the project status..." and HANDOFF.md never changed.
    o = _orch(tmp_path, "I have updated the project status and provided a clear handoff summary.")
    o.run("summarise where we are")
    assert len(_Worker.runs) == 1


def test_action_request_answered_in_words_becomes_a_dispatch(tmp_path):
    # Dec 17: "release a PR, and I approved" got a made-up "Release PR" text and "I don't have access".
    o = _orch(tmp_path, "Here is a summary of the PR for your review.")
    o.run("release a PR, and I approved")
    assert len(_Worker.runs) == 1
    o = _orch(tmp_path, "Sure.")
    o.run("update handoff for next agent")
    assert len(_Worker.runs) == 1


def test_plain_questions_still_get_direct_answers(tmp_path):
    for q, a in [("what version is this release?", "0.1.200"), ("what now", "We can merge the PR next."),
                 ("status", "No worker is running."), ("is that an issue?", "It is manageable.")]:
        o = _orch(tmp_path, a)
        assert o.run(q) == a
        assert not _Worker.runs


def test_unbacked_git_claims_are_flagged():
    acts = [{"kind": "command", "what": "git status", "status": "ok"}]
    note = check_claims("I committed and pushed the changes to the branch.", acts)
    assert "git push" in note and "git commit" in note
    assert check_claims("I committed and pushed.", acts + [
        {"kind": "command", "what": "git commit -m x", "status": "ok"},
        {"kind": "command", "what": "git push origin mentat/x", "status": "ok"}]) == ""
    assert "git push" in check_claims("Pushed the branch.", [{"kind": "command", "what": "git push", "status": "failed"}])


def test_auto_merge_is_not_a_merge():
    # Dec 17: "I merged pull request #127" after only `gh pr merge 127 --auto --squash`.
    note = check_claims("I merged pull request #127 into main.",
                        [{"kind": "command", "what": "gh pr merge 127 --auto --squash", "status": "ok"}])
    assert "only arms auto-merge" in note


def test_worker_summary_gets_the_check_note(tmp_path):
    def chat(model, messages, tools):
        return {"message": {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]}}
    _Worker.summary = "I have pushed the changes and created PR #9."
    try:
        o = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_Worker, chat_fn=chat)
        out = o.run("push it and open a PR")
    finally:
        _Worker.summary = "Done."
    # Review item 3: the false sentence is taken out and named, not left first with a note after it
    assert not out.startswith("I have pushed")
    assert 'Removed claim "I have pushed the changes and created PR #9."' in out and "git push" in out


def test_regexes_exported():
    assert orch_mod.DONE_CLAIM.search("I've merged it")
    assert not orch_mod.DONE_CLAIM.search("The worker updated the file earlier, per git log")


def test_third_person_mentions_are_not_claims():
    assert check_claims("PR #127 was merged earlier; the branch was pushed by agy.", []) == ""
    assert "git push" in check_claims("Summary:\n- Pushed the branch to origin.", [])
