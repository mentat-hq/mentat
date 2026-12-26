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
    a = agent.Agent(root.resolve(), "m", _FakeUI(), context=context,
                    auto_checks=False, incognito=True)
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
        reps = 140 if i < 3 else 10  # recent outputs stay well under budget once old ones are masked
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


def test_swa_16k_context_masks_before_compact():
    """On a 16k context, swa_high_tokens(16384) clamps strictly below budget(16384) so
    histories between 70% and 75% mask via swa_block_mask instead of hitting compact()."""
    num_ctx = 16384
    cal = ctxguard.Calibration()
    assert ctxguard.budget(num_ctx) == 11468
    assert ctxguard.swa_high_tokens(num_ctx) == ctxguard.budget(num_ctx) - 1 == 11467
    assert ctxguard.swa_high_tokens(num_ctx) < ctxguard.budget(num_ctx)

    messages: list[dict] = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "task"},
    ]
    for i in range(10):
        messages.append({"role": "assistant", "content": f"step {i}"})
        reps = 225 if i < 5 else 115
        messages.append({
            "role": "tool",
            "tool_name": "read_file",
            "content": f"chunk-{i}: " + ("line of tool output " * reps),
        })

    est = ctxguard.estimate(messages, cal=cal)
    assert 11500 <= est <= 12200, est
    assert ctxguard.is_over_high(messages, num_ctx, cal=cal, swa=True)

    masked = ctxguard.swa_block_mask(messages, num_ctx, cal=cal)
    assert masked > 0
    assert ctxguard.estimate(messages, cal=cal) < ctxguard.budget(num_ctx)
    assert not ctxguard.needs_compact(messages, num_ctx, None, cal, 0, 0.75, swa=True)


def test_self_hosting_marker_collision_not_skipped():
    """A >2,000-char tool output mentioning TRIM_NOTE and MASK_NOTE (e.g. read_file of
    ctxguard.py) is NOT treated as already masked, whereas a real 2-line stub IS skipped."""
    big_body = (
        f'MASK_NOTE = "{ctxguard.MASK_NOTE}"\n'
        f'TRIM_NOTE = "{ctxguard.TRIM_NOTE}"\n'
        + ("def helper(): return 1  # ctxguard body line\n" * 60)
    )
    assert len(big_body) > 2000
    assert ctxguard.TRIM_NOTE in big_body and ctxguard.MASK_NOTE in big_body

    stub_trim = f"first line\n{ctxguard.TRIM_NOTE}"
    stub_mask = f"first line\n{ctxguard.MASK_NOTE}"
    assert not ctxguard._is_masked(big_body)
    assert ctxguard._is_masked(stub_trim)
    assert ctxguard._is_masked(stub_mask)

    # swa_block_mask masks big_body and skips stub_trim.
    num_ctx = 4000
    cal = ctxguard.Calibration()
    msgs_swa: list[dict] = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "read ctxguard"},
        {"role": "assistant", "content": "reading ctxguard"},
        {"role": "tool", "tool_name": "read_file", "content": big_body},
        {"role": "assistant", "content": "older stub"},
        {"role": "tool", "tool_name": "read_file", "content": stub_trim},
    ]
    for i in range(5):
        msgs_swa.append({"role": "assistant", "content": f"recent {i}"})
        msgs_swa.append({"role": "tool", "tool_name": "read_file",
                         "content": f"recent-{i}: " + ("y" * 1100)})

    assert ctxguard.is_over_high(msgs_swa, num_ctx, cal=cal, swa=True)
    masked = ctxguard.swa_block_mask(msgs_swa, num_ctx, cal=cal)
    assert masked == 1
    assert ctxguard._is_masked(msgs_swa[3]["content"])
    assert msgs_swa[5]["content"] == stub_trim

    # fit() step 1 masks big_body and skips stub_mask.
    msgs_fit: list[dict] = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "task"},
        {"role": "assistant", "content": "reading ctxguard"},
        {"role": "tool", "tool_name": "read_file", "content": big_body},
        {"role": "assistant", "content": "older stub"},
        {"role": "tool", "tool_name": "read_file", "content": stub_mask},
        {"role": "user", "content": "latest " + ("z" * 400)},
    ]
    assert ctxguard.estimate(msgs_fit, cal=cal) > ctxguard.budget(1500)
    done = ctxguard.fit(msgs_fit, 1500, cal=cal, protect={1})
    assert done
    assert ctxguard._is_masked(msgs_fit[3]["content"])
    assert msgs_fit[3]["content"].endswith(ctxguard.MASK_NOTE)
    assert msgs_fit[5]["content"] == stub_mask


