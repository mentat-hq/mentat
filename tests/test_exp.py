"""Tests for the local ML-style experiment tracker (scripts/exp.py)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_exp():
    spec = importlib.util.spec_from_file_location("exp_mod", ROOT / "scripts" / "exp.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_cell(folder: Path, results: list[dict], **meta) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    payload = {"agent": "mentat", "model": "gemma4:12b", "commit": "abc1234", "finished": "2026-12-20 11:00:00",
               **meta, "results": results}
    (folder / "summary.json").write_text(json.dumps(payload))


def test_sync_list_compare_and_html(tmp_path: Path):
    exp = _load_exp()
    rdir = tmp_path / "results"
    reg = tmp_path / "experiments.jsonl"

    # Multi-cell Vast run (before vs after)
    run_dir = rdir / "ab-vast-high"
    run_dir.mkdir(parents=True)
    (run_dir / "vast.json").write_text(json.dumps({"tier": "high", "plan": "p1", "cost": 1.0,
                                                   "offer": {"gpu_name": "RTX 5090"}}))
    _write_cell(run_dir / "before-s42", [
        {"id": "dots-amber", "pass": True, "pass_on_disk": True, "wall_s": 100, "tool_calls": 10, "end": "done"},
        {"id": "pr146", "pass": False, "pass_on_disk": False, "wall_s": 400, "tool_calls": 40, "end": "timeout"},
    ], commit="b4d4f23")
    _write_cell(run_dir / "after-s42", [
        {"id": "dots-amber", "pass": True, "pass_on_disk": True, "wall_s": 80, "tool_calls": 8, "end": "done"},
        {"id": "pr146", "pass": True, "pass_on_disk": True, "wall_s": 120, "tool_calls": 14, "end": "done"},
    ], commit="06002c2", switches={"SLIM_TOOLS": True})

    rows = exp.sync_registry(rdir, reg)
    assert len(rows) == 2
    assert reg.is_file() and len(reg.read_text().splitlines()) == 2
    # Idempotent re-sync
    assert len(exp.sync_registry(rdir, reg)) == 2
    by_id = {r["exp_id"]: r for r in rows}
    # Cost pro-rated by wall_s: before=500s, after=200s -> 5/7 and 2/7 of $1.00
    assert by_id["ab-vast-high/before-s42"]["cost_usd"] == 0.714
    assert by_id["ab-vast-high/after-s42"]["cost_usd"] == 0.286
    assert by_id["ab-vast-high/after-s42"]["pass_rate"] == 100.0
    assert by_id["ab-vast-high/after-s42"]["switches"] == ["SLIM_TOOLS"]
    assert isinstance(by_id["ab-vast-high/after-s42"]["tasks"], list)

    tbl = exp.render_list(rows, sort_by="pass")
    assert "ab-vast-high/after-s42" in tbl and "2/2 (100.0%)" in tbl

    cmp_txt = exp.render_compare(rows, "before-", "after-")
    assert "WIN (+1)" in cmp_txt and "Net task flips (B - A): +1" in cmp_txt

    html_doc = exp.render_html(rows)
    assert "ab-vast-high/after-s42" in html_doc and "SLIM_TOOLS" in html_doc


def test_switches_parsing_laptop_suite_and_unequal_compare(tmp_path: Path):
    exp = _load_exp()
    rdir = tmp_path / "results"
    reg = tmp_path / "experiments.jsonl"

    _write_cell(
        rdir / "local-a",
        [
            {"id": "t1", "pass": True, "wall_s": 50, "tool_calls": 5, "end": "done"},
            {"id": "t2", "pass": True, "wall_s": 50, "tool_calls": 5, "end": "done"},
        ],
        commit="",
        harness="deadbeef1234",
        fits_8gb_mb=6200,
        switches={
            "MENTAT_WORKING_MEMORY": "0",
            "MENTAT_EMPTY_DONE": "shadow",
            "MENTAT_SLIM_TOOLS": "1",
            "MENTAT_CONDUCTOR_MODEL": "qwen3.5:4b",
        },
    )
    # B has 2 runs of t1 (1/2 = 50% vs A's 1/1 = 100%) and lacks t2
    _write_cell(rdir / "local-b1", [{"id": "t1", "pass": True, "wall_s": 40, "tool_calls": 4, "end": "done"}])
    _write_cell(rdir / "local-b2", [{"id": "t1", "pass": False, "wall_s": 40, "tool_calls": 4, "end": "fail"}])

    rows = exp.sync_registry(rdir, reg)
    by_id = {r["exp_id"]: r for r in rows}
    assert by_id["local-a"]["switches"] == ["SLIM_TOOLS"]
    assert by_id["local-a"]["commit"] == "deadbeef1234"
    assert by_id["local-a"]["suite"] == "laptop"

    cmp_txt = exp.render_compare(rows, "local-a", "local-b")
    assert "unpaired: A-only=1, B-only=0" in cmp_txt
    assert "LOSS (-50pp)" in cmp_txt
    assert "t2" not in cmp_txt
