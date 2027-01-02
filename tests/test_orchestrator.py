"""Unit tests for the single-model orchestrator + disposable worker coordinator."""

from __future__ import annotations

from pathlib import Path

from mentat.orchestrator import Orchestrator


class _FakeWorker:
    instances: list["_FakeWorker"] = []

    def __init__(self, root: Path, model: str, **kwargs):
        self.root = root
        self.model = model
        self.kwargs = kwargs
        self.received_brief = ""
        self.steered: list[str] = []
        _FakeWorker.instances.append(self)

    def run(self, brief: str, images=None) -> str:
        self.received_brief = brief
        return f"worker done ({self.model})"

    def steer(self, instruction: str) -> None:
        self.steered.append(instruction)


def test_direct_reply_does_not_spawn_worker(tmp_path):
    _FakeWorker.instances.clear()

    def fake_chat(model, messages, tools):
        return {"message": {"role": "assistant", "content": "HTTP 404 means Not Found."}}

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker, chat_fn=fake_chat)
    out = orch.run("What is HTTP 404?")
    assert out == "HTTP 404 means Not Found."
    assert orch.worker_runs == 0
    assert len(_FakeWorker.instances) == 0


def test_dispatch_worker_preserves_verbatim_request_and_disposes_worker(tmp_path):
    _FakeWorker.instances.clear()

    def fake_chat(model, messages, tools):
        return {
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"function": {"name": "dispatch_worker", "arguments": {"notes": "Check shop/users.py"}}}],
            }
        }

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker, chat_fn=fake_chat)
    req = "Rename get_usr to get_user and keep get_usr as a deprecated alias."
    out1 = orch.run(req)
    out2 = orch.run("Add multiply(a, b) to calc.py.")

    assert out1 == "worker done (gemma4:12b)"
    assert out2 == "worker done (gemma4:12b)"
    assert orch.worker_runs == 2
    assert len(_FakeWorker.instances) == 2
    assert _FakeWorker.instances[0] is not _FakeWorker.instances[1]  # fresh disposable worker each time
    assert orch.active_worker is None
    # Verbatim user request is guaranteed in the worker brief
    assert req in _FakeWorker.instances[0].received_brief
    assert "Check shop/users.py" in _FakeWorker.instances[0].received_brief


def test_steer_active_worker(tmp_path):
    _FakeWorker.instances.clear()

    def fake_chat(model, messages, tools):
        return {
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"function": {"name": "steer_worker", "arguments": {"instruction": "Use JSON instead"}}}],
            }
        }

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker, chat_fn=fake_chat)
    w = _FakeWorker(tmp_path, "gemma4:12b")
    orch.active_worker = w
    out = orch.run("Actually use JSON instead of SQLite.")
    assert "Steered active worker" in out
    assert w.steered == ["Use JSON instead"]


def test_spawn_real_agent_worker(tmp_path):
    """Ensure Orchestrator._spawn_worker() passes valid kwargs to real Agent.__init__."""
    orch = Orchestrator(tmp_path, "gemma4:12b", plan_only=True, attribution=False)
    w = orch._spawn_worker()
    assert w.plan is True
    assert w.model == "gemma4:12b"


class _LoggingWorker(_FakeWorker):
    def run(self, brief: str, images=None) -> str:
        self.messages = [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": brief, "images": ["aGk="]},
            {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "replace_in_file", "arguments": {"path": "x.js"}}}]},
            {"role": "tool", "tool_name": "replace_in_file", "content": "error: the old text appears 0 times " + "z" * 7000},
        ]
        self.actions = [{"kind": "edit", "what": "x.js", "status": "failed"}]
        return "Not finished"


