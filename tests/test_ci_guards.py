"""Unit tests for scripts/ci_guards.py."""

from __future__ import annotations

import datetime
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CI = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
sys.path.insert(0, str(ROOT / "scripts"))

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


def _ci_step(name: str) -> str:
    return re.split(r"\n      - |\n\n", CI[CI.index(name):], maxsplit=1)[0]


def test_ci_runs_mentat_lock_only_and_allows_contributors(tmp_path: Path, monkeypatch, capsys) -> None:
    changes = CI[CI.index("\n  changes:"):CI.index("\n  python-and-syntax:")]
    guard = _ci_step("- name: Mentat branch lock")
    assert guard in changes and "if: github.event_name == 'pull_request' && github.event.pull_request.head.repo.full_name == github.repository" in guard and "PR_LABELS" not in guard
    assert "CI_BASE_REF: refs/remotes/origin/${{ github.base_ref }}" in guard and "run: python3 scripts/ci_guards.py --mentat-branch-lock" in guard

    repo = tmp_path / "repo"
    (repo / ".github" / "workflows").mkdir(parents=True)
    (repo / ".github" / "workflows" / "ci.yml").write_text("name: CI\n", encoding="utf-8")

    def git(*a: str, email: str = "mentat@mentat.local") -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", f"user.email={email}", *a], cwd=repo, check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-qm", "base")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    git("checkout", "-qb", "alice/ci-tweak")
    (repo / ".github" / "workflows" / "ci.yml").write_text("name: CI\n# tweak\n", encoding="utf-8")
    git("add", ".github/workflows/ci.yml")
    git("commit", "-qm", "tweak workflow", email="alice@gmail.com")

    orig_git = ci_guards._git
    monkeypatch.setenv("CI_BASE_REF", "origin/main")
    monkeypatch.delenv("PR_LABELS", raising=False)
    monkeypatch.delenv("GITHUB_BASE_REF", raising=False)
    monkeypatch.setattr(ci_guards, "_git", lambda *a, **k: orig_git(*a, cwd=repo))

    # Contributor branch with personal email and changed workflow passes this PR step.
    assert ci_guards.check_commit_emails("origin/main", cwd=repo)
    monkeypatch.setenv("GITHUB_HEAD_REF", "alice/ci-tweak")
    assert ci_guards.main(["--mentat-branch-lock"]) == 0
    # A mentat/* branch altering a workflow fails the lock.
    monkeypatch.setenv("GITHUB_HEAD_REF", "mentat/self-fix")
    assert ci_guards.main(["--mentat-branch-lock"]) == 1 and ".github/workflows/ci.yml" in capsys.readouterr().err
    # So does one with a name that git would quote, and one that moves a locked file away.
    git("checkout", "-qb", "mentat/odd", "main")
    (repo / ".github" / "workflows" / "é.yml").write_text("name: x\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-qm", "odd name")
    assert ci_guards.main(["--mentat-branch-lock"]) == 1 and "é.yml" in capsys.readouterr().err
    git("checkout", "-qb", "mentat/move", "main")
    git("mv", ".github/workflows/ci.yml", "ci.txt")
    git("commit", "-qm", "move")
    assert ci_guards.main(["--mentat-branch-lock"]) == 1 and ".github/workflows/ci.yml" in capsys.readouterr().err
    assert ci_guards.check_mentat_branch_lock("mentat/x", ["scripts/ci_guards.py"])
    # Missing base ref fails closed on mentat/* instead of silently passing.
    monkeypatch.setattr(ci_guards, "_git", lambda *a, **k: "")
    assert ci_guards.main(["--mentat-branch-lock"]) == 1 and "mentat/*" in capsys.readouterr().err
    # Honest everyday use: mentat/* editing normal code passes.
    monkeypatch.setattr(ci_guards, "_git", lambda *a, **k: "src/mentat/switches.py" if a[:2] == ("diff", "--name-only") else orig_git(*a, cwd=repo))
    assert ci_guards.main(["--mentat-branch-lock"]) == 0


def test_ci_pass_tree_uses_quoted_env_not_inline_expression(tmp_path: Path) -> None:
    step = _ci_step("- name: Leave a pass for the merge queue")
    assert "TREE: ${{ needs.changes.outputs.tree }}" in step
    run_line = next(line.split("run:", 1)[1].strip() for line in step.splitlines() if line.strip().startswith("run:"))
    assert "${{" not in run_line and '"$TREE"' in run_line
    assert '[[ "$tree" =~ ^[0-9a-f]{40}$ ]] || tree=""' in _ci_step("- name: The files this run tests")

    normal = "a" * 40
    subprocess.run(["bash", "-e", "-c", run_line], env={"PATH": "/usr/bin:/bin", "RUNNER_TEMP": str(tmp_path), "TREE": normal}, check=True)
    assert (tmp_path / "ci-pass.txt").read_text(encoding="utf-8") == f"{normal}\n"

    payload = 'x\'$(touch "$RUNNER_TEMP/injected")\''
    subprocess.run(["bash", "-e", "-c", run_line], env={"PATH": "/usr/bin:/bin", "RUNNER_TEMP": str(tmp_path), "TREE": payload}, check=True)
    assert not (tmp_path / "injected").exists() and (tmp_path / "ci-pass.txt").read_text(encoding="utf-8") == f"{payload}\n"
