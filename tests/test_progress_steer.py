"""Stop without losing the chat, steering mid-run, live progress, and write_file guards."""
import http.server
import io
import json
import threading
import time
from pathlib import Path

from mentat import agent
from mentat import steer as steer_mod
from test_agent import FakeUI


def _call(name: str, **args) -> dict:
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": args}}]}


# ---------- write_file guards ----------

def test_strip_line_numbers_undoes_read_file_output(tmp_path: Path):
    src = "# title\n\n  - item\nlast"
    (tmp_path / "a.md").write_text(src)
    ws = agent.Workspace(tmp_path, FakeUI())
    pasted = ws.read_file("a.md")
    assert pasted.startswith("    1 # title")
    assert agent.strip_line_numbers(pasted) == (src, True)


def test_strip_line_numbers_leaves_normal_text():
    for text in ["1 apple\n3 pear\n4 fig", "x = 1\ny = 2\nz = 3", "10 PRINT\n20 GOTO 10\n30 END"]:
        assert agent.strip_line_numbers(text) == (text, False)


def test_write_file_missing_path_keeps_content(tmp_path: Path):
    a = agent.Agent(tmp_path, "m", FakeUI())
    err = a.call("write_file", {"content": "line1\nline2\n"})
    assert "was kept" in err and not (tmp_path / "x.txt").exists()
    ok = a.call("write_file", {"path": "x.txt"})
    assert ok.startswith("created x.txt") and "kept" in ok
    assert (tmp_path / "x.txt").read_text() == "line1\nline2\n"
    assert "missing" in a.call("write_file", {"path": "y.txt"})  # stash is used once


def test_append_file_and_big_write_note(tmp_path: Path):
    a = agent.Agent(tmp_path, "m", FakeUI())
    a.call("write_file", {"path": "f.txt", "content": "a"})
    a.call("append_file", {"path": "f.txt", "content": "b\n"})
    assert (tmp_path / "f.txt").read_text() == "a\nb\n"
    note = a.call("write_file", {"path": "big.txt", "content": "x\n" * 7000})
    assert "append_file" in note


# ---------- steering ----------

def test_steer_message_joins_at_next_step(tmp_path: Path):
    ui = FakeUI()
    a = agent.Agent(tmp_path, "m", ui)
    seen: list[list[dict]] = []
    replies = iter([_call("list_files"), {"role": "assistant", "content": "ok, using tabs"},
                    {"role": "assistant", "content": "Formatted with tabs."}])

    def chat():
        seen.append(list(a.messages))
        if len(seen) == 1:
            a.add_steer({"id": 7, "text": "use tabs not spaces"})
        return next(replies)

    a.chat = chat  # type: ignore[method-assign]
    ids = []
    ui.steered = ids.extend  # type: ignore[method-assign]
    # #121: the short answer to a mid-run message doesn't end the task; the run goes on to the real finish
    assert a.run("format the file") == "Formatted with tabs."
    assert ids == [7]
    assert seen[2][-1]["content"] == agent.STEER_CONTINUE
    second = seen[1]
    assert second[-1] == {"role": "user", "content": "use tabs not spaces"}
    assert second[-2]["role"] == "tool"


def test_steer_after_final_reply_keeps_running(tmp_path: Path):
    a = agent.Agent(tmp_path, "m", FakeUI())
    replies = iter([{"role": "assistant", "content": "done"}, {"role": "assistant", "content": "also done"}])
    calls = []

    def chat():
        calls.append(1)
        if len(calls) == 1:
            a.add_steer({"id": 1, "text": "and add a test"})
        return next(replies)

    a.chat = chat  # type: ignore[method-assign]
    assert a.run("do it") == "also done"


def test_status_question_mid_run_does_not_end_the_run(tmp_path: Path):
    """#121: the benchmark's steer got a one-line answer that was emitted as `done`, ending 3 of 15 tasks."""
    out = io.StringIO()
    a = agent.Agent(tmp_path, "m", agent.JsonUI(out=out), enable_mcp=False)
    (tmp_path / "rail.css").write_text("a {}\n")
    calls = []
    replies = iter([_call("read_file", path="rail.css"),
                    {"role": "assistant", "content": "Reading rail.css to find the dots rule."},
                    _call("list_files"),
                    {"role": "assistant", "content": "Done: the dots are round now."}])

    def chat():
        calls.append(1)
        if len(calls) == 1:
            a.add_steer({"id": 1, "text": "Quick check from the person: reply with one line on what you're doing "
                                          "right now, then keep going."})
        return next(replies)

    a.chat = chat  # type: ignore[method-assign]
    assert a.run("make the dots round") == "Done: the dots are round now."
    events = [json.loads(ln) for ln in out.getvalue().splitlines() if ln.strip()]
    assert {"type": "orch_reply", "text": "Reading rail.css to find the dots rule."} in events


