"""Tests for edittx ruff F,E9 checks, __all__ export check, and #395 Ephemeral Error Rewind."""

from __future__ import annotations

import pytest

from mentat import edittx
from test_edittx import _agent, _edit, _project, _run


@pytest.fixture(autouse=True)
def _defaults(monkeypatch):
    monkeypatch.delenv("MENTAT_EDIT_CHECK", raising=False)
    monkeypatch.delenv("MENTAT_EDITTX_RUFF", raising=False)
    monkeypatch.delenv("MENTAT_ERROR_REWIND", raising=False)


def test_ruff_reverts_new_undefined_name_f821(tmp_path, monkeypatch):
    if edittx.ruff_bin(tmp_path) is None:
        pytest.skip("ruff binary not available")
    p = tmp_path / "mod.py"
    clean = "def f():\n    return 1\n"
    p.write_text(clean)
    a = _agent(tmp_path)
    tools = _run(a, [_edit("mod.py", "    return 1", "    return undefined_var")])
    assert tools[0].startswith("REVERTED:") and "F821" in tools[0]
    assert p.read_text() == clean

    # Pre-existing F821 in `before` is not blamed on an unrelated edit.
    dirty = "def f():\n    return pre_existing_undef\n\n\ndef g():\n    return 1\n"
    p.write_text(dirty)
    a2 = _agent(tmp_path)
    tools2 = _run(a2, [_edit("mod.py", "    return 1", "    return 2")])
    assert tools2[0].startswith("updated mod.py")

    # MENTAT_EDITTX_RUFF=0 disables the ruff check.
    monkeypatch.setenv("MENTAT_EDITTX_RUFF", "0")
    p.write_text(clean)
    a3 = _agent(tmp_path)
    tools3 = _run(a3, [_edit("mod.py", "    return 1", "    return undefined_var")])
    assert tools3[0].startswith("updated mod.py")


def test_ruff_warns_without_reverting_on_unused_import_f401(tmp_path):
    if edittx.ruff_bin(tmp_path) is None:
        pytest.skip("ruff binary not available")
    p = tmp_path / "mod.py"
    old = "def f():\n    return 1\n"
    new = "import os\n\n\ndef f():\n    return 1\n"
    ec = edittx.EditCheck(tmp_path)
    state = ec.before(p, old)
    why = ec.after(p, new, state)
    assert why == ""
    assert "Ruff warning" in ec.last_warning and "F401" in ec.last_warning


def test_missing_exports_reverts_broken_all(tmp_path, monkeypatch):
    p = tmp_path / "mod.py"
    old = "def add(a, b):\n    return a + b\n"
    ec = edittx.EditCheck(tmp_path)

    bad_all = '__all__ = ["add", "ghost_fn"]\n\n\n' + old
    why = ec.after(p, bad_all, ec.before(p, old))
    assert "undefined name(s) in `__all__`" in why and "ghost_fn" in why
    assert ec.note("mod.py", why).startswith("REVERTED:")

    # Modules with `def __getattr__` or `from x import *` are skipped cleanly by missing_exports.
    with_getattr = bad_all + "\ndef __getattr__(name):\n    return name\n"
    with_star = "from other import *\n" + bad_all
    assert edittx.missing_exports(p, with_getattr) == set()
    assert edittx.missing_exports(p, with_star) == set()
    monkeypatch.setenv("MENTAT_EDITTX_RUFF", "0")
    assert ec.after(p, with_getattr, ec.before(p, old)) == ""
    assert ec.after(p, with_star, ec.before(p, old)) == ""