def test_strip_dead_thinking_and_active_estimates():
    """strip_dead_thinking() drops thinking strictly before the latest user turn while
    preserving thinking after it (so Gemma4Renderer's KV prefix cache stays valid);
    estimate() and prompt_chars() ignore dead thinking even before strip_dead_thinking() is called."""
    cal = ctxguard.Calibration()
    live_t1 = "live reasoning one " * 40
    live_t2 = "live reasoning two " * 40
    messages: list[dict] = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "first task"},
        {"role": "assistant", "content": "step 1", "thinking": "dead thought " * 400},
        {"role": "tool", "tool_name": "read_file", "content": "tool out 1"},
        {"role": "assistant", "content": "step 2", "thinking": "more dead thought " * 400},
        {"role": "user", "content": "follow-up steer"},
        {"role": "assistant", "content": "step 3", "thinking": live_t1},
        {"role": "tool", "tool_name": "read_file", "content": "tool out 2"},
        {"role": "assistant", "content": "step 4", "thinking": live_t2},
    ]
    without_dead = [
        {k: v for k, v in m.items() if k != "thinking"} if i in (2, 4) else dict(m)
        for i, m in enumerate(messages)
    ]

    raw_chars = sum(ctxguard.message_chars(m) for m in messages)
    chars_before = ctxguard.prompt_chars(messages)
    est_before = ctxguard.estimate(messages, cal=cal)
    assert raw_chars - chars_before > 10000
    assert chars_before == ctxguard.prompt_chars(without_dead)
    assert est_before == ctxguard.estimate(without_dead, cal=cal)

    stripped = ctxguard.strip_dead_thinking(messages)
    assert stripped == 2
    assert "thinking" not in messages[2] and messages[2]["content"] == "step 1"
    assert "thinking" not in messages[4] and messages[4]["content"] == "step 2"
    assert messages[6]["thinking"] == live_t1
    assert messages[8]["thinking"] == live_t2

    assert ctxguard.prompt_chars(messages) == chars_before
    assert ctxguard.estimate(messages, cal=cal) == est_before
    assert ctxguard.strip_dead_thinking(messages) == 0


def test_agent_run_strips_dead_thinking_before_trim_and_compact(tmp_path, monkeypatch):
    """In Agent.run() with SWA enabled, massive dead thinking on assistant turns before
    the latest user turn is stripped before trim() and needs_compact(), avoiding
    false-positive mid-run compact() when active tokens fit below budget(num_ctx)."""
    a = _make_agent(tmp_path, context=8192)
    a.messages.append({"role": "user", "content": "initial task"})
    for i in range(6):
        a.messages.append({
            "role": "assistant",
            "content": f"step {i}",
            "thinking": f"massive dead thought {i}: " + ("reasoning " * 500),
        })
        a.messages.append({
            "role": "tool",
            "tool_name": "read_file",
            "content": f"short result {i}: " + ("z" * 240),
        })

    # Raw JSON with dead thinking would blow past budget(8192), while active tokens stay well below.
    raw_tokens = sum(ctxguard.message_chars(m) for m in a.messages) / a.ctx_cal.cpt
    assert raw_tokens > ctxguard.budget(a.context)

    trim_seen_dead_thinking: list[int] = []
    real_trim = a.trim

    def _spy_trim():
        last_u = max(i for i, m in enumerate(a.messages) if m.get("role") == "user")
        dead = sum(1 for m in a.messages[:last_u] if m.get("role") == "assistant" and "thinking" in m)
        trim_seen_dead_thinking.append(dead)
        return real_trim()

    compact_calls: list[bool] = []
    monkeypatch.setattr(a, "trim", _spy_trim)
    monkeypatch.setattr(a, "compact", lambda quiet=False: compact_calls.append(quiet) or "compacted")
    monkeypatch.setattr(a, "chat", lambda: {"role": "assistant", "content": "steered reply", "done_reason": "stop"})

    out = a.run("new steer task")

    assert out == "steered reply"
    assert compact_calls == []
    assert trim_seen_dead_thinking == [0]
    last_u = max(i for i, m in enumerate(a.messages) if m.get("role") == "user")
    assert all("thinking" not in m for m in a.messages[:last_u] if m.get("role") == "assistant")
    assert ctxguard.estimate(a.messages, a.tools(), a.ctx_cal) < ctxguard.budget(a.context)


