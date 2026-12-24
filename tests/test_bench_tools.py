"""Bench tooling: PR-to-task (from_prs.py) and rules from the gap (gap_rules.py)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bench" / "selfhost"))

import from_prs  # noqa: E402
import gap_rules  # noqa: E402

_JUNIT = """<?xml version="1.0"?><testsuites><testsuite>
<testcase classname="tests.test_a" name="test_ok"/>
<testcase classname="tests.test_a" name="test_bad[x y]"><failure message="no"/></testcase>
<testcase classname="tests.test_a.TestK" name="test_m"><skipped/></testcase>
<testcase classname="" name="tests.test_b"><error message="ImportError"/></testcase>
</testsuite></testsuites>"""


def test_junit_ids(tmp_path: Path):
    p = tmp_path / "j.xml"
    p.write_text(_JUNIT)
    assert from_prs.junit(p) == {"tests/test_a.py::test_ok": "pass", "tests/test_a.py::test_bad[x y]": "fail",
                                 "tests/test_a.py::TestK::test_m": "skip", "tests/test_b.py": "broken"}


def test_split_files_keeps_uicheck_out_of_scope():
    files = ["vscode-extension/media/panel.css", "scripts/uicheck/recipes/wide-chat.json", "scripts/uicheck/run.mjs",
             "scripts/mockups/approved.json", "tests/test_panel.py", "docs/mockups.md", "gone.py"]
    present = set(files) - {"gone.py"}
    tests, recipes, infra, scope = from_prs.split_files(files, present, ui=True)
    assert tests == ["tests/test_panel.py"]
    assert recipes == ["scripts/uicheck/recipes/wide-chat.json"]
    assert infra == ["scripts/uicheck/run.mjs"]
    assert scope == ["vscode-extension/media/panel.css"]
    # without --ui a recipe is neither a check nor scope
    assert from_prs.split_files(files, present, ui=False)[1:3] == ([], [])


def test_ui_tasks_are_skipped_without_chromium(monkeypatch):
    import run
    monkeypatch.setenv("MENTAT_UICHECK_CHROME", "/nonexistent/chrome")
    monkeypatch.setattr(run.Path, "exists", lambda self: str(self) == "/usr/bin/chromium")
    assert run.has_chromium()
    monkeypatch.setattr(run.Path, "exists", lambda self: False)
    assert not run.has_chromium()


def test_reviewed_pr_tasks_are_complete():
    from tasks import ALL_TASKS, HINGE, PR_TASKS
    for t in PR_TASKS:
        assert t["base"] and t["reference_commit"] and t["check"] and t["hidden_tests"] and t["scope"], t["id"]
        assert t["prompt"] != t.get("draft_prompt"), f"{t['id']}: reviewed but prompt not rewritten"
    by_id = {t["id"]: t for t in ALL_TASKS}
    assert len(HINGE) == 10
    for tid in HINGE:
        assert tid in by_id and not by_id[tid].get("heldout"), f"bad HINGE task: {tid}"


def test_rules_stay_in_budget(tmp_path: Path, monkeypatch):
    f = tmp_path / "rules.md"
    f.write_text("# Rules\n\n1. Do only what was asked.\n")
    monkeypatch.setattr(gap_rules, "RULES", f)
    monkeypatch.setattr(gap_rules, "BUDGET", 120)
    added, over = gap_rules.append_rules([("Run the failing test first.", "bench a"),
                                          ("do only what was asked.", "bench b"),
                                          ("x" * 80, "bench c")])
    assert added == ["2. Run the failing test first. [bench a]"]
    assert over == ["x" * 80]
    assert len(f.read_text()) <= 120


def test_review_eval_repeat_reviews_every_case_each_time(tmp_path, monkeypatch, capsys):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bench" / "selfhost"))
    import review_eval
    (tmp_path / "cases.json").write_text(json.dumps([
        {"id": "a:reference", "label": "good", "request": "r", "diff": "d", "code": ""},
        {"id": "a:swap", "label": "bad", "request": "r", "diff": "d", "code": ""}]))
    asked = []
    monkeypatch.setattr(review_eval, "_warm", lambda m: None)
    monkeypatch.setattr(review_eval.llm, "loaded", lambda m: True)
    monkeypatch.setattr(review_eval.reviewer, "ask", lambda m, *a, **k: asked.append(m) or "PASS")
    assert review_eval.run(tmp_path, ["m:1", "m:2"], repeat=3) == 0
    assert asked == ["m:1"] * 6 + ["m:2"] * 6
    assert sorted(p.name for p in tmp_path.glob("m_1*.json")) == ["m_1.r1.json", "m_1.r2.json", "m_1.r3.json"]
    out = capsys.readouterr().out
    assert "| m:1 | 0, 0, 0 of 1 | 0, 0, 0 of 1 |" in out and (tmp_path / "summary.md").read_text().count("m:2") == 3


def test_review_eval_fixup_counts_harm_and_repairs(tmp_path, monkeypatch, capsys):
    import review_eval
    from mentat import reviewer
    task = review_eval.TASKS[0]["id"]
    case = {"task": task, "request": "do it", "diff": "d", "code": "", "edits": [["a.py", "x", "y"]]}
    (tmp_path / "cases.json").write_text(json.dumps([
        {**case, "id": f"{task}:reference", "label": "good"}, {**case, "id": f"{task}:swap", "label": "bad"},
        {**case, "id": f"{task}:drop-last", "label": "bad"}]))
    (tmp_path / "m_1.r1.json").write_text(json.dumps([
        {"id": f"{task}:reference", "passed": False, "problems": ["a.py: wrong name"]},   # false alarm
        {"id": f"{task}:swap", "passed": False, "problems": ["a.py: typo"]},              # caught
        {"id": f"{task}:drop-last", "passed": True, "problems": []}]))                    # missed: no fix-up run
    briefs = []
    monkeypatch.setattr(review_eval, "prepare", lambda t, repo, tmp: (tmp, "rev"))
    monkeypatch.setattr(review_eval, "replace", lambda clone, edits: None)
    monkeypatch.setattr(review_eval, "run_mentat", lambda t, *a, **k: briefs.append(t["prompt"]) or
                        {"wall_s": 60.0, "end": "done", "tool_calls": 2, "final": "ok"})
    monkeypatch.setattr(review_eval, "check", lambda t, clone, rev: (True, True, ""))
    assert review_eval.fixup(tmp_path, ["m:1"]) == 0
    assert len(briefs) == 2 and all("do it" in b and reviewer.note("m:1", ["x"]).split("\n")[-1] in b for b in briefs)
    assert "| m:1 | 0/1 flagged | 1/1 caught | +1 | 2.0 |" in capsys.readouterr().out
    assert len(json.loads((tmp_path / "m_1.fixup.json").read_text())) == 2


def test_review_note_tells_the_worker_to_check_before_acting():
    from mentat import reviewer
    n = reviewer.note("qwen3:4b", ["a.py: wrong"])
    assert "- a.py: wrong" in n and "Check each point against the code or the tests before" in n
    assert "Fix only what you confirmed" in n


def test_prepare_strips_origin_and_future_refs(tmp_path: Path):
    import subprocess

    import run as bench_run

    src = tmp_path / "src"
    src.mkdir()

    def git(*args: str, cwd: Path = src, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=check)

    git("init", "-b", "main")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "T")
    (src / "a.py").write_text("old\n")
    git("add", "a.py")
    git("commit", "-m", "base")
    sha_a = git("rev-parse", "HEAD").stdout.strip()

    (src / "a.py").write_text("fixed\n")
    git("commit", "-am", "future fix")
    git("tag", "v1")
    sha_b = git("rev-parse", "HEAD").stdout.strip()

    clone, rev = bench_run.prepare({"id": "t1", "base": sha_a, "scope": ["a.py"]}, src, tmp_path / "work")
    assert rev == sha_a
    assert git("remote", cwd=clone).stdout.strip() == ""
    refs = git("for-each-ref", "--format=%(refname)", cwd=clone).stdout.splitlines()
    assert refs == ["refs/heads/bench/t1"]
    for bad_ref in ("origin/main", "main", "v1"):
        assert git("rev-parse", "--verify", bad_ref, cwd=clone, check=False).returncode != 0
    assert git("fetch", "origin", cwd=clone, check=False).returncode != 0
    git("fetch", cwd=clone, check=False)
    assert git("for-each-ref", "--format=%(refname)", cwd=clone).stdout.splitlines() == ["refs/heads/bench/t1"]
    assert sha_b[:7] not in git("reflog", cwd=clone).stdout
    git("checkout", "-q", sha_b, "--", "a.py", cwd=clone)
    assert (clone / "a.py").read_text() == "fixed\n"


def test_regression_ignores_reference_only_tests(tmp_path: Path, monkeypatch):
    """#648: hidden reference test files are in place for the task check only, not for REGRESSION."""
    import run as bench_run

    clone = tmp_path / "c"
    (clone / "tests").mkdir(parents=True)
    (clone / "tests/test_old.py").write_text("agent version\n")
    seen: list[tuple[str, str, bool]] = []

    def fake_sh(cmd: str, cwd: Path, **k):
        seen.append((cmd, (cwd / "tests/test_old.py").read_text(), (cwd / "tests/test_new.py").exists()))
        return 0, ""

    monkeypatch.setattr(bench_run, "sh", fake_sh)
    monkeypatch.setattr(bench_run, "REGRESSION", ["regression"])
    task = {"check": ["taskcheck"], "hidden": {"tests/test_old.py": "reference\n",
                                                "tests/test_new.py": lambda: "reference only\n"}}
    ok, reg, _ = bench_run.check(task, clone, "rev")
    assert ok and reg
    assert seen == [("taskcheck", "reference\n", True), ("regression", "agent version\n", False)]


