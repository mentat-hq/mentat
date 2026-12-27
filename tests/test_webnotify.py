"""Desktop notifications of mentat's page (src/mentat/webnotify.py), and when it sends one."""
import json
import sys

import pytest

from mentat import starter, webhost, webnotify
from mentat.webstate import State

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="mentat's page runs on Linux and WSL")
SEND = webnotify.send  # conftest takes it away from the other tests


def test_it_says_so_while_you_look_elsewhere(tmp_path, monkeypatch):
    said = []
    monkeypatch.setattr(webnotify, "send", lambda *a: said.append(a[:2]))
    host = webhost.Host([tmp_path], lambda e: None, ["true"], State(tmp_path / "state"))

    def waits(**seen):
        said.clear()
        if seen:
            host.on_message({"type": "seen", **seen})
        host._from_agent({"type": "ask", "id": 1})
        host._jobs.submit(int).result()
        return list(said)
    host._jobs._max_workers = 1  # so that the line above waits for it
    news = [(f"mentat · {tmp_path.name}", "mentat is waiting for your answer.")]
    assert waits() == news and waits(on=True) == [] and waits(on=False) == news
    host.on_message({"type": "seen", "on": True})
    host.shown = lambda: False  # its tab was closed
    assert waits() == news
    host.close()


def test_linux_and_windows_get_the_words_as_words(tmp_path, monkeypatch):
    tool, got = tmp_path / "notify-send", tmp_path / "got"
    tool.write_text(f'#!/bin/sh\nprintf "%s|" "$@" > {got}\n')
    tool.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    monkeypatch.setattr(starter, "screen", lambda: {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/x", "PATH": "/usr/bin:/bin"})
    assert SEND("--x", "a $(b)", False) and got.read_text().endswith("|--|--x|a $(b)|")
    monkeypatch.setattr(starter, "screen", dict)
    assert not SEND("t", "x", False)  # nobody is logged in
    lines = []
    monkeypatch.setattr(starter, "_powershell", lambda script, line: lines.append((script, line)) or "")
    assert SEND("a 'b'", "c", True) and json.loads(lines[0][1]) == {"title": "a 'b'", "text": "c"}
    assert '"' not in webnotify.TOAST  # they get lost on the way to Windows