def test_swa_block_mask_drops_older_thinking_before_tools_and_in_safety_valve():
    """In a single-user-turn tool loop, swa_block_mask() drops older assistant thinking
    before masking older tool outputs (keeping recent tools and recent thinking intact
    when pass 1 suffices), and drops remaining older thinking in pass 2 safety valve
    before falling back to masking tools or triggering compact()."""
    cal = ctxguard.Calibration()

    # Pass 1: dropping older assistant thinking alone reaches target, leaving all tool
    # outputs and recent assistant thinking untouched.
    num_ctx = 6000
    msgs1: list[dict] = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "single user turn"},
    ]
    tool_bodies1: list[str] = []
    recent_thoughts1: dict[int, str] = {}
    for i in range(8):
        thought = (f"old-think-{i}: " + ("t" * 3200)) if i < 3 else (f"recent-think-{i}: " + ("r" * 400))
        if i >= 3:
            recent_thoughts1[i] = thought
        msgs1.append({"role": "assistant", "content": f"step {i}", "thinking": thought})
        body = f"tool-{i}: " + ("output line " * 35)
        tool_bodies1.append(body)
        msgs1.append({"role": "tool", "tool_name": "read_file", "content": body})

    assert ctxguard.estimate(msgs1, cal=cal) > ctxguard.swa_high_tokens(num_ctx)
    masked1 = ctxguard.swa_block_mask(msgs1, num_ctx, cal=cal)
    assert masked1 == 3

    assts1 = [m for m in msgs1 if m.get("role") == "assistant"]
    tools1 = [m for m in msgs1 if m.get("role") == "tool"]
    for i in range(3):
        assert "thinking" not in assts1[i]
    for i in range(3, 8):
        assert assts1[i]["thinking"] == recent_thoughts1[i]
    for i in range(8):
        assert tools1[i]["content"] == tool_bodies1[i]
    assert ctxguard.estimate(msgs1, cal=cal) <= int(num_ctx * ctxguard.SWA_TARGET_RATIO)

    # Pass 2 safety valve: <5 tools (all protected in pass 1) with huge assistant thinking;
    # pass 2 drops remaining older thinking so tools stay unmasked and compact() is avoided.
    msgs2: list[dict] = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "single user turn with few tools"},
    ]
    tool_bodies2: list[str] = []
    for i in range(4):
        msgs2.append({
            "role": "assistant",
            "content": f"step {i}",
            "thinking": f"big-think-{i}: " + ("q" * 2800),
        })
        body = f"protected-tool-{i}: " + ("payload " * 50)
        tool_bodies2.append(body)
        msgs2.append({"role": "tool", "tool_name": "read_file", "content": body})

    assert ctxguard.estimate(msgs2, cal=cal) > ctxguard.swa_high_tokens(num_ctx)
    masked2 = ctxguard.swa_block_mask(msgs2, num_ctx, cal=cal)
    assert masked2 > 0

    assts2 = [m for m in msgs2 if m.get("role") == "assistant"]
    tools2 = [m for m in msgs2 if m.get("role") == "tool"]
    assert any("thinking" not in m for m in assts2)
    for i in range(4):
        assert tools2[i]["content"] == tool_bodies2[i]
    assert ctxguard.estimate(msgs2, cal=cal) < ctxguard.budget(num_ctx)
    assert not ctxguard.needs_compact(msgs2, num_ctx, None, cal, 0, 0.75, swa=True)


