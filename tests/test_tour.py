"""The demo's tour (#741): what is typed in next, and what the check says after each run."""
import io
import json
import threading
from types import SimpleNamespace

import pytest

from mentat import demo, tour
from mentat.demo_files import FEATURE, PROMPT
from test_demo import FIXES, edit

SHIP = ("checkout.py", "ship = shipping(subtotal - off)", 'ship = 0 if code == "FREESHIP" else shipping(subtotal - off)')


@pytest.fixture
def shop(tmp_path, monkeypatch):
    monkeypatch.setattr(demo, "_prefill_file", lambda: tmp_path / "share" / "prefill.json")
    demo.write(tmp_path / "shop")
    demo.save_prefill(tmp_path / "shop")
    return tmp_path / "shop"


def run(shop, *fixes, text=None, finished=True):
    """One message and the run it starts."""
    tour.sent(shop, text or demo.prefill(shop))
    assert demo.prefill(shop) == ""  # nothing is offered while it runs
    for f in fixes:
        edit(shop, *f)
    return tour.ended(shop, finished)


def test_all_fixed_at_once_then_the_feature_then_over(shop):
    assert demo.prefill(shop) == PROMPT
    out = run(shop, *FIXES.values())
    assert out == {"marks": {"price": True, "shipping": True, "cart": True}, "tests_ok": True, "end": False, "text": FEATURE}
    assert tour.line(out) == "3 of 3 fixed  ✓ price  ✓ shipping  ✓ cart"
    out = run(shop, SHIP)
    assert out["feature"] and out["end"] and out["text"] == "" and tour.line(out).endswith("✓ FREESHIP added")
    assert demo.prefill(shop) == "" and tour.ended(shop, True) is None
    tour.sent(shop, "more")
    assert tour.ended(shop, True) is None  # over: an ordinary chat


def test_one_retry_then_on_whatever_the_count(shop):
    out = run(shop, FIXES["Report1Price"], FIXES["Report2Shipping"])
    assert out["marks"] == {"price": True, "shipping": True, "cart": False}
    assert out["text"] == "Still wrong: a new cart sometimes already has another customer's items. Find the cause and fix it."
    out = run(shop)
    assert out["marks"]["cart"] is False and out["text"] == FEATURE
    out = run(shop)
    assert out["feature"] is False and out["end"]


def test_broken_shop_tests_come_first(shop):
    out = run(shop, ("prices.py", "def format_price(cents):", "def format_price(cents, _x):"))
    assert not out["tests_ok"] and out["text"].startswith("test_shop.py passed before") and "✕ shop's tests" in tour.line(out)


def test_a_stopped_run_offers_the_same_message_again(shop):
    assert run(shop, FIXES["Report1Price"], finished=False) is None
    assert demo.prefill(shop) == PROMPT


def test_a_question_is_not_a_step_but_own_words_that_change_code_are(shop):
    assert run(shop, text="what does this shop do?") is None
    assert demo.prefill(shop) == PROMPT
    out = run(shop, *FIXES.values(), text="fix the three things customers reported")
    assert sum(out["marks"].values()) == 3 and demo.prefill(shop) == FEATURE


def test_a_slash_command_and_other_folders_change_nothing(shop, tmp_path):
    tour.sent(shop, "/help")
    assert demo.prefill(shop) == PROMPT and tour.ended(shop, True) is None
    tour.sent(tmp_path, PROMPT)
    assert demo.prefill(tmp_path) == "" and tour.ended(tmp_path, True) is None and demo.prefill(shop) == PROMPT


def test_the_file_an_older_mentat_wrote_still_works(shop):
    demo._prefill_file().write_text(json.dumps({"root": str(shop.resolve()), "text": PROMPT}))
    assert demo.prefill(shop) == PROMPT and run(shop, *FIXES.values())["text"] == FEATURE


def test_the_feature_must_leave_other_orders_alone(shop):
    assert not demo.feature_works(shop)
    edit(shop, "checkout.py", "ship = shipping(subtotal - off)", "ship = 0")
    assert not demo.feature_works(shop)