def _dispatch_chat(model, messages, tools):
    return {"message": {"role": "assistant", "content": "",
                        "tool_calls": [{"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]}}


def test_worker_transcript_saved_trimmed_and_pruned(tmp_path):
    import json
    from mentat import agent

    logs = agent.worker_log_dir(tmp_path / "sessions" / "abc.json")
    assert logs == tmp_path / "sessions" / "abc.workers"
    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_LoggingWorker, chat_fn=_dispatch_chat,
                        transcript_dir=logs)
    orch.run("fix x.js")
    saved = agent.latest_worker_log(logs, ["gone.json", *(f.name for f in logs.iterdir()), "gone2.json"])
    assert saved is not None and saved == orch.last_worker_log
    data = json.loads(saved.read_text())
    assert data["brief"] == "fix x.js" and data["summary"] == "Not finished"
    assert data["actions"][0]["status"] == "failed"
    tool = data["messages"][3]
    assert tool["content"].startswith("error: the old text appears 0 times") and "(cut," in tool["content"]
    assert data["messages"][1]["images"] == "[1 image(s) not saved]"
    for i in range(25):
        agent.save_worker_log(logs, _LoggingWorker(tmp_path, "m"), f"t{i}", "s")
    assert len(list(logs.glob("*.json"))) == agent.WORKER_LOGS_KEEP


def test_no_transcript_when_dir_is_none(tmp_path):
    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_LoggingWorker, chat_fn=_dispatch_chat)
    orch.run("fix x.js")
    assert orch.last_worker_log is None
    assert not list(tmp_path.rglob("*.workers"))

def test_dispatch_worker_on_continue_command(tmp_path):
    _FakeWorker.instances.clear()

    def fake_chat(model, messages, tools):
        return {
            "message": {
                "role": "assistant",
                "content": "Looking into the remaining steps for issue #10. (started a worker: Fix GitHub issue #10)",
            }
        }

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker, chat_fn=fake_chat)
    orch.run("continue")
    assert orch.worker_runs == 1
    assert len(_FakeWorker.instances) == 1

def test_dispatch_worker_on_started_a_worker_acknowledgement(tmp_path):
    _FakeWorker.instances.clear()

    def fake_chat(model, messages, tools):
        return {
            "message": {
                "role": "assistant",
                "content": "I'll start that now. (started a worker: Fix GitHub issue #10)",
            }
        }

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker, chat_fn=fake_chat)
    orch.run("Please start the next step.")
    assert orch.worker_runs == 1
    assert len(_FakeWorker.instances) == 1

def test_dispatch_worker_on_looking_into_acknowledgement(tmp_path):
    _FakeWorker.instances.clear()

    def fake_chat(model, messages, tools):
        return {
            "message": {
                "role": "assistant",
                "content": "Looking into the rail colour now.",
            }
        }

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker, chat_fn=fake_chat)
    orch.run("Fix the rail colour")
    assert orch.worker_runs == 1
    assert len(_FakeWorker.instances) == 1


def test_looking_into_ack_dispatches_without_an_action_verb(tmp_path):
    # The #161 test above sends "Fix the rail colour", which already dispatches via ACTION_ASK ("fix"), so it
    # passed before the fix too. This one has no action verb: only the "Looking into ... now" ack can dispatch.
    _FakeWorker.instances.clear()

    def fake_chat(model, messages, tools):
        return {"message": {"role": "assistant", "content": "Looking into the rail colour now."}}

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker, chat_fn=fake_chat)
    orch.run("the rail colour is wrong in light mode")
    assert orch.worker_runs == 1


def _dispatch_chat(model, messages, tools):
    return {"message": {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "dispatch_worker", "arguments": {"notes": ""}}}]}}


def test_scratch_files_a_worker_leaves_are_removed(tmp_path):
    # #122: a benchmark run left test_bash.py, test_debug_detect.py and test_detect_manual*.py at the root.
    import subprocess
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_app.py").write_text("")
    (tmp_path / "test_mine.py").write_text("# the person's own, there before the run\n")

    class Scratchy(_FakeWorker):
        def run(self, brief: str, images=None) -> str:
            (self.root / "test_bash.py").write_text("print(1)\n")
            (self.root / "debug_detect.py").write_text("print(2)\n")
            (self.root / "app.py").write_text("x = 1\n")             # real work: not a scratch name
            (self.root / "tests" / "test_new.py").write_text("")     # a real test, in tests/
            return "Added x."

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=Scratchy, chat_fn=_dispatch_chat)
    out = orch.run("add x to app.py")
    assert not (tmp_path / "test_bash.py").exists() and not (tmp_path / "debug_detect.py").exists()
    assert (tmp_path / "test_mine.py").exists() and (tmp_path / "app.py").exists()
    assert (tmp_path / "tests" / "test_new.py").exists()
    assert "Removed scratch files the worker left: debug_detect.py, test_bash.py." in out