def test_regression_leaves_rewritten_task_tests_to_the_task_check(tmp_path: Path, monkeypatch):
    """#699: a fail_to_pass test the PR rewrote keeps its old body in the agent's tree; REGRESSION must skip it."""
    import run as bench_run

    seen: list[str] = []
    monkeypatch.setattr(bench_run, "sh", lambda cmd, cwd, **k: (seen.append(cmd), (0, ""))[1])
    monkeypatch.setattr(bench_run, "REGRESSION", ['uv run pytest -k "not x"', "node --check e.js"])
    task = {"check": ["taskcheck"], "fail_to_pass": ["tests/test_plan.py::test_reject", "tests/test_a.py::test_b[1]"]}
    assert bench_run.check(task, tmp_path, "rev")[:2] == (True, True)
    assert seen == ["taskcheck", "uv run pytest -k \"not x\" --deselect tests/test_plan.py::test_reject "
                    "--deselect 'tests/test_a.py::test_b[1]'", "node --check e.js"]


def test_rewritten_tests_lists_changed_and_dropped_tests_only():
    import run as bench_run

    base = ("def helper():\n    return 1\n\n\ndef test_same():\n    assert helper()\n\n\n"
            "def test_changed():\n    assert helper() == 1\n\n\ndef test_dropped():\n    pass\n\n\n"
            "class TestBox:\n    def test_m(self):\n        assert 1\n")
    hidden = ("def helper():\n    return 2\n\n\ndef test_same():\n    assert helper()\n\n\n"
              "def test_changed():\n    assert helper() == 2\n\n\ndef test_new():\n    pass\n\n\n"
              "class TestBox:\n    def test_m(self):\n        assert 2\n")
    assert bench_run.rewritten_tests(base, hidden) == ["test_changed", "test_dropped", "TestBox::test_m"]
    assert bench_run.rewritten_tests("def test_x(:\n", hidden) == []


