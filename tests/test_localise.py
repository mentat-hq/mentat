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


def test_write_file_refuses_to_overwrite_existing_file_over_50_lines(tmp_path: Path, monkeypatch):
    big = tmp_path / "big.py"
    big.write_text("".join(f"x_{i} = {i}\n" for i in range(60)))
    huge = tmp_path / "huge.py"
    huge.write_text("".join(f"h_{i} = {i}\n" for i in range(210)))
    small = tmp_path / "small.py"
    small.write_text("a = 1\n")
    ws = agent.Workspace(tmp_path, FakeUI())
    ws.ui.auto_edit = True
    ws.ensure_branch = lambda: (True, "")  # type: ignore[method-assign]

    # With edittx off, threshold is 50 lines: refuses 60-line existing file.
    monkeypatch.setenv("MENTAT_EDIT_CHECK", "0")
    res = ws.write_file("big.py", "replaced = 1\n")
    assert res.startswith("NOT WRITTEN: big.py already exists (60 lines)")
    assert "replace_in_file" in res
    assert "x_59 = 59" in big.read_text()

    # With edittx on, threshold rises to 200 lines: 60-line file allowed, 210-line existing file refused.
    monkeypatch.setenv("MENTAT_EDIT_CHECK", "1")
    res_huge = ws.write_file("huge.py", "replaced = 1\n")
    assert res_huge.startswith("NOT WRITTEN: huge.py already exists (210 lines)")
    assert ws.write_file("big.py", "replaced = 1\n").startswith("updated big.py")

    # Small existing files (<=50 lines) and brand-new files still work, and a >200-line file created
    # earlier in the same session can be overwritten freely (even when edittx is off).
    assert ws.write_file("small.py", "a = 2\n").startswith("updated small.py")
    assert ws.write_file("brand_new.py", "".join(f"y_{i} = {i}\n" for i in range(220))).startswith("created brand_new.py")
    monkeypatch.setenv("MENTAT_EDIT_CHECK", "0")
    assert ws.write_file("brand_new.py", "y_0 = 99\n").startswith("updated brand_new.py")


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


def test_bare_filename_resolution(tmp_path: Path):
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "pkg" / "worker.py").write_text("def run_step():\n    return 1\n")
    (tmp_path / "tests" / "worker.py").write_text("def helper():\n    return 2\n")
    (tmp_path / "tests" / "test_worker.py").write_text("def test_run_step():\n    assert True\n")

    # Bare filename prefers src/ over tests/.
    loc = localise.locate(tmp_path, "Update worker.py to handle retries")
    assert "src/pkg/worker.py (2 lines)" in loc
    assert "nearest test: tests/test_worker.py" in loc
    assert localise.locate(tmp_path, "fix it") == ""


def test_locate_resolves_dotted_module_symbol(tmp_path: Path):
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "src" / "other").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "pkg" / "alpha.py").write_text("def merging(root):\n    return root\n")
    (tmp_path / "src" / "pkg" / "util.py").write_text("x = 1\n")
    (tmp_path / "src" / "other" / "util.py").write_text("x = 2\n")
    (tmp_path / "tests" / "test_alpha.py").write_text("def test_merging():\n    assert True\n")

    # Resolves dotted module.symbol including plain lowercase call and brand-new symbol.
    loc = localise.locate(tmp_path, "Update `alpha.merging(root)` and add `alpha.helper_fn(x)`")
    assert "src/pkg/alpha.py (2 lines)" in loc
    assert "nearest test: tests/test_alpha.py" in loc
    assert "L1: def merging(root):" in loc

    # Resolves 3-part <pkg>.<mod>.<sym> and <pkg>.<mod> module references.
    loc_pkg_mod = localise.locate(tmp_path, "Inspect `pkg.alpha` module")
    assert "src/pkg/alpha.py (2 lines)" in loc_pkg_mod
    assert localise.resolve_module_file(tmp_path, "pkg", "util") == "src/pkg/util.py"

    # Ambiguous bare module name returns None (never guesses).
    assert localise.resolve_module_file(tmp_path, None, "util") is None
    assert localise.extract_module_refs("Ignore `os.path`, `self.foo`, and `alpha.py`") == []


def test_locate_assignment_ref_and_missing_top_level_export_note(tmp_path: Path):
    assert localise.extract_module_refs("Set `orchestrator.STUCK_EDITS = 10` and `pkg.mod.FLAG=True`") == [
        (None, "orchestrator", "STUCK_EDITS"),
        ("pkg", "mod", "FLAG"),
    ]
    assert localise.extract_module_refs("Check `mod.x == 1` and `mod.x != 1`") == []

    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "src" / "pkg" / "alpha.py").write_text("def existing():\n    pass\n")

    loc_missing = localise.locate(tmp_path, "Add `alpha.STUCK_EDITS = 10` and `alpha.helper_fn(x)`")
    note_lines = [line for line in loc_missing.splitlines() if "not in" in line and "yet" in line]
    assert len(note_lines) == 1
    assert "`STUCK_EDITS`" in note_lines[0]
    assert "`helper_fn`" in note_lines[0]
    assert "module top level" in note_lines[0]

    loc_existing = localise.locate(tmp_path, "Update `alpha.existing()`")
    assert not any("not in" in line and "yet" in line for line in loc_existing.splitlines())

    loc_negated = localise.locate(tmp_path, "Do not add `alpha.nope()`")
    assert not any("not in" in line and "yet" in line for line in loc_negated.splitlines())


def test_locate_flat_layout_and_json_config_key_guard(tmp_path: Path):
    # Flat-layout <root>/mypkg/alpha.py alongside <root>/tests/test_alpha.py must be discovered.
    (tmp_path / "mypkg").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "mypkg" / "alpha.py").write_text("def fn(x):\n    return x\n")
    (tmp_path / "tests" / "test_alpha.py").write_text("def test_fn():\n    assert True\n")
    loc = localise.locate(tmp_path, "Update `alpha.fn(x)`")
    assert "mypkg/alpha.py (2 lines)" in loc
    assert "L1: def fn(x):" in loc

    # JSON config key "mentat.reviewer" in package.json must NOT decoy to src/mentat/reviewer.py.
    (tmp_path / "src" / "mentat").mkdir(parents=True)
    (tmp_path / "vscode-extension").mkdir()
    (tmp_path / "src" / "mentat" / "reviewer.py").write_text("def review():\n    return True\n")
    (tmp_path / "vscode-extension" / "package.json").write_text(
        '{\n  "contributes": {\n    "configuration": {\n      "properties": {\n'
        '        "mentat.reviewer": {"type": "string"}\n      }\n    }\n  }\n}\n'
    )
    loc_cfg = localise.locate(tmp_path, "Update `mentat.reviewer` description")
    assert "src/mentat/reviewer.py" not in loc_cfg
    assert "vscode-extension/package.json" in loc_cfg




