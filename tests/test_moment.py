"""Bench runs save every request (requestlog.py), and bench/selfhost/moment.py sends picked ones again."""
import functools
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from mentat import llamacpp, llm, requestlog

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bench" / "selfhost"))
import moment

TOOLS = [{"type": "function", "function": {"name": "read_file", "parameters": {}}}]
CHAT = [{"role": "system", "content": "You work."}, {"role": "user", "content": "Fix it. ä"}]


def body(*more, tools=TOOLS):
    return llm.body("qwen3.8:27b-q3", [*CHAT, *more], 32768, tools=tools)


def recording(monkeypatch, file):
    monkeypatch.setenv("MENTAT_TRACE_SOURCE", "bench")
    monkeypatch.setenv("MENTAT_REQUESTS", str(file))


def test_every_request_comes_back_as_it_was_sent(monkeypatch, tmp_path):
    file = tmp_path / "requests.jsonl"
    recording(monkeypatch, file)
    sent = [json.loads(llm.wire(b)) for b in (body(), body({"role": "assistant", "content": "Done."}), body(tools=None))]
    file.write_text(file.read_text() + '{"t": 1, "bo')  # stopped in the middle of a line
    assert moment.load(file) == sent
    assert file.read_text().count("You work.") == 1
    assert file.stat().st_mode & 0o77 == 0  # it holds the whole chat


@pytest.mark.parametrize("unset", ["MENTAT_REQUESTS", "MENTAT_TRACE_SOURCE"])
def test_nothing_is_saved_outside_the_bench(monkeypatch, tmp_path, unset):
    recording(monkeypatch, tmp_path / "requests.jsonl")
    monkeypatch.delenv(unset)
    monkeypatch.setattr(requestlog, "record", lambda *_a: pytest.fail("saved a chat"))
    llm.wire(body())


def test_a_record_that_cannot_be_written_stops_no_run(monkeypatch, tmp_path):
    recording(monkeypatch, tmp_path / "gone" / "requests.jsonl")
    llm.wire(body())
    (tmp_path / "gone").mkdir()
    sent = json.loads(llm.wire(body()))
    assert moment.load(tmp_path / "gone" / "requests.jsonl") == [sent]


def test_picked_moments_go_into_one_small_file(monkeypatch, tmp_path, capsys):
    run, picked = tmp_path / "requests.jsonl", tmp_path / "moments" / "picked.jsonl"
    bodies = [{"model": "m", "messages": [{"role": "user", "content": f"step {i}"}]} for i in range(4)]
    moment.save(run, bodies)
    for n in ("1", "3"):
        monkeypatch.setattr(sys, "argv", ["moment.py", str(run), n, "--save", str(picked)])
        moment.main()
    assert moment.load(picked) == [bodies[1], bodies[3]]
    monkeypatch.setattr(sys, "argv", ["moment.py", str(run)])
    moment.main()
    assert "user: step 2" in capsys.readouterr().out


@pytest.mark.parametrize("text", ["/home/dana/x.py", r"C:\Users\dana", "dana@firm.com", "ghp_" + "a1" * 10, "API_" + "KEY=" + "a1" * 10])
def test_nothing_private_goes_into_the_repo(tmp_path, text):
    with pytest.raises(ValueError, match="private"):
        moment.save(tmp_path / "picked.jsonl", [{"messages": [{"role": "user", "content": f"see {text} there"}]}])
    assert not any(moment.PRIVATE.search(f.read_text()) for f in (Path(moment.__file__).parents[1] / "moments").glob("*.jsonl"))


def test_made_up_names_are_nothing_private(tmp_path):
    body = {"messages": [{"role": "user", "content": "/home/me/etl /home/u/.local\n@pytest.fixture\n@pytest.mark.x"}]}
    moment.save(tmp_path / "picked.jsonl", [body])
    assert moment.load(tmp_path / "picked.jsonl") == [body]
    with pytest.raises(ValueError, match="private"):
        moment.save(tmp_path / "picked.jsonl", [{"messages": [{"role": "user", "content": "/home/uma/x"}]}])


def answers(test, says):
    """Run a test to its end with made-up hits. says(arm, moment, seed)"""
    rows = []
    while not isinstance(step := test.step(rows), str):
        rows.append(dict(zip(("arm", "task", "seed"), step, strict=True), **{"pass": says(*step)}))
    return step, rows


def of_twenty():
    return moment.Test([{}] * 20, moment.TWIN, hit=lambda _r, _b: True, keep=12)