def test_legacy_trim_pops_old_assistant_thinking():
    """MENTAT_SWA_TRIM=0 legacy_trim() also strips thinking on old assistant messages before [-6:]."""
    msgs: list[dict] = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "single turn"},
        {"role": "assistant", "content": "s0", "thinking": "huge old thought " * 300},
        {"role": "tool", "tool_name": "read_file", "content": "short out 0"},
        {"role": "assistant", "content": "s1", "thinking": "huge old thought 2 " * 300},
        {"role": "tool", "tool_name": "read_file", "content": "short out 1"},
    ]
    for i in range(3):
        msgs.append({"role": "assistant", "content": f"recent {i}", "thinking": f"keep-{i}"})
        msgs.append({"role": "tool", "tool_name": "read_file", "content": f"recent out {i}"})

    masked = ctxguard.legacy_trim(msgs, num_ctx=1000)
    assert masked >= 1
    assert "thinking" not in msgs[2]
    assert msgs[-2]["thinking"] == "keep-2"


def test_swa_block_mask_trims_oversized_tool_call_args_in_safety_valve():
    """#605: When masking old tool results still leaves est > high, swa_block_mask truncates
    oversized string arguments ('content', 'old', 'new', >300 chars) in old assistant tool_calls
    before cutoff = len(messages) - 6 while keeping path/other keys and recent calls intact."""
    cal = ctxguard.Calibration()
    num_ctx = 6000
    big_content = "line = 1\n" * 600  # 5400 chars
    big_old = "old_line = 1\n" * 400  # 5200 chars
    big_new = "new_line = 2\n" * 400  # 5200 chars
    recent_content = "recent = 1\n" * 60  # 660 chars (within last 6 messages, must stay untouched)
    messages: list[dict] = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "edit files"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{
                "function": {
                    "name": "write_file",
                    "arguments": {"path": "a.py", "content": big_content},
                }
            }],
        },
        {"role": "tool", "tool_name": "write_file", "content": "NOT WRITTEN: a.py already exists"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{
                "function": {
                    "name": "replace_in_file",
                    "arguments": {"path": "b.py", "old": big_old, "new": big_new},
                }
            }],
        },
        {"role": "tool", "tool_name": "replace_in_file", "content": "error: old text appears 0 times"},
    ]
    # Add 6 recent messages so the two oversized assistant calls above fall strictly before cutoff = len - 6.
    for i in range(3):
        messages.append({
            "role": "assistant",
            "content": f"recent {i}",
            "tool_calls": [{
                "function": {
                    "name": "write_file",
                    "arguments": {"path": f"r{i}.py", "content": recent_content},
                }
            }],
        })
        messages.append({"role": "tool", "tool_name": "write_file", "content": "created"})

    assert ctxguard.estimate(messages, cal=cal) > ctxguard.swa_high_tokens(num_ctx)
    masked = ctxguard.swa_block_mask(messages, num_ctx, cal=cal)
    assert masked >= 1
    assert ctxguard.estimate(messages, cal=cal) < ctxguard.budget(num_ctx)

    args0 = messages[2]["tool_calls"][0]["function"]["arguments"]
    assert args0["path"] == "a.py"
    assert args0["content"] == f"[{len(big_content)} chars trimmed]"

    args1 = messages[4]["tool_calls"][0]["function"]["arguments"]
    assert args1["path"] == "b.py"
    assert args1["old"] == f"[{len(big_old)} chars trimmed]"
    assert args1["new"] == f"[{len(big_new)} chars trimmed]"

    # Recent assistant tool_call (inside last 6 messages) is untouched.
    assert messages[6]["tool_calls"][0]["function"]["arguments"]["content"] == recent_content

    # Idempotent on second call.
    assert ctxguard.swa_block_mask(messages, num_ctx, cal=cal) == 0