def test_a_shop_that_hangs_is_not_fixed(shop, monkeypatch):
    monkeypatch.setattr(demo, "CHECK_S", 0.5)
    (shop / "cart.py").write_text("while True: pass\n")
    assert run(shop)["marks"] == {"price": False, "shipping": False, "cart": False}


def test_the_terminal_shows_the_result_and_types_the_next_message(shop, monkeypatch):
    from mentat import agent, tui, working
    monkeypatch.setattr(agent.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(agent.sys.stdout, "isatty", lambda: True, raising=False)
    said, typed = [], []

    class Box:
        mode, right = "auto", ""
        pictures = type("P", (), {"of": staticmethod(lambda _t: None)})()

        def __init__(self, *_a, root=None, **_k):
            self.root, self.typed = root, tour.resume(root)

        def read(self):
            typed.append(self.typed)
            if len(typed) > 4:
                raise EOFError
            text = "/help" if len(typed) == 1 else typed[-1]
            tour.sent(self.root, text)
            self.typed = demo.prefill(self.root)
            return text

    monkeypatch.setattr(tui, "InputBox", Box)
    ui = agent.TerminalUI(auto_edit=True)
    ui.info = said.append
    a = agent.Agent(shop, "fake:1b", ui)
    fixes = iter([[FIXES["Report1Price"], FIXES["Report2Shipping"]], [FIXES["Report3Carts"]], [SHIP]])

    def work(_task, images=None):
        for f in next(fixes):
            edit(shop, *f)
    monkeypatch.setattr(working, "during", lambda _ui, fn, *args, **kw: work(*args, **kw))
    assert agent.repl(a, None) == 0
    assert typed[0] == PROMPT and typed[2].startswith("Still wrong: a new cart") and typed[3] == FEATURE and typed[4] == ""
    assert "2 of 3 fixed  ✓ price  ✓ shipping  ✕ cart" in said and said[-1].startswith("That's the demo.")


def test_another_chat_does_not_take_over_a_running_message(shop, monkeypatch):
    tour.sent(shop, PROMPT)
    monkeypatch.setattr(tour.os, "getpid", lambda: 1)  # a second terminal, while the first one (this process) runs
    assert tour.resume(shop) == "" and tour.ended(shop, True) is None
    monkeypatch.undo()


def test_a_message_lost_in_a_crash_comes_back(shop, monkeypatch):
    tour.sent(shop, PROMPT)
    monkeypatch.setattr(tour.daemons, "pid_alive", lambda _pid: False)
    monkeypatch.setattr(tour.os, "getpid", lambda: 1)
    assert tour.resume(shop) == PROMPT


@pytest.mark.parametrize("error", [OSError, KeyboardInterrupt])
def test_a_check_that_cannot_run_never_ends_the_chat(shop, monkeypatch, error):
    def fail(_root):
        raise error
    monkeypatch.setattr(demo, "check", fail)
    box, said = type("B", (), {"typed": ""})(), []
    tour.sent(shop, PROMPT)
    tour.in_terminal(shop, box, True, said.append)
    assert box.typed == PROMPT and not said


@pytest.mark.parametrize("error, says", [(KeyboardInterrupt, "stopped"), (OSError("no engine"), "no engine"), (None, "")])
def test_a_run_that_did_not_finish_offers_the_same_message(shop, error, says):
    said = []
    agent = SimpleNamespace(was_cancelled=error is None, ws=SimpleNamespace(root=shop), ui=SimpleNamespace(info=said.append))
    box = SimpleNamespace(typed="")
    tour.sent(shop, PROMPT)
    with tour.run(agent, box):
        edit(shop, *FIXES["Report1Price"])
        if error:
            raise error
    assert box.typed == PROMPT and says in " ".join(said) and "fixed" not in " ".join(said)


# ---------- the panel ----------

def checked():
    for t in threading.enumerate():
        if t.name == "demo-tour":
            t.join(30)


@pytest.fixture
def panel(shop):
    """What the panel gets after a run, without the run's own event."""
    def go(kind="done", text=None, *fixes, worked=True, busy=False):
        got: list = []
        agent = SimpleNamespace(ui=SimpleNamespace(emit=got.append), ws=SimpleNamespace(root=shop))
        tour.received(shop, {"text": text or demo.prefill(shop)})
        for f in fixes:
            edit(shop, *f)
        tour.finish(agent, {"type": kind}, worked, busy)
        checked()
        assert got.pop(0) == {"type": kind}
        return got
    return go


def test_the_panel_shows_the_result_and_types_the_next_message(shop, panel):
    first, out = panel("done", None, FIXES["Report1Price"], FIXES["Report2Shipping"])
    assert first == {"type": "tour", "checking": True}
    assert out == {"type": "tour", "fixed": "2 of 3 fixed", "marks": {"price": True, "shipping": True, "cart": False}, "end": False,
                   "text": demo.prefill(shop)} and out["text"].startswith("Still wrong: a new cart")
    assert panel("done", None, FIXES["Report3Carts"])[1]["text"] == FEATURE
    out = panel("done", None, SHIP)[1]
    assert out["end"] and out["text"] == "" and out["marks"]["FREESHIP added"]
    assert panel() == []  # over


@pytest.mark.parametrize("kind, text, worked", [("cancelled", None, True), ("error", None, True), ("done", "what does this shop do?", True),
                                                ("done", None, False)])
def test_the_panel_offers_the_same_message_when_nothing_was_done(shop, panel, kind, text, worked):
    assert panel(kind, text, worked=worked) == [{"type": "tour", "text": PROMPT}]


def test_a_failed_run_that_changed_code_is_checked(shop, panel):
    assert panel("done", None, FIXES["Report1Price"], worked=False)[1]["fixed"] == "1 of 3 fixed"


def test_only_the_runs_own_end_counts_and_only_once(shop, panel, monkeypatch):
    assert panel("error", busy=True) == [] and demo.prefill(shop) == ""  # the worker goes on
    go, starts = threading.Event(), []
    check = demo.check
    monkeypatch.setattr(demo, "check", lambda root: (starts.append(1), go.wait(10), check(root))[-1])
    got: list = []
    agent = SimpleNamespace(ui=SimpleNamespace(emit=got.append), ws=SimpleNamespace(root=shop))
    for kind in ("done", "done", "cancelled"):
        tour.finish(agent, {"type": kind})
    go.set()
    checked()
    assert starts == [1] and [e["fixed"] for e in got if "fixed" in e] == ["0 of 3 fixed"]


def test_a_typed_stop_starts_no_run(shop):
    tour.received(shop, {"text": "stop", "_stopped": True})
    assert demo.prefill(shop) == PROMPT


def test_a_check_that_cannot_run_offers_the_same_message(shop, panel, monkeypatch):
    def broken(_root):
        raise OSError("disk full")
    monkeypatch.setattr(demo, "check", broken)
    assert panel() == [{"type": "tour", "checking": True}, {"type": "tour", "text": PROMPT}]


def test_the_panels_agent_drives_the_tour(shop, tmp_path):
    from mentat import agent
    out = io.StringIO()
    a = agent.Agent(shop, "fake:1b", agent.JsonUI(inp=io.StringIO(), out=out))
    a.chat = lambda: {"role": "assistant", "content": "OK."}  # type: ignore[method-assign]
    says = [{"type": "clear"}, {"type": "task", "text": "/help me"}, {"type": "task", "text": "hi"}, {"type": "task", "text": PROMPT}, {"type": "quit"}]
    agent.json_repl(a, inp=io.StringIO("".join(json.dumps(m) + "\n" for m in says)))
    checked()
    got = [e for e in map(json.loads, out.getvalue().splitlines()) if e["type"] == "tour"]
    assert [e.get("text") for e in got[:3]] == [PROMPT, PROMPT, None]  # at the start, after "hi", then the check
    assert got[-1]["fixed"] == "0 of 3 fixed" and got[-1]["text"] == demo.prefill(shop) != PROMPT
