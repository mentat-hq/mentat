"""Graceful recovery from bigger failures: Ollama dropping mid-run, and mentat itself restarting mid-task
(crash, kill, VS Code window reload). Never hang silently, never lose edits, say where it stopped."""
import io
import json
import subprocess
from pathlib import Path

import pytest

from mentat import agent
import fake_llama
from test_agent import FakeUI


class _InfoUI(FakeUI):
    def __init__(self):
        super().__init__()
        self.infos: list[str] = []

    def info(self, text):
        self.infos.append(text)


def _agent(tmp_path, ui=None, session=None):
    a = agent.Agent(tmp_path.resolve(), "m", ui or _InfoUI(), enable_mcp=False, session_file=session,
                    auto_checks=False, reviewer="off")
    a.ws.branch_guard = False
    return a


def test_ollama_drop_mid_run_waits_and_redoes_the_step(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(agent, "OLLAMA_WAIT_SECONDS", 5)
    ups = iter([False, False, True])
    monkeypatch.setattr(agent.llm, "running", lambda: next(ups))
    calls = []

    def chat():
        calls.append(1)
        if len(calls) == 1:
            raise ConnectionRefusedError(111, "Connection refused")
        return {"role": "assistant", "content": "All done."}

    a = _agent(tmp_path)
    a.chat = chat  # type: ignore[method-assign]
    assert a.run("do it") == "All done."
    assert len(calls) == 2
    infos = " ".join(a.ui.infos)
    assert "lost the connection to llama.cpp" in infos and "llama.cpp is back; redoing the step" in infos


def test_ollama_that_never_returns_gives_a_clear_error(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(agent, "OLLAMA_WAIT_SECONDS", 0.3)
    monkeypatch.setattr(agent.llm, "running", lambda: False)

    def chat():
        raise RuntimeError("Ollama returned HTTP 500: model runner has unexpectedly stopped")

    a = _agent(tmp_path)
    a.chat = chat  # type: ignore[method-assign]
    with pytest.raises(RuntimeError, match="did not come back.*Edits made so far are kept"):
        a.run("do it")


def test_a_rejected_request_is_not_retried(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(agent.llm, "running", lambda: pytest.fail("should not wait for Ollama"))
    a = _agent(tmp_path)

    def chat():
        raise RuntimeError("Ollama returned HTTP 404: model 'nope' not found")

    a.chat = chat  # type: ignore[method-assign]
    with pytest.raises(RuntimeError, match="404"):
        a.run("do it")


def test_stop_works_while_waiting_for_ollama(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(agent, "OLLAMA_WAIT_SECONDS", 30)
    monkeypatch.setattr(agent.llm, "running", lambda: False)
    a = _agent(tmp_path)

    def chat():
        a.cancel.set()  # the person presses Stop during the outage
        raise ConnectionResetError(104, "Connection reset by peer")

    a.chat = chat  # type: ignore[method-assign]
    assert a.run("do it") == "(Stopped by the person before finishing.)"


def _git_repo(root: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / "rail.css").write_text(".a{}\n")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "i"], cwd=root, check=True)


def test_restart_mid_task_reports_where_it_stopped(tmp_path: Path):
    """A crash, kill or window reload mid-task: the next mentat says which task was cut off and what changed."""
    root = tmp_path / "proj"
    root.mkdir()
    _git_repo(root)
    session = tmp_path / "s.json"
    a = _agent(root, session=session)
    a.messages.append({"role": "user", "content": "fix the dots rail"})
    a.save_session()
    a.mark_inflight("fix the dots rail")
    (root / "rail.css").write_text(".a{color:amber}\n")  # an edit made before the crash
    del a

    out = io.StringIO()
    ui = agent.JsonUI(inp=io.StringIO(json.dumps({"type": "quit"}) + "\n"), out=out)
    b = _agent(root, ui=ui, session=session)
    assert agent.json_repl(b) == 0
    events = [json.loads(x) for x in out.getvalue().splitlines() if x.strip()]
    restored = [e for e in events if e["type"] == "restored"][0]["messages"]
    note = [e for e in events if e["type"] == "interrupted"][0]["text"]
    assert "fix the dots rail" in note and "rail.css" in note and "continue" in note
    assert restored[-1]["role"] == "assistant" and restored[-1]["content"] == note
    assert sum(1 for m in restored if m["content"] == "fix the dots rail") == 1  # not duplicated
    assert not session.with_suffix(".inflight.json").exists()
    assert (root / "rail.css").read_text() == ".a{color:amber}\n"  # edits kept

    # and a clean start after that reports nothing
    out2 = io.StringIO()
    ui2 = agent.JsonUI(inp=io.StringIO(json.dumps({"type": "quit"}) + "\n"), out=out2)
    agent.json_repl(_agent(root, ui=ui2, session=session))
    assert '"interrupted"' not in out2.getvalue()


def test_finished_task_leaves_no_marker(tmp_path: Path):
    session = tmp_path / "s.json"
    feed = json.dumps({"type": "task", "text": "hello"}) + "\n" + json.dumps({"type": "quit"}) + "\n"
    ui = agent.JsonUI(inp=io.StringIO(feed), out=io.StringIO())
    a = _agent(tmp_path, ui=ui, session=session)
    a.chat = lambda: {"role": "assistant", "content": "hi"}  # type: ignore[method-assign]
    agent.json_repl(a)
    assert not session.with_suffix(".inflight.json").exists()


def test_incognito_writes_no_marker(tmp_path: Path):
    session = tmp_path / "s.json"
    a = _agent(tmp_path, session=session)
    a.incognito = True
    a.mark_inflight("secret task")
    assert not session.with_suffix(".inflight.json").exists()


class _Flaky(fake_llama.Handler):
    """First request: a few tokens, then the connection drops (the engine killed mid-stream). Then normal."""
    calls = 0

    def do_POST(self):  # noqa: N802
        self.body()
        _Flaky.calls += 1
        self.start()
        self.chunk({"message": {"content": "Sta"}})
        if _Flaky.calls > 1:  # else the stream just stops: no finish reason
            self.chunk({"message": {"content": "rted over."}, "done": True})


def test_stream_cut_mid_reply_is_an_outage_not_an_empty_answer(tmp_path: Path, monkeypatch):
    """Found on odin: killing Ollama mid-stream ended the task with an empty 'done'."""
    srv = fake_llama.serve(monkeypatch, _Flaky)
    monkeypatch.setattr(agent, "_gpu_util", lambda: None)
    a = _agent(tmp_path)
    assert a.run("say something") == "Started over."
    assert _Flaky.calls == 2
    assert any("lost the connection to llama.cpp" in t for t in a.ui.infos)
    srv.shutdown()


def test_tool_call_ollama_cannot_parse_is_asked_again(tmp_path: Path):
    # Dec 18, mentat on #10: one malformed replace_in_file ended the whole worker run with this error.
    err = ('invalid arguments in call to tool "replace_in_file": invalid character \'b\' after object key:value '
           'pair | repair failed to produce valid JSON arguments')
    calls = []

    def chat():
        calls.append(1)
        if len(calls) <= 2:
            raise RuntimeError(err)
        return {"role": "assistant", "content": "All done."}

    a = _agent(tmp_path)
    a.chat = chat  # type: ignore[method-assign]
    assert a.run("do it") == "All done."
    assert len(calls) == 3
    notes = [m["content"] for m in a.messages if m["role"] == "user" and "could not be read" in str(m["content"])]
    assert len(notes) == 2 and "Nothing ran" in notes[0]


def test_tool_call_that_keeps_failing_to_parse_still_ends(tmp_path: Path):
    def chat():
        raise RuntimeError("error parsing tool call: raw='{\"path\": \"a'")

    a = _agent(tmp_path)
    a.chat = chat  # type: ignore[method-assign]
    with pytest.raises(RuntimeError, match="error parsing tool call"):
        a.run("do it")


def test_broken_calls_far_apart_never_use_up_the_cap(tmp_path: Path):
    """#813: the cap of 3 counted the whole run, so a long run's 4th broken call, 100 calls later, ended it."""
    err = 'invalid arguments in call to tool "write_file": invalid character \'i\' after object key:value pair'
    calls = []

    def chat():
        calls.append(1)
        n = len(calls)
        if n % 2 and n < 10:  # five broken calls, each followed by a good turn
            raise RuntimeError(err)
        if n < 10:
            return {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "read_file", "arguments": {"path": "a.py"}}}]}
        return {"role": "assistant", "content": "All done."}

    (tmp_path / "a.py").write_text("x = 1\n")
    a = _agent(tmp_path)
    a.chat = chat  # type: ignore[method-assign]
    assert a.run("do it") == "All done."
    assert sum(1 for m in a.messages if m["role"] == "user" and "could not be read" in str(m["content"])) == 5