def test_the_verdict_comes_as_soon_as_the_rest_cannot_change_it():
    order = of_twenty().order()
    assert len(set(order)) == len(order) == 120 and sum(arm == "idea" for arm, _, _ in order[::2]) == 30  # each side first half the time
    said, rows = answers(of_twenty(), lambda arm, _m, _s: arm == "idea")
    assert said.startswith("keep idea") and len(rows) == 72  # 36 ahead, and today has 24 replies left
    assert len(answers(of_twenty(), lambda _a, _m, _s: True)[1]) < 120
    for n, word in ((12, "keep"), (11, "drop")):
        said, _ = answers(of_twenty(), lambda arm, m, s, n=n: arm == "idea" and s == 42 and int(m[1:]) < n)
        assert said.startswith(f"{word} idea: today 0, idea {n}")


class Engine(BaseHTTPRequestHandler):
    def __init__(self, *a, got, **kw):
        self.got = got
        super().__init__(*a, **kw)

    def do_POST(self):
        self.got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        call = {"index": 0, "function": {"name": "read_file", "arguments": '{"path": "a.py"}'}}
        events = [{"choices": [{"delta": {"reasoning_content": "Hm."}}]}, {"choices": [{"delta": {"content": "I read it."}}]},
                  {"choices": [{"delta": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]},
                  {"choices": [], "usage": {"prompt_tokens": 9, "completion_tokens": 7}}]
        self.send_response(200)
        self.end_headers()
        self.wfile.write("".join(f"data: {json.dumps(e)}\n\n" for e in events).encode() + b"data: [DONE]\n\n")

    def log_message(self, *_a):
        pass


@pytest.fixture
def engine(monkeypatch):
    got = []
    server = HTTPServer(("127.0.0.1", 0), functools.partial(Engine, got=got))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(llamacpp, "api", lambda: f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setattr(llm, "running", lambda: True)
    yield got
    server.shutdown()
    server.server_close()


def test_a_moment_is_sent_with_the_change_and_its_seed(engine, tmp_path):
    saved = {"model": "m", "messages": [CHAT[1]], "seed": 1, "stream": True}
    test = moment.Test([saved], lambda b: {**b, "messages": b["messages"] + [CHAT[0]]}, keep=1,
                       hit=lambda reply, _b: reply["tool_calls"][0]["function"]["arguments"]["path"] == "a.py")
    rows = [test.run(arm, "m0", 43, {}, tmp_path) for arm in ("today", "idea")]
    assert [r["end"] for r in rows] == ["done", "done"] and all(r["pass"] for r in rows) and rows[0]["tokens"] == 7
    assert engine == [{**saved, "seed": 43}, {**saved, "seed": 43, "messages": [CHAT[1], CHAT[0]]}]
    assert json.loads((tmp_path / "reply.json").read_text())["thinking"] == "Hm."


def test_the_check_tries_the_longest_moment_on_both_sides(engine):
    small, big = ({"model": "m", "messages": [{"role": "user", "content": "x" * n}]} for n in (1, 99))
    moment.Test([small, big, small], moment.TWIN, hit=None, keep=1).check()
    assert [len(b["messages"][0]["content"]) for b in engine] == [99, 99] and engine[0]["max_tokens"] == 1
    with pytest.raises(ValueError, match="moment 0"):
        moment.Test([small], lambda b: b, hit=None, keep=1).check()


def test_a_reply_the_count_did_not_expect_is_a_miss(engine, tmp_path):
    row = (test := moment.Test([{"model": "m", "messages": []}], moment.TWIN, hit=lambda r, _b: r["tool_calls"][5], keep=1)).run("today", "m0", 42, {}, tmp_path)
    assert row["pass"] is False and "IndexError" in row["odd"]
    assert "broke on 3" in test.step([{**row, "arm": "idea", "task": "m0", "seed": s} for s in moment.SEEDS])


def test_a_thought_that_mentat_would_cut_ends_the_reply(engine, monkeypatch):
    monkeypatch.setenv("MENTAT_THINK_CAP", "2")
    assert moment.send({"model": "m", "messages": []})["end"] == "long thought"


def test_no_engine_is_a_void_run_not_a_miss(monkeypatch, tmp_path):
    monkeypatch.setattr(moment, "send", lambda _b: (_ for _ in ()).throw(ConnectionResetError("gone")))
    assert "pass" not in moment.Test([{}], moment.TWIN, hit=lambda _r, _b: True, keep=1).run("today", "m0", 42, {}, tmp_path)
