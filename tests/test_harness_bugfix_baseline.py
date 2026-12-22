"""Unit tests for Phase 1 PR 1 (harness bugfix baseline)."""

from __future__ import annotations

import shutil
import threading
from pathlib import Path

from mentat import agent as agent_mod
from mentat import checks as checks_mod
from mentat import churn, guards, memory, orchestrator
from mentat.orchestrator import Orchestrator
from mentat.workspace import Workspace


def _make_agent(tmp_path: Path) -> agent_mod.Agent:
    return agent_mod.Agent(tmp_path, "m", agent_mod.JsonUI(auto_edit=True), incognito=True)


# --- Fix 1: Agent._run_checks scopes pytest with or without git (#542, #649) ---


def test_run_checks_is_scoped_with_or_without_git(tmp_path: Path, monkeypatch):
    captured: list[bool] = []

    def fake_detect(root, changed, *, scoped=False):
        captured.append(scoped)
        return []

    monkeypatch.setattr(checks_mod, "detect", fake_detect)

    nogit_root = tmp_path / "nogit"
    nogit_root.mkdir()
    a_no_git = _make_agent(nogit_root)
    a_no_git._run_checks(["mod.py"])

    git_root = tmp_path / "withgit"
    (git_root / ".git").mkdir(parents=True)
    a_git = _make_agent(git_root)
    a_git._run_checks(["mod.py"])

    assert captured == [True, True]


# --- Fix 2: Workspace.search glob fallback without rg ---


def test_workspace_search_glob_fallback_without_rg(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _: None)
    files = {
        "root.py": "NEEDLE = 1\n",
        "cfg.json": '{"needle": "NEEDLE"}\n',
        "app.min.js": "var x='NEEDLE';\n",
        "src/top.py": "NEEDLE = 2\n",
        "src/sub/deep.py": "NEEDLE = 3\n",
        "tests/test_a.py": "NEEDLE = 4\n",
    }
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    ws = Workspace(tmp_path, agent_mod.JsonUI(auto_edit=True))

    def paths(glob: str, path: str = ".") -> set[str]:
        out = ws.search("NEEDLE", path=path, glob=glob)
        if out == "(no matches)":
            return set()
        return {line.split(":", 1)[0] for line in out.splitlines()}

    assert paths("*.py") == {"root.py", "src/top.py", "src/sub/deep.py", "tests/test_a.py"}
    assert paths("src/*.py") == {"src/top.py"}
    assert paths("src/**/*.py") == {"src/top.py", "src/sub/deep.py"}
    assert paths("**/*.py") == {"root.py", "src/top.py", "src/sub/deep.py", "tests/test_a.py"}
    assert paths("!*.min.js") == {"root.py", "cfg.json", "src/top.py", "src/sub/deep.py", "tests/test_a.py"}
    assert paths("!tests/**") == {"root.py", "cfg.json", "app.min.js", "src/top.py", "src/sub/deep.py"}
    assert paths("*.{py,json}") == {"root.py", "cfg.json", "src/top.py", "src/sub/deep.py", "tests/test_a.py"}
    assert paths("src/**/*.py", path="src") == {"src/top.py", "src/sub/deep.py"}
    assert paths("sub/*.py", path="src") == {"src/sub/deep.py"}


# --- Fix 3: orchestrator._needs_dispatch and _run fallback ---


def test_needs_dispatch_positive_and_negative_cases():
    assert orchestrator._needs_dispatch(
        "access.is_env_file has no direct tests. Add tests to tests/test_access.py covering .env variants.",
        "I can help with that.",
    )
    assert orchestrator._needs_dispatch("status?", "I'll check foo.py for you.")
    assert orchestrator._needs_dispatch("status?", "Let me fix that right away.")
    assert orchestrator._needs_dispatch("Can you add tests for is_env_file?", "Sure.")

    assert not orchestrator._needs_dispatch("What is 2+2?", "4.")
    assert not orchestrator._needs_dispatch("How does ReadBudget work?", "It tracks paged lines per file.")
    assert not orchestrator._needs_dispatch("Hey, quick question. How do I run pytest?", "Run `pytest`.")
    assert not orchestrator._needs_dispatch("Don't change access.py.", "Understood.")
    assert not orchestrator._needs_dispatch("Thanks. Can you run me through the architecture?", "Here is an overview.")
    assert not orchestrator._needs_dispatch("Open question: why do we use xdist?", "For parallel tests.")
    assert not orchestrator._needs_dispatch("Update on the status?", "Everything is green.")
    assert not orchestrator._needs_dispatch("Change of plans — what do you think?", "Sounds reasonable.")
    assert not orchestrator._needs_dispatch("Can you explain how ReadBudget works? Verify my understanding.", "Sure.")


