"""Unit tests for scripts/ci_guards.py."""

from __future__ import annotations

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