def test_a_scratch_name_the_person_asked_for_stays(tmp_path):
    import subprocess
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "tests").mkdir()

    class Asked(_FakeWorker):
        def run(self, brief: str, images=None) -> str:
            (self.root / "debug_dump.py").write_text("print(1)\n")
            return "Added debug_dump.py."

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=Asked, chat_fn=_dispatch_chat)
    orch.run("write a debug_dump.py script at the top of the repo")
    assert (tmp_path / "debug_dump.py").exists()


def test_slow_front_call_says_it_is_still_reading(tmp_path, monkeypatch):
    """A non-streamed front call on a CPU is silent for minutes: it must send 'reading' progress meanwhile, or
    the bench's silence check (and the panel) take it for a hang."""
    import time

    import mentat.orchestrator as orch_mod
    from mentat import agent as agent_mod

    monkeypatch.setattr(orch_mod, "FRONT_BEAT_SECONDS", 0.05)
    seen: list[dict] = []

    class _UI(agent_mod.TerminalUI):
        def progress(self, state):
            seen.append(state)

    def slow_chat(model, messages, tools):
        time.sleep(0.6)
        return {"message": {"role": "assistant", "content": "ok"}}

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker, chat_fn=slow_chat, ui=_UI())
    orch._front_chat([{"role": "user", "content": "hi"}])
    assert len(seen) >= 2
    assert all(s["phase"] == "reading" and s["who"] == "orchestrator" for s in seen)
    assert seen[-1]["elapsed"] >= seen[0]["elapsed"]


def test_the_conductors_label_follows_the_model(tmp_path, monkeypatch):
    """It said "Reading context" for a whole 15-minute reply. Once a worker runs it goes back to that, or a stuck
    worker looks alive, and so does a call that is asked once more."""
    import time

    import mentat.orchestrator as orch_mod
    from mentat import llm

    seen: list[dict] = []
    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker)
    orch.ui.progress = seen.append
    tries = []

    def until(phase, speed=False):
        end, n = time.monotonic() + 10, len(seen)
        while not any(s["phase"] == phase and bool(s["tok_s"]) == speed for s in seen[n + 1:]):  # + 1: one may be on its way
            assert time.monotonic() < end, (phase, seen[-1:])
            time.sleep(0.01)

    def reply(payload, timeout, silent, idle, stopped, piece):
        tries.append(1)
        until("reading")
        piece("thinking")
        until("thinking")
        if len(tries) == 1:
            raise llm.Silent("nothing for 60 s")
        time.sleep(1.1)
        for _ in range(30):
            piece("writing")
        until("writing", speed=True)
        orch.active_worker = object()  # it started while this call was on
        until("reading")
        return {"message": {"role": "assistant", "content": "ok"}, "prompt_eval_count": 5}

    monkeypatch.setattr(orch_mod, "FRONT_BEAT_SECONDS", 0.05)
    monkeypatch.setattr(orch_mod.llm, "chat_streamed", reply)
    orch._front_call([{"role": "user", "content": "hi"}])
    assert len(tries) == 2


def test_the_conductor_model_can_differ_from_the_worker(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_CONDUCTOR_MODEL", "qwen3.5:4b")
    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker, chat_fn=lambda *a, **k: {})
    assert orch.front_model == "qwen3.5:4b" and orch.worker_model == "gemma4:12b"
    monkeypatch.delenv("MENTAT_CONDUCTOR_MODEL")
    assert Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker).front_model == "gemma4:12b"


