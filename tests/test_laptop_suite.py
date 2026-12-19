"""The laptop suite's graders pass their reference answers and fail a refusal (bench/selfhost/laptop_suite.py)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "selfhost"))

import laptop_suite  # noqa: E402


def test_every_grader_passes_its_reference_and_fails_a_refusal():
    assert laptop_suite.selftest() == 0


def test_wrong_numbers_fail():
    task = next(t for t in laptop_suite.TASKS if t["id"] == "semi-sql-yield")
    wrong = laptop_suite.REF["semi-sql-yield"].replace("'2026-02-28'", "'2026-03-31'")
    ok, why = laptop_suite.grade(task, wrong)
    assert not ok and "yield_pct" in why


def test_hard_coded_password_fails_a_fetch():
    task = next(t for t in laptop_suite.TASKS if t["id"] == "fetch-mssql")
    leaky = laptop_suite.REF["fetch-mssql"].replace("pyodbc.connect(cs)", "pyodbc.connect(cs, password='hunter2')")
    ok, why = laptop_suite.grade(task, leaky)
    assert not ok and "hard-coded password" in why


def test_run_writes_a_summary_with_speed_and_memory(tmp_path, monkeypatch):
    by_prompt = {t["prompt"]: laptop_suite.REF[t["id"]] for t in laptop_suite.TASKS}

    def fake_ask(model, prompt, options, timeout):
        assert options["num_gpu"] == 0 and options["num_thread"] == 4  # a laptop: no GPU, 4 threads
        return {"message": {"content": by_prompt[prompt]}, "prompt_eval_count": 100, "prompt_eval_duration": 2e9,
                "eval_count": 50, "eval_duration": 5e9}

    monkeypatch.setattr(laptop_suite, "ask", fake_ask)
    assert laptop_suite.main(["--out", str(tmp_path), "--only", "q-cpk,fetch-oracle"]) == 0
    md = (tmp_path / "summary.md").read_text()
    assert "**2/2 passed**" in md and "| 50.0 | 10.0 |" in md and "Ollama peak memory" in md