def test_splice_failed_edit_turns_only_after_clean_edit_and_shifts_checkpoints(tmp_path, monkeypatch):
    # While an edit is still failed/reverted (no clean edit yet), the (assistant, tool) error turn stays.
    root = _project(tmp_path)
    a = _agent(root)
    tools_only_fail = _run(a, [_edit("pkg/calc.py", "    return a + b", "      return a + b\n    pass")])
    assert len(tools_only_fail) == 1 and tools_only_fail[0].startswith("REVERTED:")
    assert any(m.get("role") == "tool" and str(m.get("content", "")).startswith("REVERTED:") for m in a.messages)

    # Once a subsequent clean edit succeeds, splice removes superseded failed pairs, preserves
    # messages[0], task, and the clean edit, and shifts checkpoints > spliced_idx.
    sys_msg = {"role": "system", "content": "sys"}
    task_msg = {"role": "user", "content": "task"}
    fail1_a = {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "replace_in_file"}}]}
    fail1_t = {"role": "tool", "tool_name": "replace_in_file", "content": "REVERTED: bad indent"}
    fail2_a = {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "write_file"}}]}
    fail2_t = {"role": "tool", "tool_name": "write_file", "content": "Error: bad path"}
    clean_a = {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "replace_in_file"}}]}
    clean_t = {"role": "tool", "tool_name": "replace_in_file", "content": "updated pkg/calc.py"}
    msgs = [sys_msg, task_msg, fail1_a, fail1_t, fail2_a, fail2_t, clean_a, clean_t]
    checkpoints = [(1, 0), (6, 1)]

    spliced = edittx.splice_failed_edit_turns(msgs, min_idx=2, checkpoints=checkpoints)
    assert spliced == 2
    assert msgs == [sys_msg, task_msg, clean_a, clean_t]
    assert checkpoints == [(1, 0), (2, 1)]

    # MENTAT_ERROR_REWIND=0 disables splicing in the agent loop.
    monkeypatch.setenv("MENTAT_ERROR_REWIND", "0")
    sub = tmp_path / "off"
    sub.mkdir()
    _project(sub)
    a2 = _agent(sub)
    tools_off = _run(a2, [_edit("pkg/calc.py", "    return a + b", "      return a + b\n    pass"),
                          _edit("pkg/calc.py", "def sub(a, b):", "def mul(a, b):\n    return a * b\n\n\ndef sub(a, b):")])
    assert len(tools_off) == 2
    assert tools_off[0].startswith("REVERTED:")
    assert tools_off[1].startswith("updated pkg/calc.py")


def test_missing_exports_no_false_positives_and_syntax_fix_not_reverted(tmp_path, monkeypatch):
    import sys

    p = tmp_path / "mod.py"
    # Tuple unpacking
    assert edittx.missing_exports(p, '__all__ = ["FOO", "BAR"]\nFOO, BAR = 1, 2\n') == set()

    # Conditional if / try..except ImportError imports and defs
    conditional = (
        '__all__ = ["a", "b", "c"]\n'
        "if True:\n"
        "    def a():\n"
        "        return 1\n"
        "try:\n"
        "    from json import loads as b\n"
        "except ImportError:\n"
        "    def b(s):\n"
        "        return s\n"
        "else:\n"
        "    c = 3\n"
    )
    assert edittx.missing_exports(p, conditional) == set()

    # Dynamic __all__.append(...), globals()[...], and reassigned __all__ = build_all()
    assert edittx.missing_exports(p, '__all__ = ["ghost"]\n__all__.append("dyn")\n') == set()
    assert edittx.missing_exports(p, '__all__ = ["dyn"]\nglobals()["dyn"] = 1\n') == set()
    assert edittx.missing_exports(p, '__all__ = ["ghost"]\n__all__ = build_all()\n') == set()

    # PEP 695 type alias (Python >= 3.12)
    if sys.version_info >= (3, 12):
        assert edittx.missing_exports(p, '__all__ = ["Alias"]\ntype Alias = int\n') == set()

    # EditCheck.after() does not revert a syntax fix when `old` had a SyntaxError and pre-existing missing __all__
    monkeypatch.setenv("MENTAT_EDITTX_RUFF", "0")
    old = '__all__ = ["ghost"]\ndef f(:\n    return 1\n'
    new = '__all__ = ["ghost"]\ndef f():\n    return 1\n'
    ec = edittx.EditCheck(tmp_path)
    assert ec.after(p, new, ec.before(p, old)) == ""