def test_dirty_stop_helper_and_retry_on_dirty_edits_only(tmp_path):
    """#605: _dirty_stop triggers one fresh-worker retry with git diff when a worker stops mid-edit,
    while clean stops (no edits) return untouched."""
    import subprocess
    import threading
    from mentat.orchestrator import _dirty_stop

    dirty_w = type("W", (), {"ws": type("WS", (), {"undo": [(tmp_path / "a.py", "x = 1\n")]})()})()
    clean_w = type("W", (), {"ws": type("WS", (), {"undo": []})()})()
    assert _dirty_stop("Stopped: `replace_in_file` kept giving the same result.", dirty_w) is True
    assert _dirty_stop("Stopped after 200 steps. Say 'continue' to keep going.", dirty_w) is True
    assert _dirty_stop("Stopped: `list_files` kept giving the same result.", clean_w) is False
    assert _dirty_stop("Done.", dirty_w) is False

    # Set up a git repo so git diff is populated in the retry brief.
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp_path, check=True)
    (tmp_path / "a.py").write_text("x = 1\n")
    subprocess.run(["git", "add", "a.py"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=tmp_path, check=True)

    # 1. Dirty stop in run() -> spawns ONE retry worker with git diff + mid-edit note.
    briefs: list[str] = []

    class _DirtyThenOk(_FakeWorker):
        def __init__(self, root: Path, model: str, **kwargs):
            super().__init__(root, model, **kwargs)
            self.actions = []
            self.ws = type("WS", (), {"undo": []})()
            self.was_cancelled = False

        def run(self, brief: str, images=None) -> str:
            briefs.append(brief)
            if len(briefs) == 1:
                (self.root / "a.py").write_text("x = 2\n")
                self.ws.undo.append((self.root / "a.py", "x = 1\n"))
                return "Stopped: `replace_in_file` kept giving the same result."
            return "Finished updating x."

    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_DirtyThenOk, chat_fn=_dispatch_chat)
    out = orch.run("change x to 2")
    assert "Finished updating x." in out and "a.py" in out
    assert len(briefs) == 2
    assert "stopped mid-edit before running final checks" in briefs[1]
    assert "-x = 1" in briefs[1] and "+x = 2" in briefs[1]

    # Red tests and no progress: a fresh worker would look at them for as long again, so the person hears it now.
    briefs.clear()

    class _Still(_DirtyThenOk):
        def run(self, brief: str, images=None) -> str:
            super().run(brief, images)
            return "Stopped: the tests kept failing and none of the task's files changed in 40 replies."

    assert "the tests kept failing" in Orchestrator(tmp_path, "gemma4:12b", worker_factory=_Still, chat_fn=_dispatch_chat).run("change x to 3")
    assert len(briefs) == 1

    # 2. Clean stop (no edits) in run() -> NO retry; returns original Stopped: message.
    clean_briefs: list[str] = []

    class _CleanStop(_FakeWorker):
        def __init__(self, root: Path, model: str, **kwargs):
            super().__init__(root, model, **kwargs)
            self.actions = []
            self.ws = type("WS", (), {"undo": []})()
            self.was_cancelled = False

        def run(self, brief: str, images=None) -> str:
            clean_briefs.append(brief)
            return "Stopped: `list_files` kept giving the same result."

    orch2 = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_CleanStop, chat_fn=_dispatch_chat)
    out2 = orch2.run("inspect")
    assert out2.startswith("Stopped: `list_files`")
    assert len(clean_briefs) == 1

    # 3. Dirty stop in async submit() (_bg path) -> retries at most once even if retry also stops dirty.
    bg_briefs: list[str] = []

    class _AlwaysDirtyStop(_FakeWorker):
        def __init__(self, root: Path, model: str, **kwargs):
            super().__init__(root, model, **kwargs)
            self.actions = []
            self.ws = type("WS", (), {"undo": []})()
            self.was_cancelled = False

        def run(self, brief: str, images=None) -> str:
            bg_briefs.append(brief)
            self.ws.undo.append((self.root / "a.py", "x = 1\n"))
            return "Stopped after 200 steps. Say 'continue' to keep going."

    done_ev = threading.Event()
    got: list[str] = []
    orch3 = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_AlwaysDirtyStop, chat_fn=_dispatch_chat)
    orch3.submit("change x", on_done=lambda s, c, a: (got.append(s), done_ev.set()))
    assert done_ev.wait(timeout=5)
    assert len(bg_briefs) == 2  # initial + exactly one retry
    assert "stopped mid-edit before running final checks" in bg_briefs[1]
    assert got and got[0].startswith("Stopped after 200 steps")