def test_main_survives_deleted_clone(tmp_path: Path, monkeypatch):
    import shutil
    import sys

    import run as bench_run

    assert bench_run.changed_files(tmp_path / "missing", "HEAD") == []

    tasks = [
        {"id": "t1", "kind": "bug", "scope": ["a.py"]},
        {"id": "t2", "kind": "bug", "scope": ["a.py"]},
    ]
    monkeypatch.setattr(bench_run, "ALL_TASKS", tasks)
    monkeypatch.setattr(bench_run, "TASKS", tasks)

    def fake_prepare(task, src, work):
        clone = work / task["id"]
        (clone / ".git").mkdir(parents=True)
        return clone, "HEAD"

    def fake_run_mentat(task, clone, *args, **kwargs):
        if task["id"] == "t1":
            shutil.rmtree(clone)
        return {"end": "done", "wall_s": 1.0, "tool_calls": 1, "invalid_tool_calls": 0, "stalls": 0, "asks": 0}

    monkeypatch.setattr(bench_run.engine_facts, "facts", lambda *a: {"name": "llamacpp"})
    monkeypatch.setattr(bench_run, "prepare", fake_prepare)
    monkeypatch.setattr(bench_run, "run_mentat", fake_run_mentat)
    monkeypatch.setattr(bench_run, "changed_files", lambda clone, rev: ["a.py"])
    monkeypatch.setattr(bench_run, "check", lambda task, clone, rev: (True, True, "ok\n"))
    monkeypatch.setattr("subprocess.run", lambda *a, **k: type("R", (), {"stdout": "", "returncode": 0})())

    out_dir = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["run.py", "--out", str(out_dir)])
    assert bench_run.main() == 0

    summary = json.loads((out_dir / "summary.json").read_text())
    by_id = {r["id"]: r for r in summary["results"]}
    assert list(by_id) == ["t1", "t2"]
    assert by_id["t1"]["pass"] is False
    assert by_id["t1"]["changed"] == []
    assert "clone missing or corrupted" in (out_dir / "t1" / "check.log").read_text()
    assert by_id["t2"]["pass"] is True
    assert by_id["t2"]["changed"] == ["a.py"]