def test_fit_strips_dead_thinking_step0_and_drops_older_thinking_step3():
    """fit() strips dead thinking at step 0 (returning [] if that alone fits budget) and
    drops remaining thinking on the latest non-protected assistant in step 3 before cutting chat content."""
    cal = ctxguard.Calibration()
    num_ctx = 1600
    limit = ctxguard.budget(num_ctx)

    # Step 0: dead thinking before latest user turn is stripped and returns [] when active prompt fits.
    msgs_step0: list[dict] = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "first question"},
        {"role": "assistant", "content": "first answer", "thinking": "dead " * 1200},
        {"role": "user", "content": "second question"},
    ]
    assert sum(ctxguard.message_chars(m) for m in msgs_step0) / cal.cpt > limit
    done0 = ctxguard.fit(msgs_step0, num_ctx, cal=cal)
    assert done0 == []
    assert "thinking" not in msgs_step0[2]
    assert msgs_step0[2]["content"] == "first answer"
    assert len(msgs_step0) == 4
    assert ctxguard.estimate(msgs_step0, cal=cal) <= limit

    # Step 3: latest assistant (followed by a tool output, so step 0 preserves its thinking) has both
    # large thinking and long (>600 char) content. Dropping its thinking fits budget without cutting content.
    long_content = "important explanation " * 40  # >600 chars, would be cut if thinking weren't dropped first
    assert len(long_content) > 600
    msgs_step3: list[dict] = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "task prompt"},
        {"role": "assistant", "content": long_content, "thinking": "verbose thought " * 250},
        {"role": "tool", "tool_name": "read_file", "content": "latest tool output"},
    ]
    assert ctxguard.estimate(msgs_step3, cal=cal) > limit
    done3 = ctxguard.fit(msgs_step3, num_ctx, cal=cal, protect={1})
    assert done3 == ["shortened 1 old messages"]
    assert "thinking" not in msgs_step3[2]
    assert msgs_step3[2]["content"] == long_content
    assert ctxguard.CUT_NOTE not in msgs_step3[2]["content"]
    assert len(msgs_step3) == 4
    assert ctxguard.estimate(msgs_step3, cal=cal) <= limit


def _six_reads(thinking: int):
    messages = [{"role": "system", "content": "s" * 20000}, {"role": "user", "content": "task"}]
    for i in range(6):
        messages.append({"role": "assistant", "content": "", "thinking": f"idea {i} " * thinking,
                         "tool_calls": [{"function": {"name": "read_file", "arguments": {"path": f"f{i}.py"}}}]})
        messages.append({"role": "tool", "tool_name": "read_file", "content": f"f{i}.py\n" + "x" * 6500})
    return messages


def test_deep_drop_goes_on_with_old_outputs_and_spares_thinking(monkeypatch):
    """DEEP_DROP: the second pass goes on towards 45% with old tool outputs; thinking goes only when still above high."""
    num_ctx, cal = 26624, ctxguard.Calibration()
    masked = lambda ms: [ctxguard._is_masked(m["content"]) for m in ms if m["role"] == "tool"]
    kept = lambda ms: ["thinking" in m for m in ms if m["role"] == "assistant"]
    monkeypatch.setenv("MENTAT_WIDE_DROP", "1")
    today = _six_reads(150)
    ctxguard.swa_block_mask(today, num_ctx, cal=cal)
    assert masked(today) == [True] + [False] * 5
    monkeypatch.setenv("MENTAT_DEEP_DROP", "1")
    deep = _six_reads(150)
    ctxguard.swa_block_mask(deep, num_ctx, cal=cal)
    assert masked(deep) == [True] * 3 + [False] * 3
    assert kept(deep) == kept(today) == [False] + [True] * 5
    full = _six_reads(1500)  # the outputs alone don't make enough room: thinking goes too, before a summary is needed
    ctxguard.swa_block_mask(full, num_ctx, cal=cal)
    assert masked(full) == [True] * 3 + [False] * 3 and not any(kept(full))
    assert not ctxguard.needs_compact(full, num_ctx, None, cal, 0, 0.85, swa=True)