def test_orchestrator_run_dispatches_worker_on_multi_sentence_action_ask(tmp_path: Path):
    workers: list[_FakeWorker] = []

    class _FakeWorker:
        def __init__(self, root: Path, model: str, **kwargs):
            self.received_brief = ""
            workers.append(self)

        def run(self, brief: str, images=None) -> str:
            self.received_brief = brief
            return "added tests/test_access.py"

    replies = iter([
        {"message": {"role": "assistant", "content": "Sure, I can help with that."}},
        {"message": {"role": "assistant", "content": "Done: added tests/test_access.py."}},
    ])

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker, chat_fn=lambda *a, **k: next(replies))
    prompt = "access.is_env_file has no direct tests. Add tests to tests/test_access.py for .env and .env.local."
    out = orch.run(prompt)

    assert len(workers) == 1
    assert workers[0].received_brief == prompt
    assert orch.worker_runs == 1
    assert "added tests/test_access.py" in out


def test_orchestrator_submit_dispatches_worker_on_multi_sentence_action_ask(tmp_path: Path):
    workers: list[_FakeWorker] = []

    class _FakeWorker:
        def __init__(self, root: Path, model: str, **kwargs):
            self.received_brief = ""
            workers.append(self)

        def run(self, brief: str, images=None) -> str:
            self.received_brief = brief
            return "added tests/test_access.py"

    replies = iter([
        {"message": {"role": "assistant", "content": "Sure, I can help with that."}},
        {"message": {"role": "assistant", "content": "Done: added tests/test_access.py."}},
    ])

    done = threading.Event()
    results: list[tuple[str, bool]] = []

    def on_done(reply: str, ok: bool, _msgs: list[dict]) -> None:
        results.append((reply, ok))
        done.set()

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker, chat_fn=lambda *a, **k: next(replies))
    prompt = "access.is_env_file has no direct tests. Add tests to tests/test_access.py for .env and .env.local."
    reply, running = orch.submit(prompt, on_done=on_done)

    assert reply is None and running is True
    assert done.wait(timeout=5)
    assert len(workers) == 1
    assert workers[0].received_brief == prompt
    assert results and "added tests/test_access.py" in results[0][0]


# --- Fix 4: ReadBudget + RereadGuard masking + Agent.trim ---


def _paged_output(start: int, count: int) -> str:
    return "\n".join(f"{i:4d} line {i}" for i in range(start, start + count))


def test_read_budget_bind_masked_unblocks_and_edited_drops_by_msg():
    rb = churn.ReadBudget()
    args = {"path": "big.py", "start": 1, "end": 500}
    m1 = {"role": "tool", "content": "x"}
    rb.record(args, _paged_output(1, 500))
    rb.bind(m1)

    m2 = {"role": "tool", "content": "y"}
    rb.record({"path": "big.py", "start": 501, "end": 1000}, _paged_output(501, 500))
    rb.bind(m2)

    assert rb.check({"path": "big.py", "start": 1001, "end": 1500}).startswith("NOT READ")

    rb.masked(m1)
    assert rb.seen["big.py"] == 500
    assert rb.check({"path": "big.py", "start": 1001, "end": 1500}) == ""

    # edited() drops old by_msg entries so masking an old message won't subtract from a post-edit read.
    rb.edited("big.py")
    assert rb.seen == {} and rb.by_msg == []

    rb.record({"path": "big.py", "start": 1, "end": 300}, _paged_output(1, 300))
    m3 = {"role": "tool", "content": "z"}
    rb.bind(m3)
    rb.masked(m2)
    assert rb.seen["big.py"] == 300


def test_read_budget_blocks_third_open_ended_read_after_mask_and_forget():
    rb = churn.ReadBudget()
    args = {"path": "make.h"}

    # Non-line output (e.g. error or empty) must not increment open_reads.
    rb.record(args, "error: not found")
    rb.record(args, "")
    assert rb.open_reads == {}

    m1 = {"role": "tool", "content": "r1"}
    assert rb.check(args) == ""
    rb.record(args, _paged_output(1, 172))
    rb.bind(m1)
    rb.masked(m1)

    m2 = {"role": "tool", "content": "r2"}
    assert rb.check(args) == ""
    rb.record(args, _paged_output(1, 172))
    rb.bind(m2)
    rb.masked(m2)
    rb.forget_messages()

    assert rb.seen == {}
    assert rb.open_reads == {"make.h": 2}
    note = rb.check(args)
    assert note.startswith("NOT READ:")
    assert "longer than one read shows" in note
    assert "search(pattern, path='make.h')" in note
    assert "outline" in note
    assert f"at most {rb.SMALL} lines apart" in note
    # Explicit small range stays allowed even after open-ended reads hit the cap.
    assert rb.check({"path": "make.h", "start": 400, "end": 480}) == ""

    rb.edited("make.h")
    assert rb.open_reads == {}
    assert rb.check(args) == ""