def test_a_broken_call_in_an_http_500_is_not_an_outage(tmp_path: Path, monkeypatch):
    """#813: a broken call can come back as HTTP 500; once the cap was spent it was waited out as a lost connection."""
    waited = []
    monkeypatch.setattr(agent.Agent, "_wait_for_ollama", lambda self, e: waited.append(e))

    def chat():
        raise RuntimeError('llama-server returned HTTP 500: b\'{"error":"invalid arguments in call to tool \\"write_file\\""}\'')

    a = _agent(tmp_path)
    a.chat = chat  # type: ignore[method-assign]
    with pytest.raises(RuntimeError, match="invalid arguments"):
        a.run("do it")
    assert waited == []


def test_token_repeat_limit_is_asked_again(tmp_path: Path):
    # Dec 18, mentat on #122: Ollama's repeat guard ended the worker mid-plan with this error.
    calls = []

    def chat():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("Ollama: error: prediction aborted, token repeat limit reached")
        return {"role": "assistant", "content": "All done."}

    a = _agent(tmp_path)
    a.chat = chat  # type: ignore[method-assign]
    assert a.run("do it") == "All done."
    notes = [m["content"] for m in a.messages if m["role"] == "user" and "stuck repeating" in str(m["content"])]
    assert len(notes) == 1 and "Nothing ran" in notes[0]


def test_tool_call_missing_its_brace_is_asked_again(tmp_path: Path):
    # Dec 18, mentat on #212: this Ollama parse error ended the worker before it opened its PR.
    calls = []

    def chat():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("expected '{' in tool call")
        return {"role": "assistant", "content": "All done."}

    a = _agent(tmp_path)
    a.chat = chat  # type: ignore[method-assign]
    assert a.run("do it") == "All done."
    assert len(calls) == 2
