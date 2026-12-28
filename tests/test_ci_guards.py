"""Unit tests for scripts/ci_guards.py."""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ci_guards  # noqa: E402


@pytest.mark.parametrize(
    "path",
    [
        "scripts/mockups/approved.json",
        ".github/workflows/ci.yml",
        "AGENTS.md",
        ".mentat/agent-size.json",
    ],
)
def test_mentat_branch_lock_blocks_protected_files(path: str) -> None:
    errs = ci_guards.check_mentat_branch_lock("mentat/fix", [path])
    assert len(errs) == 1
    assert path in errs[0]


@pytest.mark.parametrize(
    ("branch", "changed"),
    [
        ("agy/fix", ["scripts/mockups/approved.json", "AGENTS.md"]),
        ("mentat/fix", ["src/mentat/cli.py"]),
    ],
)
def test_mentat_branch_lock_allows_non_mentat_or_unprotected(
    branch: str, changed: list[str]
) -> None:
    assert ci_guards.check_mentat_branch_lock(branch, changed) == []


def test_empty_env_parse_catches_direct_get(tmp_path: Path) -> None:
    bad = tmp_path / "bad_env.py"
    bad.write_text(
        "import os\n"
        'a = int(os.environ.get("X", "1"))\n'
        'b = float(env.get("Y", "1.0"))\n',
        encoding="utf-8",
    )
    errs = ci_guards.check_empty_env_parse([bad])
    assert len(errs) == 2
    assert "int(os.environ.get(...))" in errs[0]
    assert "float(env.get(...))" in errs[1]


def test_empty_env_parse_allows_or_fallback(tmp_path: Path) -> None:
    good = tmp_path / "good_env.py"
    good.write_text(
        "import os\n"
        'a = int(os.environ.get("X") or "1")\n',
        encoding="utf-8",
    )
    assert ci_guards.check_empty_env_parse([good]) == []


def test_switches_default_off_passes_on_clean_repo() -> None:
    assert ci_guards.check_switches_default_off() == []


def test_no_experiment_is_past_its_end_date() -> None:
    """Fails on the day after a switch's end date: decide it, don't move the date."""
    assert ci_guards.check_switches_end() == []


@pytest.mark.parametrize("end,said", [
    ("2027-01-01", ""), ("2027-01-15", ""), ("2026-12-31", "ended 2026-12-31"),
    ("2027-01-16", "15 days away"), ("soon", "must be YYYY-MM-DD"), ("", "must be YYYY-MM-DD"),
    ("20270105", "must be YYYY-MM-DD"),
])
def test_switch_end_dates(monkeypatch, end: str, said: str) -> None:
    from mentat import switches
    monkeypatch.setattr(switches, "ENDS", {"SOME_SWITCH": end})
    errs = ci_guards.check_switches_end(datetime.date(2027, 1, 1))
    assert (said in errs[0] and "SOME_SWITCH" in errs[0]) if said else errs == []


@pytest.mark.parametrize("before,moved", [("2027-01-05", True), ("2027-01-10", False), ("2027-01-12", False)])
def test_an_end_date_never_moves_later(monkeypatch, before: str, moved: bool) -> None:
    from mentat import switches
    monkeypatch.setattr(switches, "ENDS", {"SOME_SWITCH": "2027-01-10"})
    base = ci_guards._ends_in(f'ENDS: dict[str, str] = {{"SOME_SWITCH": "{before}"}}\n')
    errs = ci_guards.check_switches_end(datetime.date(2027, 1, 1), base)
    assert ("moved" in errs[0]) if moved else errs == []
    assert ci_guards._ends_in("NAMES = []\n") == {} == ci_guards._ends_in("ENDS = dict(a=1)\n")
    assert ci_guards._ends_in('ENDS = {"A": "2027-01-01"}\n') == {"A": "2027-01-01"}


@pytest.mark.parametrize(
    "email",
    [
        "12345+user@users.noreply.github.com",
        "dev@google.com",
        "bot@mentat.local",
    ],
)
def test_allowed_email_re_accepts_allowed_domains(email: str) -> None:
    assert ci_guards.ALLOWED_EMAIL_RE.search(email) is not None


def test_allowed_email_re_rejects_personal_email() -> None:
    assert ci_guards.ALLOWED_EMAIL_RE.search("person@gmail.com") is None


@pytest.mark.parametrize(
    "body",
    [
        "Closes #12",
        "Fixes #12",
        "Resolves #12",
        "Refs #12\nLeft on #12: follow-up tests",
    ],
)
def test_check_pr_body_accepts_valid_links(body: str) -> None:
    assert ci_guards.check_pr_body(body) == []


def test_check_pr_body_accepts_no_issue_label() -> None:
    assert ci_guards.check_pr_body("", labels={"no-issue"}) == []


@pytest.mark.parametrize(
    "body",
    [
        "Refs #12",
        "",
        "Just a summary without issue reference",
    ],
)
def test_check_pr_body_rejects_missing_or_incomplete_links(body: str) -> None:
    assert len(ci_guards.check_pr_body(body)) == 1


def test_main_pr_body_exit_codes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PR_LABELS", raising=False)
    monkeypatch.setenv("GITHUB_HEAD_REF", "agy/test")
    monkeypatch.setattr(ci_guards, "_git", lambda *a, **k: "")
    assert ci_guards.main(["--pr-body", "Closes #12"]) == 0
    assert ci_guards.main(["--pr-body", "no link"]) == 1
    assert ci_guards.main(["--pr-body", "no link", "--label", "no-issue"]) == 0


def test_a_pull_request_that_users_get_needs_a_note(monkeypatch, capsys) -> None:
    git = ci_guards._git
    monkeypatch.setenv("CI_BASE_REF", "HEAD")  # CI's checkout has no main
    monkeypatch.delenv("PR_LABELS", raising=False)
    monkeypatch.setattr(ci_guards, "_git", lambda *a, **k: "ui/src/app/a.ts" if a[:2] == ("diff", "--name-only") else git(*a, **k))
    assert ci_guards.main(["--pr-body", "Closes #1"]) == 1 and "notes/README.md" in capsys.readouterr().err
    assert ci_guards.main(["--pr-body", "Closes #1", "--label", "no-note"]) == 0
    assert ci_guards.main([]) == 0  # the prepush check runs before there is a pull request