def test_switch_flag_sets_the_default_on_slim_tools(tmp_path: Path, monkeypatch):
    import run as bench_run

    monkeypatch.setattr(bench_run, "TASKS", [])
    monkeypatch.setattr(bench_run.engine_facts, "facts", lambda *a: {"name": "llamacpp"})

    def slim(name: str, *argv: str) -> str:
        monkeypatch.setattr(sys, "argv", ["run.py", "--out", str(tmp_path / name), *argv])
        assert bench_run.main() == 0
        return json.loads((tmp_path / name / "summary.json").read_text())["switches"]["MENTAT_SLIM_TOOLS"]

    monkeypatch.setattr("mentat.switches.NAMES", ["SOME_SWITCH"])
    monkeypatch.delenv("MENTAT_SLIM_TOOLS", raising=False)
    assert slim("default") == "1"
    assert slim("off", "--switch", "NO_SLIM_TOOLS,SOME_SWITCH") == "0"
    monkeypatch.setenv("MENTAT_SLIM_TOOLS", "0")
    assert slim("env") == "0" and slim("named", "--switch", "SLIM_TOOLS") == "1"
    with pytest.raises(SystemExit):
        slim("both", "--switch", "SLIM_TOOLS,NO_SLIM_TOOLS")


def test_pr_task_splits():
    tasks = json.loads(from_prs.OUT.read_text())
    m1 = {f"pr{n}" for n in (201, 204, 206, 210, 230, 248, 250, 255, 257, 261, 264, 326, 332, 342, 410)}
    assert {t["split"] for t in tasks} == {"dev-pr", "blind-heldout-v2"}
    for t in tasks:
        assert bool(t.get("heldout")) == (t["split"] == "blind-heldout-v2"), t["id"]
        if t["id"] in m1:   # tuned on: never blind again. A reviewed prompt alone may stay blind (#651).
            assert t["split"] == "dev-pr", t["id"]


