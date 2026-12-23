"""/paste: reading a picture from the clipboard, with stand-in clipboard programs on PATH."""
import base64
from pathlib import Path

import pytest

from mentat import agent, pictures
from test_agent import FakeUI

PNG = b"\x89PNG\r\n\x1a\nrest"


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
    assert "no desktop" in pictures.from_clipboard()[1]


def test_slow_clipboard_does_not_end_the_chat(desktop, monkeypatch, tmp_path):
    monkeypatch.setattr(pictures, "TOOL_S", 0.2)
    desktop("xclip", "exec /bin/sleep 30")
    ui = FakeUI()
    a = agent.Agent(tmp_path, "m", ui)
    assert agent.repl(a, first_task="/paste", once=True) == 0
    assert any("didn't answer in time" in m for m in ui.messages)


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
