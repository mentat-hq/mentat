"""/copy, /quote and /edit in the terminal chat (#674)."""
import base64
import sys

import pytest

from mentat import agent, guards, msgcmds


@pytest.fixture
def chat(tmp_path, monkeypatch):
    """chat(tasks) runs them with the model replaced: answers are "answer N"."""
    ui = agent.TerminalUI(allow=[], auto_edit=True, color=False)
    a = agent.Agent(tmp_path, "m", ui, enable_mcp=False, incognito=True)
    a.sent, a.printed = [], []

    def go(*tasks):
        for task in tasks:
            a.checkpoints.append((len(a.messages), len(a.ws.undo)))
            a.sent.append(task)
            a.messages += [{"role": "user", "content": task}]
            a.ws.write_file("a.txt", f"{len(a.sent)}\n")
            a.messages += [{"role": "assistant", "content": f"answer {len(a.sent)}\nmore"}]
        return a
    monkeypatch.setattr(msgcmds.shutil, "which", lambda name: None)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(msgcmds, "print", lambda text, **kw: a.printed.append(text), raising=False)
    return go


def test_copy_takes_the_last_answer(chat):
    assert msgcmds.copy(chat()) == "no answer to copy yet"
    a = chat("one")
    want = base64.b64encode(a.messages[-1]["content"].encode()).decode()
    assert "your terminal's clipboard" in msgcmds.copy(a) and f"\033]52;c;{want}\a" in "".join(a.printed)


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
    assert msgcmds.quote(chat()) == ""
    assert msgcmds.quote(chat("one")) == "> answer 1\n> more\n\n"


def test_a_long_quote_is_cut(chat):
    a = chat("one")
    a.messages[-1]["content"] = "x" * 2000
    assert len(msgcmds.quote(a)) < 610 and "…" in msgcmds.quote(a)


def test_edit_takes_the_last_turn_back(chat, tmp_path):
    a = chat("one", "two")
    typed, note = msgcmds.edit(a)
    assert typed == "two" and "a.txt" in note and (tmp_path / "a.txt").read_text() == "1\n"
    assert [m["content"] for m in a.messages if m["role"] == "user"] == ["one"]
    a.checkpoints.clear()
    typed, note = msgcmds.edit(a)
    assert typed == "" and "press Up" in note and len(a.messages) == 3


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
