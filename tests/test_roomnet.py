"""The sandbox without a network of its own (roomnet.py): only the gate and this computer's servers. Nothing here leaves this computer."""
import socket
import subprocess
import sys
import threading
import time
import urllib.request

import pytest

from mentat import approvals, sietch

pytestmark = pytest.mark.skipif(not approvals.sandbox_ready() or not sietch.ROOM.enter(), reason="no usable shared room")


@pytest.fixture
def room(tmp_path, monkeypatch):
    for v in ("http_proxy", "https_proxy", "all_proxy", "no_proxy"):
        monkeypatch.delenv(v, raising=False), monkeypatch.delenv(v.upper(), raising=False)
    monkeypatch.setenv("MENTAT_NETGATE", "1")
    sietch.ROOM.end()
    trusted: list[str] = []
    monkeypatch.setattr(sietch.ROOM, "sites", {"x": lambda: trusted})

    def run(code, timeout=30):
        (tmp_path / "c.py").write_text(code)
        r = subprocess.run(approvals.sandbox_argv(f"{sys.executable} c.py", [tmp_path], tmp_path), cwd=tmp_path, capture_output=True, text=True, timeout=timeout)
        return (r.stdout + r.stderr).strip()
    run.trusted, run.at = trusted, tmp_path
    yield run
    sietch.ROOM.end()


@pytest.fixture
def server():
    s, got = socket.create_server(("127.0.0.1", 0)), []

    def serve():
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            with c:
                got.append(c.recv(4096))
                c.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nhi")
    threading.Thread(target=serve, daemon=True).start()
    yield s.getsockname()[1], got
    s.close()


def test_no_way_out_but_the_gate(room):
    out = room("""
import os, socket
print(sorted(os.listdir("/sys/class/net")) if os.path.exists("/sys/class/net") else "", os.environ["HTTPS_PROXY"][:17])
for kind, at in ((socket.SOCK_STREAM, ("192.0.2.1", 443)), (socket.SOCK_DGRAM, ("192.0.2.53", 53))):
    s = socket.socket(socket.AF_INET, kind); s.settimeout(3)
    try: s.connect(at); print("OUT")
    except OSError as e: print(e.strerror)
try: socket.getaddrinfo("example.invalid", 443); print("OUT")
except OSError: print("no name")
""")
    assert "OUT" not in out and out.count("Network is unreachable") == 2 and "no name" in out and "http://127.0.0.1:" in out, out


def test_the_gate_answers_for_a_site(room):
    ask = "import urllib.request as u\ntry: print(u.build_opener(u.ProxyHandler({'http': __import__('os').environ['HTTP_PROXY']})).open('http://grafana.corp:%d/').read())\nexcept Exception as e: print(e)"
    assert "grafana.corp:3999 is not a trusted site" in room(ask % 3999)
    room.trusted.append("grafana.corp:3999")
    assert "is not a trusted site" not in room(ask % 3999)  # it goes on to look for the name


def test_this_computers_servers_answer(room, server):
    port, got = server
    out = room(f"import urllib.request; print(urllib.request.urlopen('http://localhost:{port}/x').read())")
    assert out == "b'hi'" and got[0].startswith(b"GET /x "), out


@pytest.mark.parametrize("at", ["127.0.0.1", "::1", "0.0.0.0"])
def test_a_page_that_a_command_serves_opens_here_and_for_the_next_command(room, at):
    with socket.create_server(("127.0.0.1", 0)) as s:
        port = s.getsockname()[1]
    (room.at / "page.txt").write_text("page")
    room(f"import subprocess, sys; subprocess.Popen([sys.executable, '-m', 'http.server', '{port}', '--bind', '{at}'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)")
    for _ in range(40):
        try:
            assert urllib.request.urlopen(f"http://127.0.0.1:{port}/page.txt", timeout=5).read() == b"page"
            break
        except OSError:
            time.sleep(0.2)
    else:
        pytest.fail("the page didn't open")
    assert room(f"import urllib.request; print(urllib.request.urlopen('http://{'[::1]' if ':' in at else '127.0.0.1'}:{port}/page.txt').read())") == "b'page'"
    sietch.ROOM.end()
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), 2)


def test_without_the_switch_nothing_changes(room, monkeypatch, tmp_path):
    monkeypatch.delenv("MENTAT_NETGATE")
    sietch.ROOM.end()
    assert "None" in room("import os; print(os.environ.get('HTTPS_PROXY'))") and sietch.ROOM.net is None



def test_a_proxy_on_this_computer_is_no_way_out(room, server, monkeypatch):
    port, got = server
    monkeypatch.setenv("ALL_PROXY", f"socks5://127.0.0.1:{port}")
    out = room(f"import os, socket; print(os.environ.get('ALL_PROXY'))\ntry: socket.create_connection(('127.0.0.1', {port}), 3); print('OUT')\nexcept OSError as e: print(e.strerror)")
    assert out == "None\nConnection refused" and not got


def test_a_program_in_the_room_uses_up_nothing_here(room):
    import os
    room("")
    before = len(os.listdir("/proc/self/fd"))
    room("""
import socket, subprocess, sys
subprocess.Popen([sys.executable, "-c", "import socket, time; a=[socket.create_server(('127.0.0.1', 0)) for _ in range(300)]; time.sleep(20)"], start_new_session=True, stdout=-3, stderr=-3)
""")
    time.sleep(2)
    assert len(sietch.ROOM.net.outside) == 32 and len(os.listdir("/proc/self/fd")) < before + 150


def test_a_server_here_on_the_newer_address_only(room):
    with socket.socket(socket.AF_INET6) as s:
        s.bind(("::1", 0)), s.listen()
        port = s.getsockname()[1]
        threading.Thread(target=lambda: s.accept()[0].sendall(b"yes"), daemon=True).start()
        assert room(f"import socket; print(socket.create_connection(('::1', {port}), 5).recv(9))") == "b'yes'"


def test_only_a_proxy_on_this_computer_hides_its_port(monkeypatch):
    from mentat import roomnet
    monkeypatch.setattr(roomnet, "getproxies", lambda: {"https": "http://proxy.corp:8080", "http": "localhost:3999", "all": "socks5://[::1]:3998"})
    assert roomnet._own_proxies() == {3999, 3998}
