"""Tests for pre-Turn-1 code localisation (#431) and existing-file write_file overwrite guard."""

from __future__ import annotations

from pathlib import Path

from mentat import agent, localise
from mentat.orchestrator import Orchestrator
from test_agent import FakeUI


def test_locate_resolves_named_files_symbols_and_nearest_tests(tmp_path: Path):
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "pkg" / "approvals.py").write_text(
        "def ok():\n    return True\n\n_WORM_BLIND = {'sudo', 'su'}\n")
    (tmp_path / "tests" / "test_approvals.py").write_text("def test_ok():\n    assert True\n")

    loc = localise.locate(tmp_path, "Add wsl to `_WORM_BLIND` in src/pkg/approvals.py")
    assert "src/pkg/approvals.py (4 lines)" in loc
    assert "nearest test: tests/test_approvals.py" in loc
    assert "L4: _WORM_BLIND = {'sudo', 'su'}" in loc

    # Symbol-only lookup when no file path is given
    loc2 = localise.locate(tmp_path, "Check `_WORM_BLIND` handling")
    assert "src/pkg/approvals.py:L4" in loc2
    assert "tests/test_approvals.py" in loc2

    # Plain chat without files/symbols returns empty string
    assert localise.locate(tmp_path, "fix it") == ""

    # Symlinks pointing outside root are ignored by both path and symbol lookup
    outside = tmp_path.parent / "outside_secret.py"
    outside.write_text("SECRET_TOKEN = 'nope'\n")
    (tmp_path / "src" / "pkg" / "link.py").symlink_to(outside)
    assert localise.locate(tmp_path, "Check `SECRET_TOKEN` in src/pkg/link.py") == ""


def test_build_worker_brief_appends_located_block_when_root_passed(tmp_path: Path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "demo.py").write_text("def check_counts():\n    return ''\n")
    brief = Orchestrator.build_worker_brief("Update `check_counts` in src/demo.py", root=tmp_path)
    assert "Located code & tests (verified on disk before Turn 1):" in brief
    assert "src/demo.py (2 lines)" in brief
    assert "L1: def check_counts():" in brief


def test_write_file_refuses_to_overwrite_existing_file_over_50_lines(tmp_path: Path):
    big = tmp_path / "big.py"
    big.write_text("".join(f"x_{i} = {i}\n" for i in range(60)))
    small = tmp_path / "small.py"
    small.write_text("a = 1\n")
    ws = agent.Workspace(tmp_path, FakeUI())
    ws.ui.auto_edit = True
    ws.ensure_branch = lambda: (True, "")  # type: ignore[method-assign]

    res = ws.write_file("big.py", "replaced = 1\n")
    assert res.startswith("NOT WRITTEN: big.py already exists (60 lines)")
    assert "replace_in_file" in res
    assert "x_59 = 59" in big.read_text()

    # Small existing files (<=50 lines) and brand-new files still work
    assert ws.write_file("small.py", "a = 2\n").startswith("updated small.py")
    assert ws.write_file("brand_new.py", "".join(f"y_{i} = {i}\n" for i in range(80))).startswith("created brand_new.py")


def test_dotted_config_key_does_not_decoy_and_keeps_snake_case_tail(tmp_path: Path):
    (tmp_path / "src" / "mentat").mkdir(parents=True)
    (tmp_path / "vscode-extension").mkdir(parents=True)
    (tmp_path / "src" / "mentat" / "cli.py").write_text("reviewer = 'default'\n")
    (tmp_path / "vscode-extension" / "package.json").write_text('{"mentat.reviewer": {"type": "string"}}\n')

    # Plain lowercase tail `reviewer` is not split out of `mentat.reviewer`, so cli.py is not decoyed.
    assert localise._extract_symbols("Update `mentat.reviewer` description", []) == ["mentat.reviewer"]
    loc_sym_only = localise.locate(tmp_path, "Update `mentat.reviewer` description")
    assert "src/mentat/cli.py" not in loc_sym_only

    # When vscode-extension/package.json is named, locate finds it and still does not decoy to cli.py.
    loc_with_path = localise.locate(tmp_path, "Update `mentat.reviewer` in vscode-extension/package.json")
    assert "vscode-extension/package.json (1 lines)" in loc_with_path
    assert 'L1: {"mentat.reviewer": {"type": "string"}}' in loc_with_path
    assert "src/mentat/cli.py" not in loc_with_path

    # snake_case tail is still extracted from dotted keys.
    assert localise._extract_symbols("Inspect `ctxguard.check_counts`", []) == [
        "ctxguard.check_counts",
        "check_counts",
    ]

