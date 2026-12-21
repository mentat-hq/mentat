"""Unit tests for Workspace.replace_in_file re-indentation and bench/selfhost/run.py category()."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from mentat import edittx
from mentat.workspace import Workspace
from test_agent import FakeUI


def _ws(tmp_path: Path, initial: str, *, with_edittx: bool = False) -> tuple[Workspace, Path]:
    p = tmp_path / "mod.py"
    p.write_text(initial)
    ws = Workspace(tmp_path, FakeUI(approve_edits=True), branch_guard=False)
    if with_edittx:
        ws.edit_check = edittx.EditCheck(tmp_path)
    return ws, p


def _load_selfhost_run():
    run_path = Path(__file__).resolve().parent.parent / "bench" / "selfhost" / "run.py"
    spec = importlib.util.spec_from_file_location("bench_selfhost_run", run_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- replace_in_file re-indentation

def test_reindent_positive_shift_with_blank_line_and_edittx(tmp_path: Path) -> None:
    initial = "def fn(cond, bar, baz, qux):\n    if cond:\n        bar()\n"
    ws, p = _ws(tmp_path, initial, with_edittx=True)

    res = ws.replace_in_file(
        "mod.py",
        "if cond:\n    bar()",
        "if cond:\n    baz()\n\n    qux()",
    )

    assert not res.startswith("error:")
    assert not res.startswith("REVERTED:")
    out = p.read_text()
    assert out == "def fn(cond, bar, baz, qux):\n    if cond:\n        baz()\n\n        qux()\n"
    assert "\n    \n" not in out
    compile(out, str(p), "exec")
    assert ws.edit_reverts == []


def test_reindent_negative_shift_dedent(tmp_path: Path) -> None:
    initial = "def fn():\n    x = 1\n    return x\n"
    ws, p = _ws(tmp_path, initial)

    ws.replace_in_file(
        "mod.py",
        "        x = 1\n        return x",
        "        x = 2\n        return x",
    )

    assert p.read_text() == "def fn():\n    x = 2\n    return x\n"


def test_reindent_new_already_at_matched_indent_not_double_indented(tmp_path: Path) -> None:
    initial = "def fn(cond, bar, baz):\n    if cond:\n        bar()\n"
    ws, p = _ws(tmp_path, initial)

    ws.replace_in_file(
        "mod.py",
        "if cond:\n    bar()",
        "    if cond:\n        baz()",
    )

    assert p.read_text() == "def fn(cond, bar, baz):\n    if cond:\n        baz()\n"


def test_reindent_new_at_zero_when_old_overindented_stays_intact(tmp_path: Path) -> None:
    initial = "def foo():\n    return 1\n"
    ws, p = _ws(tmp_path, initial)

    ws.replace_in_file(
        "mod.py",
        "    def foo():\n        return 1",
        "def foo():\n    return 2",
    )

    assert p.read_text() == "def foo():\n    return 2\n"


def test_reindent_only_first_line_missed_indent(tmp_path: Path) -> None:
    initial = "def fn(cond):\n    if cond:\n        a = 1\n        return a\n"
    old = "if cond: \n        a = 1\n        return a"
    assert old not in initial
    ws, p = _ws(tmp_path, initial)

    ws.replace_in_file(
        "mod.py",
        old,
        "if cond:\n        a = 2\n        return a",
    )

    assert p.read_text() == "def fn(cond):\n    if cond:\n        a = 2\n        return a\n"


def test_reindent_line0_slip_new_clean_block_header_and_body(tmp_path: Path) -> None:
    initial = "def fn(cond):\n    if cond:\n        a = 1\n"
    old = "if cond: \n        a = 1"
    assert old not in initial
    ws, p = _ws(tmp_path, initial)

    ws.replace_in_file("mod.py", old, "if cond:\n    a = 2")

    assert p.read_text() == "def fn(cond):\n    if cond:\n        a = 2\n"


def test_reindent_line0_slip_new_clean_sibling_statements(tmp_path: Path) -> None:
    initial = "def fn():\n    a = 1\n    b = 2\n"
    old = "a = 1 \n    b = 2"
    assert old not in initial
    ws, p = _ws(tmp_path, initial)

    ws.replace_in_file("mod.py", old, "a = 10\nb = 20")

    assert p.read_text() == "def fn():\n    a = 10\n    b = 20\n"


def test_reindent_overindented_old_when_new_at_col0_preserves_relative_indent(tmp_path: Path) -> None:
    initial = "def fn(cond):\n    if cond:\n        return 1\n"
    ws, p = _ws(tmp_path, initial)

    ws.replace_in_file(
        "mod.py",
        "        if cond:\n            return 1",
        "if cond:\n    return 2",
    )

    assert p.read_text() == "def fn(cond):\n    if cond:\n        return 2\n"


def test_reindent_empty_new_deletes_without_stray_newline(tmp_path: Path) -> None:
    initial = "def fn():\n    x = 1\n    y = 2\n    return y\n"
    old = "x = 1 "
    assert old not in initial
    ws, p = _ws(tmp_path, initial)

    ws.replace_in_file("mod.py", old, "")

    assert p.read_text() == "def fn():\n    y = 2\n    return y\n"


def test_reindent_tabs_preserved_when_old_and_new_use_spaces(tmp_path: Path) -> None:
    initial = "def fn():\n\tx = 1\n\treturn x\n"
    ws, p = _ws(tmp_path, initial)

    ws.replace_in_file(
        "mod.py",
        "    x = 1\n    return x",
        "    x = 2\n    return x",
    )

    assert p.read_text() == "def fn():\n\tx = 2\n\treturn x\n"


def test_reindent_single_line_old_to_multiline_new(tmp_path: Path) -> None:
    initial = "def fn():\n    x = 1\n    return x\n"
    ws, p = _ws(tmp_path, initial)

    ws.replace_in_file(
        "mod.py",
        "x = 1 ",
        "x = 1\ny = 2",
    )

    assert p.read_text() == "def fn():\n    x = 1\n    y = 2\n    return x\n"


def test_reindent_same_first_line_indent_preserves_new(tmp_path: Path) -> None:
    initial = "def foo():\n    return 1\n"
    ws, p = _ws(tmp_path, initial)

    ws.replace_in_file(
        "mod.py",
        "def foo():\n  return 1",
        "def foo():\n    return 2",
    )

    assert p.read_text() == "def foo():\n    return 2\n"


# ---------------------------------------------------------------- bench/selfhost/run.py category()

def _result(**overrides) -> dict:
    base = {
        "pass": False,
        "end": "done",
        "changed": False,
        "asks": 0,
        "stalls": 0,
        "traces": [],
        "final": "",
        "steered_at_s": 100.0,
        "done_at_s": 110.0,
    }
    base.update(overrides)
    return base


def test_category_loop_stop_via_worker_trace_within_30s_of_steer() -> None:
    mod = _load_selfhost_run()
    r = _result(
        traces=[{"role": "worker", "end": "loop_stop"}, {"role": "conductor", "end": "done"}],
        steered_at_s=100.0,
        done_at_s=115.0,
    )
    assert mod.category(r) == "loop_stop"


@pytest.mark.parametrize(
    ("final", "expected"),
    [
        ("Stopped: repeated identical reads", "loop_stop"),
        ("Stopped: mentat ran 15 searches without editing", "search_stop"),
        ("Stopped after 200 steps without finishing", "max_turns"),
    ],
)
def test_category_stop_via_final_text_within_30s_of_steer(final: str, expected: str) -> None:
    mod = _load_selfhost_run()
    r = _result(traces=[], final=final, steered_at_s=100.0, done_at_s=112.0)
    assert mod.category(r) == expected


def test_category_genuine_steer_ends_run() -> None:
    mod = _load_selfhost_run()
    r = _result(
        traces=[{"role": "worker", "end": "done"}],
        final="I am reading checks.py",
        steered_at_s=100.0,
        done_at_s=120.0,
    )
    assert mod.category(r) == "steer_ends_run"


def test_category_orchestrator_restart_latest_worker_trace_wins() -> None:
    mod = _load_selfhost_run()
    r = _result(
        traces=[{"role": "worker", "end": "loop_stop"}, {"role": "worker", "end": "done"}],
        steered_at_s=100.0,
        done_at_s=125.0,
    )
    assert mod.category(r) == "steer_ends_run"


@pytest.mark.parametrize(("asks", "expected"), [(1, "asked_user"), (0, "no_change")])
def test_category_no_stop_after_30s_of_steer(asks: int, expected: str) -> None:
    mod = _load_selfhost_run()
    r = _result(asks=asks, steered_at_s=100.0, done_at_s=130.0)
    assert mod.category(r) == expected


def test_category_worker_trace_wins_over_final_stop_note() -> None:
    mod = _load_selfhost_run()
    r = _result(
        traces=[{"role": "worker", "end": "done"}],
        final="Stopped: earlier worker note",
        steered_at_s=100.0,
        done_at_s=115.0,
    )
    assert mod.category(r) == "steer_ends_run"


def test_category_reviewer_trace_ignored() -> None:
    mod = _load_selfhost_run()
    r = _result(
        traces=[{"role": "worker", "end": "loop_stop"}, {"role": "review", "end": "done"}],
        steered_at_s=100.0,
        done_at_s=115.0,
    )
    assert mod.category(r) == "loop_stop"
