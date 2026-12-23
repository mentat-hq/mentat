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


def test_repomap_build_rank_render_and_guards(tmp_path: Path):
    from mentat import repomap

    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "pkg" / "__init__.py").write_text("")
    (tmp_path / "src" / "pkg" / "helper.py").write_text(
        '"""Format tool calls."""\ndef parse_tool_calls(text):\n    return []\n'
    )
    (tmp_path / "src" / "pkg" / "runner.py").write_text(
        'from . import helper\n\ndef execute_turn():\n    return helper.parse_tool_calls("")\n'
    )
    (tmp_path / "src" / "pkg" / "ui.js").write_text(
        'import { fmt } from "./util";\nexport function renderPanel() { return fmt(); }\n'
    )
    (tmp_path / "src" / "pkg" / "util.js").write_text('export function fmt() { return "ok"; }\n')
    (tmp_path / "tests" / "test_helper.py").write_text("from pkg import helper\ndef test_parse(): pass\n")

    # Symlink outside root and >512KB file must both be skipped.
    outside = tmp_path.parent / "repomap_outside.py"
    outside.write_text("def secret_leak():\n    return 1\n")
    (tmp_path / "src" / "pkg" / "badlink.py").symlink_to(outside)
    (tmp_path / "src" / "pkg" / "huge.py").write_text("# " + ("x" * 520_000) + "\ndef giant(): pass\n")

    g1 = repomap.build(tmp_path)
    assert "src/pkg/badlink.py" not in g1.nodes
    assert "src/pkg/huge.py" not in g1.nodes
    assert "src/pkg/helper.py" in g1.nodes["src/pkg/runner.py"].imports
    assert "src/pkg/runner.py" in g1.nodes["src/pkg/helper.py"].imported_by
    assert "src/pkg/util.js" in g1.nodes["src/pkg/ui.js"].imports
    assert "src/pkg/ui.js" in g1.nodes["src/pkg/util.js"].imported_by

    # Cache hit returns identical object; modifying a file invalidates cache.
    assert repomap.build(tmp_path) is g1
    (tmp_path / "src" / "pkg" / "helper.py").write_text(
        '"""Format tool calls."""\ndef parse_tool_calls(text):\n    return [1]\n'
    )
    g2 = repomap.build(tmp_path)
    assert g2 is not g1

    # Querying helper symbol surfaces both helper.py and its importer runner.py.
    ranked = repomap.rank(tmp_path, "parse_tool_calls formatting", top_k=4)
    ranked_paths = [p for p, _ in ranked]
    assert "src/pkg/helper.py" in ranked_paths
    assert "src/pkg/runner.py" in ranked_paths
    # Deterministic across repeated calls.
    assert repomap.rank(tmp_path, "parse_tool_calls formatting", top_k=4) == ranked

    rendered = repomap.render(tmp_path, "parse_tool_calls formatting", max_chars=240, top_k=4)
    assert len(rendered) <= 240
    assert "src/pkg/helper.py" in rendered
    assert "parse_tool_calls" in rendered
    assert repomap.rank(tmp_path, "fix it") == []


def test_bare_filename_resolution_and_repomap_agent_hook(tmp_path: Path, monkeypatch):
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "pkg" / "worker.py").write_text("def run_step():\n    return 1\n")
    (tmp_path / "tests" / "worker.py").write_text("def helper():\n    return 2\n")
    (tmp_path / "tests" / "test_worker.py").write_text("def test_run_step():\n    assert True\n")

    # Bare filename prefers src/ over tests/.
    loc = localise.locate(tmp_path, "Update worker.py to handle retries", use_repomap=True)
    assert "src/pkg/worker.py (2 lines)" in loc
    assert "nearest test: tests/test_worker.py" in loc
    assert localise.locate(tmp_path, "fix it", use_repomap=True) == ""

    # Turn-1 hook appends to user message when REPOMAP=1, never mutates messages[0], and does not duplicate.
    monkeypatch.setenv("MENTAT_REPOMAP", "1")
    a = agent.Agent(tmp_path, "m", FakeUI(), enable_mcp=False)
    sys_before = a.messages[0]["content"]
    a.chat = lambda: {"role": "assistant", "content": "done"}  # type: ignore[method-assign]
    a.run("Fix run_step in worker.py")
    assert a.messages[0]["content"] == sys_before
    user_msg = a.messages[a._task_idx]["content"]
    assert "Located code & tests (verified on disk before Turn 1):" in user_msg
    assert "src/pkg/worker.py" in user_msg
    assert user_msg.count("Located code & tests (verified on disk before Turn 1):") == 1

    # Already-located brief from orchestrator is not duplicated.
    a2 = agent.Agent(tmp_path, "m", FakeUI(), enable_mcp=False)
    a2.chat = lambda: {"role": "assistant", "content": "done"}  # type: ignore[method-assign]
    brief = Orchestrator.build_worker_brief("Fix run_step in worker.py", root=tmp_path)
    a2.run(brief)
    user_msg2 = a2.messages[a2._task_idx]["content"]
    assert user_msg2.count("Located code & tests (verified on disk before Turn 1):") == 1


M1_IDS = {f"pr{n}" for n in (201, 204, 206, 210, 230, 248, 250, 255, 257, 261, 264, 326, 332, 342, 410)}


def test_repomap_heldout_recall_gate():
    import json

    root = Path(__file__).resolve().parent.parent
    tasks = [t for t in json.loads((root / "bench" / "selfhost" / "pr_tasks.json").read_text()) if t["id"] in M1_IDS]
    assert len(tasks) == 15

    all_hits = partial_hits = empty = 0
    for t in tasks:
        loc = localise.locate(root, t["prompt"], use_repomap=True)
        if not loc.strip():
            empty += 1
            continue
        hits = sum(1 for s in t["scope"] if s in loc)
        if hits == len(t["scope"]):
            all_hits += 1
        elif hits > 0:
            partial_hits += 1
    assert empty == 0
    assert all_hits >= 10
    assert all_hits + partial_hits >= 13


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
    loc_cfg = localise.locate(tmp_path, "Update `mentat.reviewer` description", use_repomap=False)
    assert "src/mentat/reviewer.py" not in loc_cfg
    assert "vscode-extension/package.json" in loc_cfg




