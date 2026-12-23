"""loc_eval.py scores pre-Turn-1 localisers against a PR task's scope (bench/selfhost/loc_eval.py)."""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "selfhost"))

import loc_eval  # noqa: E402

GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@local"]


def test_parse_listed_reads_file_and_symbol_lines():
    block = ("- src/mentat/agent.py (120 lines) [nearest test: tests/test_agent.py]\n"
             "    L10: def run():\n"
             "- symbol `MAX_EMPTY`:\n"
             "    src/mentat/toolfmt.py:L4: MAX_EMPTY = 2\n"
             "    src/mentat/agent.py:L9: MAX_EMPTY = 2\n"
             "- related test files: tests/test_agent.py")
    assert loc_eval.parse_listed(block) == ["src/mentat/agent.py", "src/mentat/toolfmt.py"]


def test_targets_drop_tests_unless_a_pr_only_touched_tests():
    assert loc_eval.targets({"scope": ["src/a.py", "tests/test_a.py"]}) == ["src/a.py"]
    assert loc_eval.targets({"scope": ["tests/test_a.py"]}) == ["tests/test_a.py"]


def test_score_recall_hit_full_and_precision():
    s = loc_eval.score(["src/b.py", "src/a.py", "src/x.py"], ["src/a.py", "src/b.py"])
    assert s["recall"] == 1.0 and s["full"] and s["hit1"]
    assert s["prec"] == round(2 / 3, 3)
    miss = loc_eval.score([], ["src/a.py"])
    assert miss["recall"] == 0.0 and not miss["hit1"] and not miss["full"]


def test_evaluate_checks_out_each_task_base(tmp_path: Path):
    repo = tmp_path / "repo"
    (repo / "src" / "pkg").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "src" / "pkg" / "alpha.py").write_text("def compute_total():\n    return 1\n")
    subprocess.run([*GIT, "add", "-A"], cwd=repo, check=True)
    subprocess.run([*GIT, "commit", "-qm", "one"], cwd=repo, check=True)
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True,
                          check=True).stdout.strip()
    (repo / "src" / "pkg" / "beta.py").write_text("x = 1\n")   # added after base: must not be listed
    subprocess.run([*GIT, "add", "-A"], cwd=repo, check=True)
    subprocess.run([*GIT, "commit", "-qm", "two"], cwd=repo, check=True)
    task = {"id": "t1", "base": base, "scope": ["src/pkg/alpha.py"], "heldout": False,
            "prompt": "compute_total in src/pkg/alpha.py returns 1; make it return 2. Also see src/pkg/beta.py."}
    rows = loc_eval.evaluate([task], repo, modes=("named", "locate"), work=tmp_path)
    m = rows[0]["modes"]
    assert m["named"]["listed"] == ["src/pkg/alpha.py"]
    assert m["locate"]["recall"] == 1.0 and m["locate"]["hit1"]
    out = loc_eval.table(rows, ("named", "locate"))
    assert "dev" in out and "heldout" not in out


def test_score_mrr_is_reciprocal_rank_of_first_target():
    assert loc_eval.score(["src/x.py", "src/a.py"], ["src/a.py"])["mrr"] == 0.5
    assert loc_eval.score(["src/x.py"], ["src/a.py"])["mrr"] == 0.0


def test_replay_classifies_edited_files_against_scope(tmp_path: Path):
    import json
    tasks = [{"id": "t1", "scope": ["src/a.py", "src/b.py", "tests/test_a.py"]}, {"id": "t2", "scope": ["src/c.py"]}]
    res = {"results": [
        {"id": "t1", "category": "pass", "changed": ["src/a.py", "src/b.py", "tests/test_a.py"]},
        {"id": "t2", "category": "wrong_fix", "changed": ["src/z.py"]},
        {"id": "unknown", "category": "pass", "changed": []}]}
    (tmp_path / "s1").mkdir()
    (tmp_path / "s1" / "summary.json").write_text(json.dumps(res))
    rows = loc_eval.replay([tmp_path / "s1" / "summary.json"], tasks)
    assert [(r["id"], r["loc"], r["extra"]) for r in rows] == [("t1", "located", []), ("t2", "missed", ["src/z.py"])]
    out = loc_eval.replay_table(rows)
    assert "t1" in out and "t2" in out