def test_prs_run_leaves_blind_tasks_to_heldout(tmp_path: Path, monkeypatch):
    """#651: reviewed blind tasks join PR_TASKS, so --prs must skip them; only --heldout runs them."""
    import sys

    import run as bench_run

    seen: dict[str, list[str]] = {}
    monkeypatch.setattr(bench_run.engine_facts, "facts", lambda *a: {"name": "llamacpp"})

    def fake_run(argv: list[str]) -> list[str]:
        ids: list[str] = []
        monkeypatch.setattr(bench_run, "prepare", lambda t, src, work: ids.append(t["id"]) or (_ for _ in ()).throw(
            RuntimeError("stop")))
        monkeypatch.setattr(sys, "argv", ["run.py", "--out", str(tmp_path / argv[0].strip("-")), *argv])
        try:
            bench_run.main()
        except Exception:
            pass
        return ids

    blind = {"id": "prB", "heldout": True}
    dev = {"id": "prD"}
    monkeypatch.setattr(bench_run, "PR_TASKS", [blind, dev])
    monkeypatch.setattr(bench_run, "has_chromium", lambda: True)
    seen["prs"], seen["heldout"] = fake_run(["--prs"]), fake_run(["--heldout"])
    assert "prB" not in seen["prs"] and seen["heldout"][:1] == ["prB"]


def test_extension_pr_task(monkeypatch):
    present = {"vscode-extension/extension.js", "scripts/uicheck/recipes/chat-dots.json",
               "scripts/uicheck/recipes/plan-panel.json"}
    monkeypatch.setattr(from_prs, "draft_prompt", lambda pr: ("Dots jump.", "pr title"))
    pr = {"number": 7, "title": "t", "headRefName": "agy/fix-dots"}
    t, _ = from_prs.ext_task(pr, "b", "m", ["vscode-extension/extension.js"], present)
    assert t["check"] == ["node scripts/uicheck/run.mjs scripts/uicheck/recipes/chat-dots.json --theme dark"]
    assert t["split"] == "blind-heldout-v2" and t["heldout"] and t["needs"] == ["chromium"]
    t, _ = from_prs.ext_task({**pr, "headRefName": "claude/zzz"}, "b", "m", ["vscode-extension/x.js"], present)
    assert t["check"] == from_prs.EXT_STATIC and "needs" not in t


def test_mcnemar_exact():
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import exp
    assert exp.mcnemar_p(0, 0) == 1.0
    assert abs(exp.mcnemar_p(6, 0) - 2 / 64) < 1e-12
    assert exp.mcnemar_p(3, 3) == 1.0


def test_checks_run_without_the_benchs_mentat_env(tmp_path: Path, monkeypatch):
    """Grading must not see MENTAT_SEED or switches meant for the agent: pr410's reference fix failed with the seed."""
    import run as bench_run

    monkeypatch.setenv("MENTAT_SEED", "42")
    monkeypatch.setenv("MENTAT_SOME_SWITCH", "1")
    monkeypatch.setenv("KEEP_ME", "yes")
    monkeypatch.setenv("MENTAT_UICHECK_CHROME", "/usr/bin/chromium")
    code, out = bench_run.sh("env", tmp_path, env={"MENTAT_X": "1"})
    assert code == 0
    names = {ln.split("=", 1)[0] for ln in out.splitlines()}
    assert {"KEEP_ME", "UV_OFFLINE", "MENTAT_UICHECK_CHROME", "MENTAT_X"} <= names
    assert "MENTAT_SEED" not in names and "MENTAT_SOME_SWITCH" not in names


def test_engine_series_never_mix(tmp_path: Path):
    """llama.cpp scores start a new series: --summary refuses to merge them with Ollama's (old summaries = Ollama)."""
    import engine_facts

    assert engine_facts.of({}) == "ollama" and engine_facts.of({"engine": {"name": "llamacpp"}}) == "llamacpp"
    engine_facts.check_one_series([{}, {"engine": {"name": "ollama"}}], ["a", "b"])
    with pytest.raises(SystemExit, match="different engines"):
        engine_facts.check_one_series([{}, {"engine": {"name": "llamacpp"}}], ["old", "new"])


