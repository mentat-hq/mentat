"""/copy, /quote and /edit in the terminal chat (#674)."""
import base64
import sys

import pytest

from mentat import agent, guards, msgcmds, tui


@pytest.fixture
def chat(tmp_path, monkeypatch):
    """The terminal chat with its box and its model replaced: chat(lines) types them, answers are "answer N"."""
    ui = agent.TerminalUI(allow=[], auto_edit=True, color=False)
    a = agent.Agent(tmp_path, "m", ui, enable_mcp=False, incognito=True)
    a.sent, a.offered, a.infos, a.printed = [], [], [], []

    def run(task, images=None):
        a.checkpoints.append((len(a.messages), len(a.ws.undo)))
        a.sent.append(task)
        a.messages += [{"role": "user", "content": task}]
        a.ws.write_file("a.txt", f"{len(a.sent)}\n")
        a.messages += [{"role": "assistant", "content": f"answer {len(a.sent)}\nmore"}]

    class Box:
        def __init__(self, *args, **kw):
            self.typed = ""
            self.pictures = type("P", (), {"of": lambda self, text: None})()

        def read(self):
            a.offered.append(self.typed)
            self.typed = ""
            if not a.lines:
                raise EOFError
            return a.lines.pop(0)

    def go(*lines):
        a.lines = list(lines)
        agent.repl(a)
        return a
    monkeypatch.setattr(a, "run", run)
    monkeypatch.setattr(ui, "info", a.infos.append)
    monkeypatch.setattr(tui, "InputBox", Box)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(msgcmds.shutil, "which", lambda name: None)
    monkeypatch.setattr(msgcmds, "print", lambda text, **kw: a.printed.append(text), raising=False)
    monkeypatch.setenv("TERM", "xterm")
    return go


def test_copy_takes_the_last_answer(chat):
    a = chat("/copy", "one", "/copy")
    want = base64.b64encode(a.messages[-1]["content"].encode()).decode()
    assert a.infos[0] == "no answer to copy yet" and "your terminal's clipboard" in a.infos[1]
    assert f"\033]52;c;{want}\a" in "".join(a.printed) and len(a.sent) == 1


def test_the_desktops_own_tool_comes_first(monkeypatch):
    ran = []
    monkeypatch.setattr(msgcmds.shutil, "which", lambda name: name if name == "xclip" else None)
    monkeypatch.setattr(msgcmds.subprocess, "run", lambda tool, **kw: ran.append((tool[0], kw["input"])) or type("R", (), {"returncode": 0}))
    monkeypatch.setenv("DISPLAY", ":0")
    for name in ("WAYLAND_DISPLAY", "SSH_CONNECTION", "SSH_TTY"):
        monkeypatch.delenv(name, raising=False)
    assert msgcmds.to_clipboard("é") == "copied the last answer" and ran == [("xclip", "é".encode())]
    monkeypatch.setenv("SSH_TTY", "/dev/pts/1")   # over SSH xclip would fill the other computer's clipboard
    msgcmds.to_clipboard("é")
    assert len(ran) == 1


def test_quote_starts_the_next_message(chat):
    a = chat("/quote", "one", "/quote", "/quote why?")
    assert a.offered[3] == "> answer 1\n> more\n\n"
    assert a.sent == ["one", "> answer 1\n> more\n\nwhy?"] and a.infos == ["no answer to quote yet"]


def test_a_long_quote_is_cut(chat):
    a = chat("one")
    a.messages[-1]["content"] = "x" * 2000
    assert len(msgcmds.quote(a)) < 610 and "…" in msgcmds.quote(a)


def test_edit_takes_the_last_turn_back(chat, tmp_path):
    a = chat("one", "two", "/edit")
    assert a.offered[-1] == "two" and (tmp_path / "a.txt").read_text() == "1\n"
    assert [m["content"] for m in a.messages if m["role"] == "user"] == ["one"] and "a.txt" in a.infos[-1]
    a.checkpoints.clear()
    a = chat("/edit")
    assert a.offered[-1] == "" and "press Up" in a.infos[-1] and len(a.messages) == 3


def test_edit_gives_the_persons_own_message(chat):
    a = chat("one")
    a.messages[1]["content"] += guards.COMPACT_HEAD + "summary"   # condensed during the run
    a.messages += [{"role": "user", "content": "Your last tool call could not be read"}, {"role": "assistant", "content": "x"}]
    assert msgcmds.edit(a)[0] == "one"


def test_after_condensing_there_is_nothing_to_edit_or_quote(chat, monkeypatch):
    a = chat("one")
    monkeypatch.setattr(a, "chat", lambda *args, **kw: {"role": "assistant", "content": "summary"})
    a.compact()
    before = list(a.messages)
    assert msgcmds.edit(a)[0] == "" and a.messages == before and msgcmds.quote(a) == ""