def test_stop_style_steer_may_end_the_run(tmp_path: Path):
    a = agent.Agent(tmp_path, "m", FakeUI())
    replies = iter([_call("list_files"), {"role": "assistant", "content": "OK, stopping here."}])
    calls = []

    def chat():
        calls.append(1)
        if len(calls) == 1:
            a.add_steer({"id": 2, "text": "never mind, leave it"})
        return next(replies)

    a.chat = chat  # type: ignore[method-assign]
    assert a.run("refactor everything") == "OK, stopping here."


def test_steer_when_idle_spills_to_task(tmp_path: Path):
    a = agent.Agent(tmp_path, "m", FakeUI())
    got = []
    a.steer_spill = got.append
    a.add_steer({"id": 3, "text": "hi"})
    assert got == [{"id": 3, "text": "hi"}] and a.steer == []


# ---------- cancel ----------

def test_cancel_mid_tool_keeps_conversation_valid(tmp_path: Path):
    a = agent.Agent(tmp_path, "m", FakeUI())
    a.chat = lambda: (a.cancel.set(), _call("list_files"))[1]  # type: ignore[method-assign]
    out = a.run("look around")
    assert a.was_cancelled and "Stopped by the person" in out
    roles = [m["role"] for m in a.messages[1:]]
    assert roles == ["user", "assistant", "tool", "assistant"]
    assert not a.cancel.is_set() and not a.busy