def test_deadline_low_reads_mentat_deadline(monkeypatch):
    """#649: under a quarter of the budget left -> True; no or bad MENTAT_DEADLINE -> False."""
    from mentat.checks import deadline_low

    monkeypatch.delenv("MENTAT_DEADLINE", raising=False)
    assert deadline_low(0.0, now=10_000.0) is False
    monkeypatch.setenv("MENTAT_DEADLINE", "junk")
    assert deadline_low(0.0, now=10_000.0) is False
    monkeypatch.setenv("MENTAT_DEADLINE", "1000")
    assert deadline_low(100.0, now=700.0) is False    # 300 of 900 s left
    assert deadline_low(100.0, now=800.0) is True     # 200 of 900 s left
    assert deadline_low(100.0, now=1200.0) is True    # past the wall


def test_no_retry_worker_when_the_deadline_is_near(tmp_path, monkeypatch):
    """#649: a dirty stop late in the budget gets no retry worker."""
    import subprocess
    import time

    for c in (["init", "-q"], ["config", "user.name", "t"], ["config", "user.email", "t@t"]):
        subprocess.run(["git", *c], cwd=tmp_path, check=True)
    (tmp_path / "a.py").write_text("x = 1\n")
    subprocess.run(["git", "add", "a.py"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=tmp_path, check=True)
    briefs: list[str] = []

    class _Dirty(_FakeWorker):
        def __init__(self, root: Path, model: str, **kwargs):
            super().__init__(root, model, **kwargs)
            self.actions = []
            self.ws = type("WS", (), {"undo": []})()
            self.was_cancelled = False

        def run(self, brief: str, images=None) -> str:
            briefs.append(brief)
            (self.root / "a.py").write_text("x = 2\n")
            self.ws.undo.append((self.root / "a.py", "x = 1\n"))
            return "Stopped: `replace_in_file` kept giving the same result."

    monkeypatch.setenv("MENTAT_DEADLINE", str(int(time.time() - 1)))   # the wall has already passed
    orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_Dirty, chat_fn=_dispatch_chat)
    out = orch.run("change x to 2")
    assert len(briefs) == 1 and "kept giving the same result" in out


def test_the_first_message_about_data_goes_without_notes(tmp_path):
    def brief(*texts):
        _FakeWorker.instances = []
        orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker, chat_fn=lambda *a, **k: {"message": {"content": "On it.", "tool_calls": [
            {"function": {"name": "dispatch_worker", "arguments": {"notes": "Report the mean too"}}}]}})
        for text in texts:
            orch.run(text)
        sent = _FakeWorker.instances[-1].received_brief
        return texts[-1] in sent, "Report the mean too" in sent
    assert brief("whats the Ppk in gap.csv?") == (True, False)
    assert brief("whats the Ppk in gap.csv?", "and its spread?") == brief("fix shop.py") == (True, True)
    assert brief("load.py crashes on orders.csv, fix it") == (True, False)  # about code too: nothing was said before that the notes could hold


def test_only_a_chat_about_data_gets_other_words_for_the_notes(tmp_path):
    from mentat import orchestrator as o
    sent = []

    def chat(model, messages, tools, **_):
        sent.append((messages, tools))
        return {"message": {"content": "Hello."}}

    def asked(*texts):
        orch = Orchestrator(tmp_path, "gemma4:12b", worker_factory=_FakeWorker, chat_fn=chat)
        rules = orch.messages[0]["content"]
        for text in texts:
            orch.submit(text)
        messages, tools = sent[-1]
        notes = next(t for t in tools if t["function"]["name"] == "dispatch_worker")["function"]["parameters"]["properties"]["notes"]["description"]
        return messages[0]["content"] == rules and tools is o.ORCHESTRATOR_TOOLS, "word for word. Add" in messages[0]["content"] and notes == o.DATA_WORDS[1][1]
    usual, data = (True, False), (False, True)
    assert asked("hello") == asked("what does the chart tab do?") == usual  # byte for byte as before
    assert asked("is this in control? see lots.csv") == asked("what is in lots.csv?", "and the xbar r?") == data
    (tmp_path / "lots.csv").write_text("a,b\n1,2\n")
    assert asked("hello") == usual and asked("xbar r by tool?") == asked("xbar r by tool?", "and by shift?") == data
    assert not o.about_data([{"role": "user", "content": "faster\n\n(Live worker status, added by mentat: reads lots.csv)"}], tmp_path)
    assert all(old in o.ORCHESTRATOR_SYSTEM + str(o.ORCHESTRATOR_TOOLS) for old, _ in o.DATA_WORDS)