def test_reread_guard_masked_evicts_reads_while_preserving_trimmed_skeleton(tmp_path: Path):
    p = tmp_path / "f.py"
    p.write_text("\n".join(f"def fn_{i}(): pass" for i in range(1, 60)))
    g = churn.RereadGuard(trimmed="on")

    args = {"path": "f.py", "start": 1, "end": 40}
    msg = {"role": "tool", "content": "x"}
    assert g.check(args, p) == ""
    g.went_through(args)
    g.record(args, p, "\n".join(f"{i:4d} def fn_{i}(): pass" for i in range(1, 41)))
    g.bind(msg)

    assert len(g.files["f.py"]["reads"]) == 1
    g.masked(msg)
    assert g.files["f.py"]["reads"] == []
    assert len(g._masked_skeletons["f.py"]) == 1

    note = g.check({"path": "f.py", "start": 5, "end": 30}, p)
    assert note.startswith("NOT READ") and "removed to save space" in note and "def fn_" in note
    assert g.kind == "trimmed_reread"


def test_agent_trim_notifies_both_reads_and_rereads(tmp_path: Path):
    p = tmp_path / "big.py"
    content = "\n".join(f"def fn_{i}(): return {i}" for i in range(1, 401))
    p.write_text(content)

    a = _make_agent(tmp_path)
    a.context = 200   # high = 450 chars, target = 330 chars
    a.working_memory = False
    a.reads = churn.ReadBudget()
    a.rereads = churn.RereadGuard(trimmed="on")

    args = {"path": "big.py", "start": 1, "end": 400}
    tool_text = _paged_output(1, 400)
    msg = {"role": "tool", "tool_name": "read_file", "content": tool_text}

    a.reads.record(args, tool_text)
    a.reads.bind(msg)
    a.rereads.record(args, p, tool_text)
    a.rereads.bind(msg)

    a.messages = (
        [{"role": "system", "content": "sys"}]
        + [msg]
        + [{"role": "assistant", "content": f"step {i}"} for i in range(6)]
    )

    a.trim()

    assert "big.py" not in a.reads.seen
    assert a.rereads.files["big.py"]["reads"] == []
    assert "big.py" in a.rereads.masked_reads


def test_after_compaction_clears_reads_by_msg_and_preserves_seen(tmp_path: Path):
    a = _make_agent(tmp_path)
    a.reads = churn.ReadBudget()
    msg = {"role": "tool", "content": "x"}
    a.reads.record({"path": "big.py", "start": 1, "end": 50}, _paged_output(1, 50))
    a.reads.bind(msg)
    assert a.reads.seen == {"big.py": 50} and len(a.reads.by_msg) == 1

    guards.after_compaction(a)

    assert a.reads.by_msg == []
    assert a.reads.seen == {"big.py": 50}


def test_agent_trim_working_memory_rebuild_evicts_folded_only(tmp_path: Path):
    old_p = tmp_path / "old.py"
    tail_p = tmp_path / "tail.py"
    old_p.write_text("\n".join(f"def old_{i}(): return {i}" for i in range(1, 101)))
    tail_p.write_text("\n".join(f"def tail_{i}(): return {i}" for i in range(1, 11)))

    a = _make_agent(tmp_path)
    a.context = 500   # high = 1125 chars
    a.working_memory = True
    a.wm = memory.WorkingMemory(tmp_path)
    a.reads = churn.ReadBudget()
    a.rereads = churn.RereadGuard(trimmed="on")

    old_args = {"path": "old.py", "start": 1, "end": 100}
    old_text = _paged_output(1, 100)
    old_msg = {"role": "tool", "tool_name": "read_file", "content": old_text}
    a.reads.record(old_args, old_text)
    a.reads.bind(old_msg)
    a.rereads.record(old_args, old_p, old_text)
    a.rereads.bind(old_msg)

    tail_args = {"path": "tail.py", "start": 1, "end": 10}
    tail_text = _paged_output(1, 10)
    tail_msg = {"role": "tool", "tool_name": "read_file", "content": tail_text}
    a.reads.record(tail_args, tail_text)
    a.reads.bind(tail_msg)
    a.rereads.record(tail_args, tail_p, tail_text)
    a.rereads.bind(tail_msg)

    a.messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "task"},
        {"role": "assistant", "content": "a0"},
        old_msg,
        {"role": "assistant", "content": "t1"},
        tail_msg,
        *({"role": "assistant", "content": f"t{i}"} for i in range(2, 8)),
    ]
    a._task_idx = 1

    a.trim()

    assert "old.py" not in a.reads.seen
    assert a.rereads.files["old.py"]["reads"] == []
    assert "old.py" in a.rereads.masked_reads
    assert a.reads.seen == {"tail.py": 10}
    assert len(a.reads.by_msg) == 1 and a.reads.by_msg[0][0] is tail_msg
