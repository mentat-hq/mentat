"""`mentat pr watch N` (#357): every way it can end, with made-up answers from `gh`. No network."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from mentat import cli, prwatch as w

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "ci"
ARMED = {"merge_method": "squash"}
QUEUED = ("added_to_merge_queue", "2026-12-24T10:01:00Z")


def check(name="tests", conclusion="success", **more):
    return {"id": 7, "name": name, "status": "completed" if conclusion else "in_progress", "conclusion": conclusion,
            "app": {"id": 1, "slug": "github-actions"}, "completed_at": "2026-12-24T10:00:00Z", **more}


class GitHub:
    """Answers `gh api PATH`. `rounds` holds one dict per look, the last one stays; an error in it is raised."""

    def __init__(self, *rounds, job=None, log="", notes=()):
        self.rounds, self.looks = list(rounds), -1
        self.job, self.log, self.notes, self.now = job or {}, log, notes, 0.0

    def __call__(self, path: str) -> str:
        if "/pulls/" in path:
            self.looks += 1
        r = self.rounds[min(self.looks, len(self.rounds) - 1)]
        if isinstance(r, Exception):
            raise r
        if "/pulls/" in path:
            return json.dumps({"state": "open", "merged": False, "mergeable": True, "mergeable_state": "clean",
                               "head": {"sha": "abc"}, "base": {"ref": "main"}, **r.get("pr", {})})
        if "/check-runs?" in path:
            return json.dumps({"check_runs": r.get("checks", [])})
        if "/status?" in path:
            return json.dumps({"statuses": r.get("statuses", [])})
        if "/events?" in path:
            return json.dumps([{"event": e, "created_at": at} for e, at in r.get("events", [])])
        if path.endswith("/logs"):
            return self.log
        return json.dumps([{"message": m} for m in self.notes] if path.endswith("/annotations") else self.job)

    def watch(self):
        self.said: list[str] = []
        return w.watch(12, self, sleep=lambda s: setattr(self, "now", self.now + s), clock=lambda: self.now, say=self.said.append)


def test_merged_after_waiting_for_checks_and_the_merge_queue():
    gh = GitHub({"checks": [check(), check("ui", None)], "pr": {"auto_merge": ARMED}},
                {"checks": [check(), check("ui")], "pr": {"auto_merge": ARMED}},
                {"checks": [check(), check("ui")], "events": [QUEUED]},
                {"pr": {"merged": True, "state": "closed"}})
    assert gh.watch() == (0, "Pull request 12 is merged.")
    assert gh.said == ["Watching pull request 12, waiting for 1 of 2 checks. Ctrl+C stops."]
    assert gh.now == pytest.approx(60 + 72 + 86.4), "once a minute at first, then more slowly"


def test_ready_only_when_a_second_look_agrees():
    gh = GitHub({"checks": [check()]}, {"checks": [check(), check("ui", None)]}, {"checks": [check(), check("ui")]})
    assert gh.watch() == (0, "Pull request 12 is ready: 2 checks passed and none failed.")
    assert gh.looks == 3, "a job that starts late is waited for"


def test_ready_without_checks_gives_them_time_to_start():
    gh = GitHub({})
    assert gh.watch() == (0, "Pull request 12 is ready: it has no check that ran.")
    assert gh.now == 30


@pytest.mark.parametrize("pr, note", [({"draft": True}, "still a draft"), ({"mergeable_state": "blocked"}, "still blocks the merge")])
def test_ready_says_what_else_it_needs(pr, note):
    code, line = GitHub({"checks": [check()], "pr": pr}).watch()
    assert code == 0 and "is ready" in line and note in line


def test_taken_out_of_the_merge_queue_is_not_ready_until_a_newer_push_passes():
    out = [QUEUED, ("removed_from_merge_queue", "2026-12-24T10:09:00Z")]
    code, line = GitHub({"checks": [check()], "events": out}).watch()
    assert code == 1 and "merge queue took it out" in line
    assert GitHub({"checks": [check(completed_at="2026-12-24T11:00:00Z")], "events": out}).watch()[0] == 0


def test_not_ready_while_behind_unknown_or_blocked_without_checks():
    assert "is behind main" in GitHub({"checks": [check()], "pr": {"mergeable_state": "behind", "auto_merge": ARMED}}).watch()[1]
    for pr in ({"mergeable": None, "mergeable_state": "unknown"}, {"mergeable_state": "blocked"}):
        assert "Stopped watching" in GitHub({"pr": pr}).watch()[1]


def test_an_old_failure_that_passed_on_a_newer_run_is_not_red():
    assert GitHub({"checks": [check(conclusion="failure"), check(id=8)]}).watch()[0] == 0


def test_conflict_and_closed():
    assert "conflict with main" in GitHub({"pr": {"mergeable": False, "mergeable_state": "dirty"}}).watch()[1]
    assert GitHub({"pr": {"state": "closed"}}).watch() == (1, "Pull request 12 was closed without merging.")


def test_red_names_the_job_its_first_error_line_and_the_kind():
    gh = GitHub({"checks": [check("checks", "failure", completed_at="2026-12-24T10:05:00Z"), check("python", "failure"), check("ui", None)]},
                job={"steps": [{"name": "Python tests", "conclusion": "failure"}]}, log=(FIX / "pytest-fail.txt").read_text())
    code, line = gh.watch()
    assert code == 1
    assert line.startswith("Pull request 12 is red. python failed (test-fail): FAILED tests/test_events.py::")
    assert line.endswith("(and 1 more failed)") and "\n" not in line


def test_a_timeout_is_red_although_github_calls_it_cancelled():
    line = GitHub({"checks": [check("ui", "cancelled")]}, notes=["The job has exceeded the maximum execution time of 15m0s"]).watch()[1]
    assert "ui failed (timeout)" in line


def test_cancelled_is_not_ready_unless_a_new_run_starts():
    assert GitHub({"checks": [check("ui", "cancelled")]}).watch()[1] == (
        "Pull request 12 isn't ready. ui was cancelled, so it has to run again.")
    newer = GitHub({"checks": [check("ui", "cancelled")]}, {"checks": [check("ui", "cancelled"), check("ui", None, id=8)]},
                   {"checks": [check("ui", "cancelled"), check("ui", id=8)]})
    assert newer.watch()[0] == 0


def test_other_services_and_an_unreadable_log_are_not_guessed_at():
    status = {"context": "ci/other", "state": "failure", "description": "Build failed", "updated_at": "x"}
    assert "ci/other failed (unknown): Build failed" in GitHub({"statuses": [status]}).watch()[1]
    assert "tests failed (unknown): its log couldn't be read" in GitHub({"checks": [check(conclusion="failure")]}).watch()[1]


def test_text_from_the_pull_request_cannot_control_the_terminal():
    status = {"context": "a\x1b[2Jb", "state": "error", "description": "x\x1b]0;hi\x07\n\u202ey" + "z" * 999}
    line = GitHub({"statuses": [status]}).watch()[1]
    assert line.isprintable() and len(line) < 400


def test_it_only_reads(monkeypatch):
    seen = []
    monkeypatch.setattr(w.subprocess, "run", lambda argv, **k: seen.append(argv) or w.subprocess.CompletedProcess(argv, 0, "{}", ""))
    w.gh("a/path")
    assert seen == [["gh", "api", "a/path"]], "a path alone is a GET"


def test_time_limit():
    gh = GitHub({"checks": [check("ui", None)]})
    code, line = gh.watch()
    assert code == 1 and line == "Stopped watching after 2 hours. Pull request 12 is still open, waiting for 1 of 1 checks."
    assert gh.now <= w.LIMIT and gh.looks < 40


def test_offline_ends_at_once_but_a_short_break_does_not():
    off, busy = w.GhError("GitHub can't be reached."), {"checks": [check("ui", None)]}
    assert GitHub(off).watch() == (2, "GitHub can't be reached.")
    assert GitHub(busy, off, off, {"pr": {"merged": True}}).watch()[0] == 0
    assert GitHub(busy, off).watch()[0] == 2
    page = GitHub(busy)
    page.__class__ = type("SignIn", (GitHub,), {"__call__": lambda self, path: "<html>"})
    assert page.watch()[0] == 2 and "couldn't be read" in page.watch()[1]


@pytest.mark.parametrize("stderr, says", [
    ("To get started with GitHub CLI, please run:  gh auth login", "isn't signed in"),
    ("error connecting to api.github.com\ncheck your internet connection", "can't be reached"),
    ("gh: Not Found (HTTP 404)", "doesn't have this pull request"),
    ("fatal: not a git repository", "not a git repository"),
])
def test_command_says_why_gh_failed(monkeypatch, capsys, stderr, says):
    monkeypatch.setattr(w.subprocess, "run", lambda *a, **k: w.subprocess.CompletedProcess(a, 1, "", stderr))
    assert cli.main(["pr", "watch", "12"]) == 2
    out = capsys.readouterr().out
    assert says in out and out.count("\n") == 1


def test_a_log_with_colors_is_read_although_a_newer_gh_refuses_it(monkeypatch):
    seen = []

    def run(argv, **k):
        seen.append(argv)
        ok = argv[-1] == "--allow-escape-sequences"
        return w.subprocess.CompletedProcess(argv, 0 if ok else 1, "\x1b[31mlog" if ok else "", "" if ok else "the response contains terminal escape sequences; pass --allow-escape-sequences to output it anyway\n")
    monkeypatch.setattr(w.subprocess, "run", run)
    assert w.gh("x/logs") == "\x1b[31mlog" and len(seen) == 2


def test_command_without_gh_and_with_a_wrong_number(monkeypatch, capsys):
    monkeypatch.setattr(w.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("gh")))
    assert cli.main(["pr", "watch", "#12"]) == 2
    assert "cli.github.com" in capsys.readouterr().out
    assert cli.main(["pr", "watch", "twelve"]) == 2
