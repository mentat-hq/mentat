"""/paste: reading a picture from the clipboard, with stand-in clipboard programs on PATH."""
import base64
from pathlib import Path
from types import SimpleNamespace

import pytest

from mentat import agent, pictures
from test_agent import FakeUI

PNG = b"\x89PNG\r\n\x1a\nrest"


EDIT = SimpleNamespace(mode="edit", label=lambda: "edit mode")  # stands in for modes.Switch


@pytest.fixture
def desktop(tmp_path: Path, monkeypatch):
    """An X11 desktop with nothing installed; the returned function adds a program."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    monkeypatch.setenv("PATH", str(bin_))
    monkeypatch.setenv("DISPLAY", ":0")
    for name in ("WAYLAND_DISPLAY", "WSL_DISTRO_NAME"):
        monkeypatch.delenv(name, raising=False)

    def add(name: str, body: str) -> None:
        (bin_ / name).write_text(f"#!/bin/sh\n{body}\n")
        (bin_ / name).chmod(0o755)
    (tmp_path / "pic.png").write_bytes(PNG)
    add.png = f"exec /bin/cat '{tmp_path / 'pic.png'}'"
    return add


def test_picture_from_a_linux_clipboard(desktop):
    desktop("xclip", desktop.png)
    assert pictures.from_clipboard() == (base64.b64encode(PNG).decode(), "")


@pytest.mark.parametrize("env, tool, package", [("DISPLAY", "xclip", "xclip"),
                                                ("WAYLAND_DISPLAY", "wl-paste", "wl-clipboard")])
def test_missing_tool_is_named(desktop, monkeypatch, env, tool, package):
    monkeypatch.setenv(env, "0")
    b64, why = pictures.from_clipboard()
    assert b64 is None and f"{tool} is missing" in why and package in why


def test_no_desktop_and_no_picture_say_so(desktop, monkeypatch):
    desktop("xclip", "exit 1")
    assert pictures.from_clipboard() == (None, "no image found in clipboard")
    monkeypatch.delenv("DISPLAY")
    assert "no clipboard here" in pictures.from_clipboard()[1]


def test_slow_clipboard_does_not_end_the_chat(desktop, monkeypatch, tmp_path):
    monkeypatch.setattr(pictures, "TOOL_S", 0.2)
    desktop("xclip", "exec /bin/sleep 30")
    ui = FakeUI()
    a = agent.Agent(tmp_path, "m", ui)
    assert agent.repl(a, first_task="/paste", once=True) == 0
    assert any("didn't answer" in m for m in ui.messages)


@pytest.mark.parametrize("powershell", ["exit 0", "exit 1", "exec /bin/sleep 30"])
def test_wsl_falls_back_to_the_linux_clipboard(desktop, monkeypatch, powershell):
    monkeypatch.setattr(pictures, "POWERSHELL_S", 0.2)
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu")
    desktop("powershell.exe", powershell)
    desktop("wl-paste", desktop.png)
    assert pictures.from_clipboard()[0] == base64.b64encode(PNG).decode()


def test_wsl_picture_and_empty_clipboard(desktop, monkeypatch):
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu")
    desktop("powershell.exe", "echo iVBORw0KGgo=")
    assert pictures.from_clipboard() == ("iVBORw0KGgo=", "")
    desktop("powershell.exe", "exit 0")  # Windows answered: no advice about Linux tools
    assert pictures.from_clipboard() == (None, "no image found in clipboard")


def test_wsl_powershell_errors_are_survived(desktop, monkeypatch):
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu")
    for body in ("printf '\\201' >&2; exit 1", "echo not a picture; exit 1"):  # \201: not UTF-8
        desktop("powershell.exe", body)
        assert "PowerShell is missing or failed" in pictures.from_clipboard()[1]


# ---------- a picture file, as a tag in the box ----------

@pytest.fixture
def typed(tmp_path):
    """Run keys through the real input box; returns (the message, the pictures sent with it)."""
    import threading

    from prompt_toolkit.application import create_app_session
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput

    from mentat import tui

    def run(keys: str, prefill: str = "", wait_for: str = ""):
        with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
            box = tui.InputBox(EDIT, "", None, root=tmp_path)
            box.typed = prefill
            if wait_for:  # Enter only once the clipboard's answer is in the box
                buf = box.session.default_buffer
                buf.on_text_changed += lambda _: wait_for in buf.text and pipe.send_text("\r")
                pipe.send_text(keys)
                guard = threading.Timer(10, lambda: pipe.send_text("\x03\x03\x03"))  # fail, don't hang
                guard.start()
            else:
                pipe.send_text(keys + "\r")
            try:
                text = box.read()
            finally:
                if wait_for:
                    guard.cancel()
            return text, box.pictures.of(text)
    return run


def paste(text: str) -> str:
    return f"\x1b[200~{text}\x1b[201~"


B64 = base64.b64encode(PNG).decode()


@pytest.mark.parametrize("form", ["{p}", "'{p}'", '"{p}"', "{esc}", "file://{url}", "my #1 pic.png", " {p}\r\n"])
def test_a_pasted_picture_path_becomes_a_tag(typed, tmp_path, form):
    p = tmp_path / "my #1 pic.png"
    p.write_bytes(PNG)
    text = form.format(p=p, esc=str(p).replace(" ", "\\ ").replace("#", "\\#"), url=p.as_uri()[7:])
    assert typed("look at " + paste(text)) == ("look at [Image #1]", [B64])


def test_other_pastes_stay_text(typed, tmp_path):
    (tmp_path / "a.png").write_bytes(PNG)
    (tmp_path / "notes.png").write_text("BMW notes, not a picture")
    for text in ("see a.png", "a.png\na.png", "gone.png", "notes.png", str(tmp_path), "x" * 5000, "a\0b", "C:\\x.png"):
        assert typed(paste(text)) == (text, None)
    assert typed("/add-folder " + paste("a.png")) == ("/add-folder a.png", None)


def test_backspace_removes_the_tag_and_gives_the_path_back(typed, tmp_path):
    (tmp_path / "a.png").write_bytes(PNG)
    assert typed("fix " + paste("a.png") + "\x7f") == ("fix a.png", None)
    assert typed("fix [Image #7]\x7f") == ("fix [Image #7", None)  # typed by hand: no picture behind it
    assert typed("abcdef" + "\x1b[1;2D" * 3 + "\x7f") == ("abc", None)  # a selection still goes


def test_a_tag_from_an_earlier_chat_never_gets_a_new_picture(tmp_path):
    history = tmp_path / "history"
    history.write_text("\n# 2026-12-23\n+what is [Image #3]\n")
    tray = pictures.Tray(tmp_path, history)
    assert tray.add(B64) == "[Image #4]"
    assert tray.of("what is [Image #3]") is None


def test_only_the_tags_left_are_sent_in_order(typed, tmp_path):
    (tmp_path / "a.png").write_bytes(PNG)
    (tmp_path / "b.jpg").write_bytes(b"\xff\xd8\xffb")
    assert typed(paste("a.png") + "\x7f" + "\x7f" * 5 + paste("b.jpg") + paste("a.png")) == (
        "[Image #2][Image #3]", [base64.b64encode(b"\xff\xd8\xffb").decode(), B64])


def test_windows_path_goes_through_wslpath(desktop, typed, tmp_path):
    desktop("wslpath", f"echo '{tmp_path / 'pic.png'}'")
    assert typed(paste("C:\\Users\\me\\pic.png")) == ("[Image #1]", [B64])


def test_bare_paste_command_puts_the_tag_in_the_next_message(monkeypatch):
    monkeypatch.setattr(pictures, "from_clipboard", lambda: (B64, ""))
    box = SimpleNamespace(typed="", pictures=pictures.Tray())
    assert pictures.paste_command(FakeUI(), box, "") is None
    assert box.typed == "[Image #1]" and box.pictures.of(box.typed) == [B64]
    assert pictures.paste_command(FakeUI(), box, "why?") == B64


def test_the_chat_sends_the_tagged_pictures(monkeypatch, tmp_path):
    from mentat import tui
    (tmp_path / "a.png").write_bytes(PNG)
    a = agent.Agent(tmp_path, "m", FakeUI())
    a.chat = lambda: {"role": "assistant", "content": "ok"}
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr("sys.stdout.isatty", lambda: True, raising=False)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setattr(tui, "history_file", lambda: tmp_path / "history")
    replies = iter(["what is [Image #1]", "/exit"])
    monkeypatch.setattr(tui.InputBox, "read", lambda box: (box.pictures.paste("a.png"), next(replies))[1])
    assert agent.repl(a) == 0
    sent = [m for m in a.messages if m["role"] == "user"]
    assert sent[0]["images"] == [B64] and "[Image #1]" in sent[0]["content"]


# Windows Terminal 1.23 sends "\x1bv" for Alt+V, and nothing for Ctrl+V with only a picture (wsl_terminal_check.ps1)
@pytest.mark.parametrize("key", ["\x16", "\x1bv", paste("")])
def test_paste_keys_attach_the_clipboard_picture_else_its_text(typed, monkeypatch, key):
    monkeypatch.setattr(pictures, "from_clipboard", lambda: (B64, ""))
    assert typed("see " + key, wait_for="]") == ("see [Image #1]", [B64])
    monkeypatch.setattr(pictures, "from_clipboard", lambda: (None, "no image"))
    monkeypatch.setattr(pictures, "clipboard_text", lambda: "one\r\ntwo")
    assert typed("see " + key, wait_for="two") == ("see one\ntwo", None)


@pytest.fixture
def slow_box(monkeypatch, tmp_path):
    """The real box with a clipboard that answers when told to; `when` runs a step once the box gets there."""
    import threading

    from prompt_toolkit.application import create_app_session
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput

    from mentat import tui
    go, reads = threading.Event(), []
    monkeypatch.setattr(pictures, "from_clipboard", lambda: (reads.append(1), go.wait(5), (B64, ""))[2])
    with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
        box = tui.InputBox(EDIT, "", None, root=tmp_path)
        guard = threading.Timer(10, lambda: pipe.send_text("\x03\x03\x03"))  # fail, don't hang
        guard.start()
        yield SimpleNamespace(box=box, pipe=pipe, go=go, reads=reads)
        guard.cancel()


def test_enter_while_the_clipboard_is_read_sends_with_the_picture(slow_box):
    slow_box.box.session.default_buffer.on_text_changed += lambda b: b.text == "what is this " and slow_box.go.set()
    slow_box.pipe.send_text("\x16\rwhat is this ")
    text = slow_box.box.read()
    assert text == "what is this [Image #1]" and slow_box.box.pictures.of(text) == [B64]


def test_ctrl_c_drops_a_clipboard_read(slow_box):
    import threading
    slow_box.pipe.send_text("\x16\x03delete the temp files")

    def typed_all(b):
        if b.text == "delete the temp files":
            slow_box.go.set()
            threading.Timer(0.3, lambda: slow_box.pipe.send_text("\r")).start()  # time for a late answer to land
    slow_box.box.session.default_buffer.on_text_changed += typed_all
    assert slow_box.box.read() == "delete the temp files" and slow_box.reads == [1]


def test_clipboard_text(desktop, monkeypatch):
    assert pictures.clipboard_text() == ""
    desktop("xclip", "printf 'gr\\303\\274n'")
    assert pictures.clipboard_text() == "gr\u00fcn"
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu")
    desktop("powershell.exe", "printf windows")
    assert pictures.clipboard_text() == "windows"


def test_a_long_note_takes_the_place_of_the_model_name(monkeypatch):
    from mentat import tui
    box = tui.InputBox(EDIT, "gemma4:12b", None)
    monkeypatch.setattr(box, "_width", lambda: 64)
    box.note = "wl-paste is missing: install wl-clipboard"
    line = "".join(t for _, t in box._toolbar()[1:])
    assert box.note in line and "gemma4" not in line and len(line) <= 65