def test_ruff_bin_worktree_vs_plain_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(edittx.shutil, "which", lambda _name: None)
    monkeypatch.setattr(edittx.sys, "executable", str(tmp_path / "no-bin" / "python3"))

    # Worktree under .mentat/worktrees/<slug> finds <repo>/.venv/bin/ruff (3 levels up)
    repo = tmp_path / "repo"
    venv_ruff = repo / ".venv" / "bin" / "ruff"
    venv_ruff.parent.mkdir(parents=True)
    venv_ruff.write_text("#!/bin/sh\n")
    wt = repo / ".mentat" / "worktrees" / "slug-1"
    wt.mkdir(parents=True)
    assert edittx.ruff_bin(wt) == str(venv_ruff)

    # Plain non-worktree directory does NOT probe ancestor .venv/bin/ruff
    outer = tmp_path / "outer"
    outer_ruff = outer / ".venv" / "bin" / "ruff"
    outer_ruff.parent.mkdir(parents=True)
    outer_ruff.write_text("#!/bin/sh\n")
    proj = outer / "a" / "b" / "proj"
    proj.mkdir(parents=True)
    assert edittx.ruff_bin(proj) is None


def test_splice_failed_edit_turns_keep_paths_stop_refusal_and_max_gap():
    sys_msg = {"role": "system", "content": "sys"}
    task_msg = {"role": "user", "content": "task"}

    def _pair(path: str, content: str, tool: str = "replace_in_file"):
        return (
            {"role": "assistant", "content": "",
             "tool_calls": [{"function": {"name": tool, "arguments": {"path": path}}}]},
            {"role": "tool", "tool_name": tool, "content": content},
        )

    # 1. keep_paths={"foo.py"} preserves reverted edit to foo.py while splicing superseded failed edit to bar.py
    foo_fail_a, foo_fail_t = _pair("foo.py", "REVERTED: bad syntax")
    bar_fail_a, bar_fail_t = _pair("bar.py", "REVERTED: bad indent")
    bar_ok_a, bar_ok_t = _pair("bar.py", "updated bar.py")
    msgs1 = [sys_msg, task_msg, foo_fail_a, foo_fail_t, bar_fail_a, bar_fail_t, bar_ok_a, bar_ok_t]
    assert edittx.splice_failed_edit_turns(msgs1, min_idx=2, keep_paths={"foo.py"}) == 1
    assert msgs1 == [sys_msg, task_msg, foo_fail_a, foo_fail_t, bar_ok_a, bar_ok_t]

    # 2. "error: [stop] ..." permission refusals are never spliced
    stop_a, stop_t = _pair("bar.py", "error: [stop] path outside workspace")
    msgs2 = [sys_msg, task_msg, stop_a, stop_t, bar_ok_a, bar_ok_t]
    assert edittx.splice_failed_edit_turns(msgs2, min_idx=2) == 0
    assert msgs2 == [sys_msg, task_msg, stop_a, stop_t, bar_ok_a, bar_ok_t]

    # 3. max_gap=10 stops walking backward past deep intervening kept turns
    old_fail_a, old_fail_t = _pair("bar.py", "REVERTED: old attempt")
    intervening: list[dict] = []
    for i in range(6):  # 12 messages > max_gap=10
        intervening.append({"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "read_file"}}]})
        intervening.append({"role": "tool", "tool_name": "read_file", "content": f"file {i}"})
    recent_fail_a, recent_fail_t = _pair("bar.py", "REVERTED: recent attempt")
    msgs3 = [sys_msg, task_msg, old_fail_a, old_fail_t, *intervening, recent_fail_a, recent_fail_t, bar_ok_a, bar_ok_t]
    assert edittx.splice_failed_edit_turns(msgs3, min_idx=2, max_gap=10) == 1
    assert msgs3 == [sys_msg, task_msg, old_fail_a, old_fail_t, *intervening, bar_ok_a, bar_ok_t]
