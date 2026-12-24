"""Keys typed while a run works must not answer its next question before the person has seen it."""
import io
import os
import sys
import threading
import time

import pytest

from mentat.agent import TerminalUI
from mentat.working import WorkingUI

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="no pty on Windows")


@pytest.fixture
def keyboard(monkeypatch):
    import pty
    master, slave = pty.openpty()
    with os.fdopen(slave, "r") as tty:
        monkeypatch.setattr(sys, "stdin", tty)
        yield lambda keys: os.write(master, keys)
        os.close(master)


def asked(ui, question, keyboard, monkeypatch, answer: bytes, sign: str):
    """The result of question(), with `answer` typed once `sign` is on the screen."""
    screen, out = io.StringIO(), []
    monkeypatch.setattr(ui, "_side", lambda: screen)
    t = threading.Thread(target=lambda: out.append(question()), daemon=True)
    t.start()
    end = time.monotonic() + 10
    while sign not in screen.getvalue() and time.monotonic() < end:
        time.sleep(0.01)
    keyboard(answer)
    t.join(10)
    return out


@pytest.mark.parametrize("ui_class", [TerminalUI, WorkingUI])
@pytest.mark.parametrize("ahead, answer, allowed", [(b"y\n", b"n\n", False), (b"also add a test\n", b"y\n", True),
                                                    (b"y", b"\n", False)])
def test_an_approval_waits_for_an_answer_typed_after_it(keyboard, monkeypatch, ui_class, ahead, answer, allowed):
    ui = ui_class(color=False)
    keyboard(ahead)
    assert asked(ui, lambda: ui._yes("Allow this command?"), keyboard, monkeypatch, answer, "[y/N]") == [allowed]


def test_the_models_question_too_but_the_chats_own_prompt_keeps_a_message_typed_early(keyboard, monkeypatch):
    ui = TerminalUI(color=False)
    keyboard(b"early\n")
    assert asked(ui, lambda: ui.ask("Which name?"), keyboard, monkeypatch, b"late\n", "> ") == ["late"]
    keyboard(b"next message\n")
    assert ui._input("edit> ", fresh=False) == "next message"