def test_engine_facts_pin_llamacpp_build_and_model_files(tmp_path: Path, monkeypatch):
    import engine_facts
    from mentat import engine

    server = tmp_path / "llama-server"
    server.write_text("#!/bin/sh\necho 'version: 9999 (abc1234)' >&2\n")
    server.chmod(0o755)
    monkeypatch.setenv("MENTAT_LLAMA_SERVER", str(server))
    monkeypatch.setattr(engine, "MODELS", tmp_path / "models")
    (tmp_path / "models" / "gemma4-12b").mkdir(parents=True)
    (tmp_path / "models" / "gemma4-12b" / "gemma.gguf").write_bytes(b"weights")
    f = engine_facts.facts("llamacpp", "gemma4:12b", Path(__file__).resolve().parents[1])
    assert f["name"] == "llamacpp" and f["version"] == "version: 9999 (abc1234)"
    assert f["files"]["model"] == {"name": "gemma.gguf", "bytes": 7, "sha256": __import__("hashlib").sha256(b"weights").hexdigest()}
    assert (tmp_path / "models" / "gemma4-12b" / "gemma.gguf.sha256").read_text().startswith(f["files"]["model"]["sha256"])
    with pytest.raises(SystemExit, match="fetch the model"):
        engine_facts.facts("llamacpp", "qwen3.5:4b", Path(__file__).resolve().parents[1])


def test_engine_default_is_llamacpp_unless_named(monkeypatch, tmp_path):
    """A bench run that names no engine uses llama.cpp, mentat's default; MENTAT_ENGINE still picks Ollama."""
    import engine_facts

    monkeypatch.delenv("MENTAT_ENGINE", raising=False)
    assert engine_facts.default(tmp_path) == "llamacpp"
    monkeypatch.setenv("MENTAT_ENGINE", "ollama")
    assert engine_facts.default(tmp_path) == "ollama"


def test_review_eval_warms_the_worker_through_the_engine(monkeypatch):
    """No Ollama address: the warm-up starts mentat's engine if needed and sends one token through llm.chat."""
    import review_eval

    started, sent = [], []
    monkeypatch.setattr(review_eval.llamacpp, "running", lambda: False)
    monkeypatch.setattr(review_eval.engine, "start", lambda: started.append(1) or "")
    monkeypatch.setattr(review_eval.llm, "chat", lambda payload, timeout: sent.append(payload) or {})
    review_eval._warm("gemma4:12b")
    assert started == [1] and sent[0]["model"] == "gemma4:12b" and sent[0]["options"]["num_predict"] == 1


def test_summary_holds_seed_and_mentat_settings(tmp_path: Path, monkeypatch):
    """A saved run says which seed and settings made it, not only its folder name. Secrets stay out."""
    import json

    import run as bench_run

    monkeypatch.setenv("MENTAT_SEED", "43")
    monkeypatch.setenv("MENTAT_SOME_SETTING", "medium")
    monkeypatch.setenv("MENTAT_LLAMACPP_KEY_FILE", "/secret")
    monkeypatch.setattr(bench_run, "TASKS", [])
    monkeypatch.setattr(bench_run.engine_facts, "facts", lambda name, model, harness: {"name": name})
    monkeypatch.setattr(sys, "argv", ["run.py", "--model", "m:1b", "--reviewer", "off", "--out", str(tmp_path / "o")])
    assert bench_run.main() == 0
    meta = json.loads((tmp_path / "o" / "summary.json").read_text())
    assert meta["seed"] == "43"
    assert meta["commit"] == meta["harness"]  # bench/analysis/views.sql reads `commit`
    assert meta["env"]["MENTAT_SOME_SETTING"] == "medium"
    assert meta["env"]["MENTAT_ENGINE"] == meta["engine"]["name"]  # the run's own switches win over the shell
    assert "MENTAT_LLAMACPP_KEY_FILE" not in meta["env"]
