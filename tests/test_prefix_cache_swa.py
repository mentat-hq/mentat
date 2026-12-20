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
    a = _make_agent(tmp_path, context=1000)
    for i in range(6):
        a.messages.append({"role": "user" if i % 2 == 0 else "assistant", "content": f"prior {i}"})
    a.last_prompt_tokens = 900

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
