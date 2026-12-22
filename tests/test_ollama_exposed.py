"""`mentat doctor` warns when other machines can reach Ollama (#463). No Ollama needed."""

from __future__ import annotations

import argparse
import shutil
import socket
import sys

import pytest

from mentat import cli, ollama
from mentat.system import Machine

sockets = pytest.mark.skipif(not (sys.platform == "linux" or (sys.platform == "darwin" and shutil.which("lsof"))),
                             reason="needs /proc/net/tcp or lsof")
REAL_SYSTEMD_HOST = ollama._systemd_host


@pytest.fixture(autouse=True)
def isolate(monkeypatch, tmp_path):
    """The host's own Ollama and its settings don't count."""
    monkeypatch.setattr(ollama, "GATE_DROPIN", tmp_path / "no-gate.conf")
    monkeypatch.setattr(ollama, "_systemd_host", lambda: "")
    monkeypatch.setattr(ollama, "API", "http://127.0.0.1:11434")
    monkeypatch.setattr(ollama, "has_systemd", lambda: False)
    monkeypatch.delenv("OLLAMA_HOST", raising=False)


@pytest.fixture
def listen(monkeypatch):
    """A fake Ollama: a real listener on a free port, with ollama.API pointing at that port."""
    opened = []

    def start(host: str) -> int:
        try:
            s = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET)
            opened.append(s)
            s.bind((host, 0))
        except OSError as e:
            if ":" not in host:
                raise
            pytest.skip(f"no IPv6: {e}")
        s.listen()
        port = s.getsockname()[1]
        monkeypatch.setattr(ollama, "API", f"http://127.0.0.1:{port}")
        monkeypatch.setenv("OLLAMA_HOST", f"0.0.0.0:{port}")   # wide open: a quiet result proves sockets won
        return port

    yield start
    for s in opened:
        s.close()


@pytest.mark.parametrize("value,address", [
    ("", None), ("127.0.0.1", None), ("127.8.9.1:5000", None), ("localhost:11434", None),
    ("http://127.0.0.1:11434/", None), ("::1", None), ("[::1]", None), ("[::1]:11434", None),
    ("[::ffff:127.0.0.1]:11434", None), ('"127.0.0.1"', None),
    ("0.0.0.0", "0.0.0.0:11434"), (":11434", "0.0.0.0:11434"), ("::", "[::]:11434"),
    ("[::]:8080", "[::]:8080"), ("http://192.168.1.5", "192.168.1.5:80"),
    ("127.0.0.1.evil.com", "127.0.0.1.evil.com:11434"), ("localhost.evil.com:1", "localhost.evil.com:1"),
])
def test_configured_host(monkeypatch, value, address):
    monkeypatch.setattr(ollama, "_listening", lambda ports: [])
    monkeypatch.setenv("OLLAMA_HOST", value)
    assert ollama.exposed() == ([address] if address else [])


def test_service_setting_first_and_gate_port(monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(ollama, "_listening", lambda ports: asked.append(ports) or [])
    monkeypatch.setattr(ollama, "_systemd_host", lambda: "127.0.0.1:11434")
    monkeypatch.setenv("OLLAMA_HOST", "0.0.0.0:9999")
    monkeypatch.setattr(ollama, "GATE_DROPIN", tmp_path)
    assert ollama.exposed() == [] and asked == [{11434, 11433}]  # the shell's 0.0.0.0 loses


@pytest.mark.parametrize("out,host", [
    ('LoadState=loaded\nEnvironment="OLLAMA_X=a b" OLLAMA_HOST=0.0.0.0:11434\n', "0.0.0.0:11434"),
    ("LoadState=loaded\nEnvironment=\n", "127.0.0.1"),   # unset in the service: Ollama's default, not the shell's
    ("LoadState=not-found\nEnvironment=\n", ""),
])
def test_systemd_host(monkeypatch, out, host):
    monkeypatch.setattr(ollama, "_systemd_host", REAL_SYSTEMD_HOST)
    monkeypatch.setattr(ollama.subprocess, "run", lambda *a, **k: argparse.Namespace(stdout=out))
    assert ollama._systemd_host() == host


@sockets
def test_ollama_on_another_port_is_found_behind_a_local_forward(listen, monkeypatch):
    port, local = listen("0.0.0.0"), listen("127.0.0.1")   # API now points at the second one
    monkeypatch.setenv("OLLAMA_HOST", f"0.0.0.0:{port}")
    assert port != local and ollama.exposed() == [f"0.0.0.0:{port}"]


def test_parse_proc():
    head = "  sl  local_address rem_address   st\n"
    v4 = head + ("   0: 0100007F:2CAA 00000000:0000 0A\n"
                 "   1: 0501A8C0:2CAA 00000000:0000 0A\n"
                 "   2: 00000000:2CAA 0100007F:D431 01\n"  # a connection, not a listener
                 "   3: 00000000:0016 00000000:0000 0A\n"  # another port
                 "junk\n")
    v6 = head + "".join(f"   0: {a}:2CAA {'0' * 32}:0000 0A\n" for a in (
        "00000000000000000000000001000000", "0000000000000000FFFF00000100007F", "0" * 32))
    assert ollama._parse_proc(v4, {11434}) == [("127.0.0.1", 11434), ("192.168.1.5", 11434)]
    hosts = [h for h, _ in ollama._parse_proc(v6, {11434})]
    assert [ollama._loopback(h) for h in hosts] == [True, True, False]
    assert hosts[0] == "::1" and hosts[2] == "::"


@sockets
@pytest.mark.parametrize("host,flagged", [("0.0.0.0", True), ("127.0.0.1", False), ("::", True), ("::1", False)])
def test_real_listener_and_doctor(listen, monkeypatch, capsys, host, flagged):
    port = listen(host)
    address = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
    assert ollama.exposed() == ([address] if flagged else [])
    for name, value in (("installed", True), ("running", True), ("read_dropin", None), ("local_models", ["m"])):
        monkeypatch.setattr(ollama, name, lambda value=value: value)
    monkeypatch.setattr(cli, "detect", lambda: Machine("linux", None, None, 32))
    monkeypatch.setattr(cli.vscode, "find_code", lambda os_name: None)
    monkeypatch.setattr(cli.offline, "is_on", lambda: False)
    monkeypatch.setattr(cli, "_doctor_mcp", lambda path: None)
    assert cli.cmd_doctor(argparse.Namespace(speed=False, fix=False)) == int(flagged)
    out = capsys.readouterr().out
    if flagged:
        assert f"[fail] Other machines can reach Ollama at {address}." in out
        assert f"set OLLAMA_HOST=127.0.0.1:{port} where Ollama is started" in out and "1 problem(s) found." in out
    else:
        assert "ther machines" not in out and "All good." in out
