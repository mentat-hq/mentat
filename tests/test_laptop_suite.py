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
    made = []

    class FakeServer:
        def __init__(self, model, ctx, threads, gpu):
            assert not gpu and threads == 4  # a laptop: no GPU, 4 threads
            self.proc, self.load_s, self.keep_log = type("P", (), {"pid": 1})(), 3.0, None
            self.cmd = ["llama-server", "-m", "m.gguf", "-c", "8192"]
            made.append(model)

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def ask(self, prompt, timeout):
            return {"choices": [{"message": {"content": by_prompt[prompt]}}],
                    "timings": {"prompt_n": 100, "prompt_ms": 2000, "predicted_n": 50, "predicted_ms": 5000}}

    monkeypatch.setattr(laptop_suite, "Server", FakeServer)
    assert laptop_suite.main(["--out", str(tmp_path), "--only", "q-cpk,fetch-oracle"]) == 0
    md = (tmp_path / "summary.md").read_text()
    assert made == ["qwen3.5:4b"]
    assert "**2/2 passed**" in md and "| 50.0 | 10.0 |" in md and "Server peak memory" in md


def test_server_is_locked_down_like_mentats_own(tmp_path, monkeypatch):
    """Its own llama-server: this machine only, a key, no web page, no downloads, CPU only by default."""
    import types
    eng = types.SimpleNamespace(binary=lambda: "/bin/llama-server", files=lambda m: {"model": tmp_path / "m.gguf"},
                                CACHE_MB=2048, CACHE_MB_CPU=512)
    monkeypatch.setitem(sys.modules, "mentat.engine", eng)
    monkeypatch.setattr(sys.modules["mentat"], "engine", eng, raising=False)
    srv = laptop_suite.Server("qwen3.5:4b", 8192, 4, gpu=False)
    try:
        c = srv.cmd
        assert c[c.index("--host") + 1] == "127.0.0.1" and "--api-key-file" in c and "--no-ui" in c and "--offline" in c
        assert c[c.index("-ngl") + 1] == "0" and c[c.index("-t") + 1] == "4" and srv.api.startswith("http://127.0.0.1:")
        assert c[c.index("--cors-origins") + 1] == "localhost"
        assert c[c.index("--cache-ram") + 1] == "512" and c[c.index("--ctx-checkpoints") + 1] == "8"  # mentat's CPU preset
        assert not any(f in c for f in ("--tools", "--agent", "--props", "--media-path"))
    finally:
        srv.__exit__()