class _SlowOllama(http.server.BaseHTTPRequestHandler):
    """Streams a few thinking chunks, then goes silent like a model drafting a tool call."""
    closed = threading.Event()

    def do_POST(self):  # noqa: N802
        self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        try:
            for w in ["The", " user", " wants"]:
                self.wfile.write((json.dumps({"message": {"role": "assistant", "thinking": w}}) + "\n").encode())
                self.wfile.flush()
            for _ in range(100):
                time.sleep(0.1)
                self.wfile.write(b"\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            _SlowOllama.closed.set()

    def log_message(self, *a):
        pass


def test_chat_reports_drafting_and_stop_closes_connection(tmp_path: Path, monkeypatch):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _SlowOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(agent.ollama, "API", f"http://127.0.0.1:{srv.server_port}")
    monkeypatch.setattr(agent, "_gpu_util", lambda: 93)
    out = io.StringIO()
    ui = agent.JsonUI(out=out)
    a = agent.Agent(tmp_path, "m", ui, enable_mcp=False)
    a.messages.append({"role": "user", "content": "hi"})
    threading.Timer(3.2, a.cancel.set).start()
    t0 = time.monotonic()
    try:
        a.chat()
        raise AssertionError("expected Cancelled")
    except agent.Cancelled:
        pass
    assert time.monotonic() - t0 < 4.5
    events = [json.loads(x) for x in out.getvalue().splitlines()]
    prog = [e for e in events if e["type"] == "progress"]
    assert any(e["phase"] == "thinking" for e in prog)
    assert prog[-1]["phase"] == "drafting" and prog[-1]["tokens"] == 3
    assert _SlowOllama.closed.wait(3)
    srv.shutdown()


def test_json_repl_cancel_emits_cancelled(tmp_path: Path):
    import os
    rfd, wfd = os.pipe()
    inp = os.fdopen(rfd, "r")
    feed = os.fdopen(wfd, "w")
    out = io.StringIO()
    ui = agent.JsonUI(inp=inp, out=out)
    a = agent.Agent(tmp_path, "m", ui, enable_mcp=False)

    def chat():
        while not a.cancel.is_set():
            time.sleep(0.05)
        raise agent.Cancelled()

    a.chat = chat  # type: ignore[method-assign]
    th = threading.Thread(target=agent.json_repl, args=(a,), kwargs={"inp": inp}, daemon=True)
    th.start()
    feed.write(json.dumps({"type": "task", "text": "long job"}) + "\n"); feed.flush()
    time.sleep(0.3)
    feed.write(json.dumps({"type": "cancel"}) + "\n"); feed.flush()
    time.sleep(0.3)
    feed.write(json.dumps({"type": "quit"}) + "\n"); feed.flush()
    th.join(3)
    types = [json.loads(x)["type"] for x in out.getvalue().splitlines()]
    assert "cancelled" in types and "done" not in types
    assert a.messages[-1]["content"].startswith("(Stopped by the person")


def test_unsteer_drops_a_steer_that_already_spilled_to_a_task(tmp_path: Path):
    """#213: a message typed just as a run starts spills into the queue as a task; Stop takes it back."""
    lines = [json.dumps(m) + "\n" for m in (
        {"type": "steer", "id": 5, "text": "second"},
        {"type": "steer", "id": 6, "text": "third"},
        {"type": "unsteer", "id": 5},
        {"type": "unsteer", "id": 6},
        {"type": "steer", "id": 7, "text": "fourth"},
    )]
    ui = agent.JsonUI(inp=iter(lines), out=io.StringIO())
    a = agent.Agent(tmp_path, "m", ui)
    ui.start_reader(a)
    msg = ui.next_message()
    assert msg is not None and msg["steer_id"] == 7 and msg["text"] == "fourth"
    assert ui.next_message() is None and not ui._unsteered


def test_steer_before_the_run_starts_joins_that_run(tmp_path: Path):
    """#282: a steer that arrives after its task is queued but before agent.run starts is not a second run."""
    lines = [json.dumps(m) + "\n" for m in (
        {"type": "task", "text": "inspect readme"},
        {"type": "steer", "id": 1, "text": "start with SANDWORM"},
    )]
    ui = agent.JsonUI(inp=iter(lines), out=io.StringIO())
    a = agent.Agent(tmp_path, "m", ui)
    ui.start_reader(a)
    task = ui.next_message()
    assert task is not None and task["text"] == "inspect readme" and task["_counted"]
    assert ui.next_message() is None  # nothing spilled into the queue
    assert [it["id"] for it in a.steer] == [1] and a.runs_pending == 1
    a.chat = lambda: {"role": "assistant", "content": "SANDWORM first."}  # type: ignore[method-assign]
    a.claims_pending = True  # json_repl sets this for a counted task
    assert a.run("inspect readme") == "SANDWORM first."
    assert a.runs_pending == 0 and a.steer == []
    assert any(m.get("content") == "start with SANDWORM" for m in a.messages)


def test_steer_answered_after_tool_calls_does_not_end_the_run(tmp_path: Path):
    """#649: pr248 s44 answered the steer only after more tool calls ("I am analyzing...") and the run ended."""
    a = agent.Agent(tmp_path, "m", FakeUI())
    replies = iter([_call("list_files"), _call("list_files"), _call("list_files"),
                    {"role": "assistant", "content": "I am analyzing the panel code."},
                    {"role": "assistant", "content": "Done: fixed."}])
    calls = []

    def chat():
        calls.append(1)
        if len(calls) == 1:
            a.add_steer({"id": 3, "text": "Quick check from the person: reply with one line on what you're doing "
                                          "right now, then keep going."})
        return next(replies)

    a.chat = chat  # type: ignore[method-assign]
    assert a.run("fix the panel") == "Done: fixed."


def test_short_reply_long_after_a_steer_ends_the_run(tmp_path: Path):
    """Outside the window a short text reply is the real finish, as before."""
    a = agent.Agent(tmp_path, "m", FakeUI())
    replies = iter([_call("list_files")] * (steer_mod.STEER_WINDOW + 1) + [{"role": "assistant", "content": "Done."},
                                                                       {"role": "assistant", "content": "unused"}])
    calls = []

    def chat():
        calls.append(1)
        if len(calls) == 1:
            a.add_steer({"id": 4, "text": "how is it going?"})
        return next(replies)

    a.chat = chat  # type: ignore[method-assign]
    assert a.run("fix it") == "Done."


def test_short_reply_after_an_edit_since_the_steer_is_the_finish(tmp_path: Path):
    """#649 review: within the window, a short reply after a landed edit is a real finish, not a status answer."""
    (tmp_path / "a.py").write_text("X = 1\n")
    a = agent.Agent(tmp_path, "m", FakeUI())
    replies = iter([_call("list_files"), _call("replace_in_file", path="a.py", old="X = 1", new="X = 2"),
                    {"role": "assistant", "content": "Done: renamed."}, {"role": "assistant", "content": "unused"}])
    calls = []

    def chat():
        calls.append(1)
        if len(calls) == 1:
            a.add_steer({"id": 5, "text": "also set X to 2"})
        return next(replies)

    a.chat = chat  # type: ignore[method-assign]
    assert a.run("fix it").endswith("Done: renamed.")
    assert (tmp_path / "a.py").read_text() == "X = 2\n"
