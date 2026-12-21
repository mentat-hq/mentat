"""Unit tests for #397 prefix cache freeze and SWA block masking (Phase 1 PR 3)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from mentat import agent, ctxguard


class _FakeUI(agent.TerminalUI):
    def __init__(self):
        super().__init__(allow=agent.split_allow(None), auto_edit=True, color=False)
        self.events: list[dict] = []
        self.infos: list[str] = []

    def emit(self, ev: dict) -> None:
        self.events.append(ev)

    def info(self, text: str) -> None:
        self.infos.append(text)

    def say(self, text: str) -> None:
        pass

    def approve_edit(self, *a, **k) -> bool:
        return True

    def approve_command(self, command: str) -> bool:
        return True


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


def _init_repo(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.name", "t")
    _git(root, "config", "user.email", "t@t")
    (root / "init.py").write_text("x = 0\n")
    _git(root, "add", "init.py")
    _git(root, "commit", "-q", "-m", "init")
    return root


@pytest.fixture(autouse=True)
def _isolate(monkeypatch, tmp_path):
    monkeypatch.setenv("MENTAT_SSH_DIR", str(tmp_path / "no-ssh"))
    monkeypatch.setattr(agent.ssh_mod, "DEFAULT_SSH_USERS_PATH", tmp_path / "no-ssh-users.json")
    monkeypatch.setattr(agent.gpuqueue, "available", lambda: False)
    monkeypatch.setattr(agent, "user_rules_path", lambda: tmp_path / "no-user-rules.md")


def _make_agent(root: Path, context: int = 8192) -> agent.Agent:
    a = agent.Agent(root.resolve(), "m", _FakeUI(), context=context, enable_mcp=False,
                    auto_checks=False, reviewer="off", incognito=True)
    a.ws.branch_guard = False
    return a


def test_messages_0_frozen_across_mid_run_reroot(tmp_path, monkeypatch):
    """With SWA trim on (default), messages[0] stays byte-identical across mid-run worktree reroot;
    with MENTAT_SWA_TRIM=0, legacy reroot refreshes the system prompt."""
    repo1 = _init_repo(tmp_path / "repo1")
    a = _make_agent(repo1)
    a.ws.use_worktree = True
    a.messages.append({"role": "user", "content": "write a.py"})
    assert len(a.messages) > 1
    sys_before = a.messages[0]["content"]

    a.ws.write_file("a.py", "x = 1\n")

    assert a.ws.worktree is not None
    assert a.messages[0]["content"] == sys_before

    # Legacy opt-out: MENTAT_SWA_TRIM=0 preserves system-prompt update on reroot.
    monkeypatch.setenv("MENTAT_SWA_TRIM", "0")
    repo2 = _init_repo(tmp_path / "repo2")
    a2 = _make_agent(repo2)
    a2.ws.use_worktree = True
    a2.messages.append({"role": "user", "content": "write a.py"})
    sys_before2 = a2.messages[0]["content"]

    a2.ws.write_file("a.py", "x = 1\n")

    assert a2.ws.worktree is not None
    assert a2.messages[0]["content"] != sys_before2
    assert str(a2.ws.root) in a2.messages[0]["content"]


def test_swa_block_mask_keeps_last_5_tool_outputs_and_drops_75_to_45():
    """swa_block_mask keeps the last 5 tool outputs verbatim, masks older ones with TRIM_NOTE
    to drop from >75% toward 45% of num_ctx, and is idempotent on a second call."""
    num_ctx = 6000
    cal = ctxguard.Calibration()
    messages: list[dict] = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "task"},
    ]
    originals: list[str] = []
    for i in range(10):
        messages.append({"role": "assistant", "content": f"step {i}"})
        reps = 70 if i < 5 else 55
        body = f"chunk-{i}: " + ("line of tool output " * reps)
        originals.append(body)
        messages.append({"role": "tool", "tool_name": "read_file", "content": body})

    est_before = ctxguard.estimate(messages, cal=cal)
    assert est_before > int(num_ctx * ctxguard.SWA_HIGH_RATIO)

    masked = ctxguard.swa_block_mask(messages, num_ctx, cal=cal)
    assert masked == 5

    tool_msgs = [m for m in messages if m.get("role") == "tool"]
    for i in range(5):
        assert ctxguard.TRIM_NOTE in tool_msgs[i]["content"]
    for i in range(5, 10):
        assert tool_msgs[i]["content"] == originals[i]

    est_after = ctxguard.estimate(messages, cal=cal)
    assert est_after <= int(num_ctx * ctxguard.SWA_TARGET_RATIO)
    assert est_after < est_before

    # Second call must not re-mask already-masked messages.
    assert ctxguard.swa_block_mask(messages, num_ctx, cal=cal) == 0


def test_swa_trim_keys_off_ctxguard_estimate_including_tools(tmp_path):
    """Agent.trim() triggers when tool schemas + messages exceed 75% of context even if
    raw message JSON alone is under 0.75 * context * 3."""
    a = _make_agent(tmp_path, context=32768)
    a.messages.append({"role": "user", "content": "inspect files"})
    for i in range(6):
        a.messages.append({"role": "assistant", "content": f"read {i}"})
        a.messages.append({"role": "tool", "tool_name": "read_file",
                           "content": f"file-{i}: " + ("x" * 350)})

    tools = a.tools()
    raw_msg_chars = sum(len(json.dumps(m)) for m in a.messages)
    est_no_tools = ctxguard.estimate(a.messages, None, a.ctx_cal)
    est_with_tools = ctxguard.estimate(a.messages, tools, a.ctx_cal)
    assert est_with_tools > est_no_tools

    # Pick a context window where raw message JSON is below 0.75 * context * 3,
    # while ctxguard.estimate(messages, tools) exceeds 0.75 * context.
    min_ctx_for_raw = int(raw_msg_chars / (0.75 * 3)) + 100
    max_ctx_for_est = int(est_with_tools / 0.75) - 100
    assert min_ctx_for_raw < max_ctx_for_est
    a.context = (min_ctx_for_raw + max_ctx_for_est) // 2

    assert sum(len(json.dumps(m)) for m in a.messages) < int(a.context * 0.75) * 3
    assert ctxguard.estimate(a.messages, tools, a.ctx_cal) > int(a.context * ctxguard.SWA_HIGH_RATIO)

    a.trim()

    tool_msgs = [m for m in a.messages if m.get("role") == "tool"]
    assert ctxguard.TRIM_NOTE in tool_msgs[0]["content"]


def test_swa_trim_skips_mid_run_llm_compact(tmp_path, monkeypatch):
    """With default MENTAT_SWA_TRIM on, run() skips mid-run compact() even when
    last_prompt_tokens >= compact_at() * context and len(messages) > 6."""
    a = _make_agent(tmp_path, context=32768)
    for i in range(6):
        a.messages.append({"role": "user" if i % 2 == 0 else "assistant", "content": f"prior {i}"})
    a.last_prompt_tokens = int(32768 * 0.9)

    compact_calls: list[bool] = []
    monkeypatch.setattr(a, "compact", lambda quiet=False: compact_calls.append(quiet) or "compacted")
    chat_calls = 0

    def _fake_chat():
        nonlocal chat_calls
        chat_calls += 1
        return {"role": "assistant", "content": "direct reply", "done_reason": "stop"}

    monkeypatch.setattr(a, "chat", _fake_chat)

    out = a.run("next task")

    assert out == "direct reply"
    assert chat_calls == 1
    assert compact_calls == []


def test_fit_step4_note_sizing_and_drop_boundary():
    """fit() step 4 accounts for the removal note inside the loop (so filling in the note
    doesn't push estimate ~10-15 tokens over budget), and drops note_msg if removing all
    removable messages only fits without the note."""
    num_ctx = 1000
    limit = ctxguard.budget(num_ctx)
    cal = ctxguard.Calibration()

    # Case 1: deleting m1 leaves empty-note estimate <= limit, but the real note (+14 tokens)
    # pushes estimate ~14 tokens over limit unless m2 is also removed.
    sys_msg = {"role": "system", "content": "sys"}
    last_msg = {"role": "user", "content": "task " + ("z" * 1650)}
    m1 = {"role": "user", "content": "old-1 " + ("a" * 300)}
    m2 = {"role": "assistant", "content": "old-2 " + ("b" * 185)}
    msgs1 = [sys_msg, m1, m2, last_msg]

    # Verify boundary: [sys, m2, last] + empty_note <= limit < [sys, m2, last] + real_note
    empty_note = {"role": "user", "_fit_note": True, "content": ""}
    real_note = {"role": "user", "content": "(1 earlier messages were removed to fit the context window)"}
    assert ctxguard.estimate([sys_msg, empty_note, m2, last_msg], cal=cal) <= limit
    over_with_note = ctxguard.estimate([sys_msg, real_note, m2, last_msg], cal=cal) - limit
    assert 5 <= over_with_note <= 25

    done1 = ctxguard.fit(msgs1, num_ctx, cal=cal)
    assert done1
    assert ctxguard.estimate(msgs1, cal=cal) <= limit
    assert msgs1[0] == sys_msg and msgs1[-1] == last_msg

    # Case 2: removing all removable messages leaves estimate <= limit only if note_msg is dropped.
    sys_msg2 = {"role": "system", "content": "sys"}
    last_msg2 = {"role": "user", "content": "task " + ("w" * 1900)}
    m_only = {"role": "user", "content": "removable " + ("c" * 300)}
    msgs2 = [sys_msg2, m_only, last_msg2]

    assert ctxguard.estimate(msgs2, cal=cal) > limit
    assert ctxguard.estimate([sys_msg2, last_msg2], cal=cal) <= limit
    assert ctxguard.estimate([sys_msg2, real_note, last_msg2], cal=cal) > limit

    done2 = ctxguard.fit(msgs2, num_ctx, cal=cal)
    assert done2
    assert msgs2 == [sys_msg2, last_msg2]
    assert ctxguard.estimate(msgs2, cal=cal) <= limit


def test_swa_emergency_compact_fallback(tmp_path, monkeypatch):
    """With SWA enabled, run() calls compact(quiet=True) as an emergency fallback when
    post-trim() history still >= budget(context), and skips compact() when trim() brings
    it below budget(context)."""
    # Part 1: post-trim() history still >= budget -> emergency compact(quiet=True) is called.
    (tmp_path / "r1").mkdir()
    a1 = _make_agent(tmp_path / "r1", context=8192)
    # Fill with assistant tool_calls + already-masked tool stubs so trim() cannot shrink it further.
    for i in range(45):
        a1.messages.append({
            "role": "assistant",
            "content": f"step {i}",
            "tool_calls": [{"function": {"name": "read_file", "arguments": {"path": f"file_{i}_" + ("x" * 200)}}}],
        })
        a1.messages.append({
            "role": "tool",
            "tool_name": "read_file",
            "content": f"first line\n{ctxguard.TRIM_NOTE}",
        })

    assert ctxguard.estimate(a1.messages, a1.tools(), a1.ctx_cal) >= ctxguard.budget(a1.context)

    compact_calls1: list[bool] = []
    monkeypatch.setattr(a1, "compact", lambda quiet=False: compact_calls1.append(quiet) or "compacted")
    monkeypatch.setattr(a1, "chat", lambda: {"role": "assistant", "content": "done", "done_reason": "stop"})

    out1 = a1.run("continue")
    assert out1 == "done"
    assert compact_calls1 == [True]

    # Part 2: pre-trim() history >= budget, but trim() masks old tool outputs below budget -> no compact().
    (tmp_path / "r2").mkdir()
    a2 = _make_agent(tmp_path / "r2", context=8192)
    for i in range(8):
        a2.messages.append({"role": "assistant", "content": f"step {i}"})
        reps = 140 if i < 3 else 15
        a2.messages.append({
            "role": "tool",
            "tool_name": "read_file",
            "content": f"chunk-{i}: " + ("line of tool output " * reps),
        })

    assert ctxguard.estimate(a2.messages, a2.tools(), a2.ctx_cal) >= ctxguard.budget(a2.context)

    compact_calls2: list[bool] = []
    monkeypatch.setattr(a2, "compact", lambda quiet=False: compact_calls2.append(quiet) or "compacted")
    monkeypatch.setattr(a2, "chat", lambda: {"role": "assistant", "content": "done", "done_reason": "stop"})

    out2 = a2.run("continue")
    assert out2 == "done"
    assert compact_calls2 == []
    assert ctxguard.estimate(a2.messages, a2.tools(), a2.ctx_cal) < ctxguard.budget(a2.context)
