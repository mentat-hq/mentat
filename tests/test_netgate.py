"""The gate for commands without a network of their own (netgate.py). All servers here are on this computer."""
import contextlib
import socket
import threading

import pytest

from mentat import netgate

SITES = ["harbor.corp:8443", "grafana.corp", "git.corp/me/app", "http.corp:80", "10.0.0.5:9000"]


@pytest.mark.parametrize("host, port, ok", [
    ("harbor.corp", 8443, True), ("harbor.corp", 443, False), ("grafana.corp", 443, True), ("grafana.corp", 80, False), ("grafana.corp", 22, False),
    ("git.corp", 443, True), ("http.corp", 80, True), ("10.0.0.5", 9000, True), ("x.grafana.corp", 443, False), ("grafana.corp.evil.example", 443, False),
    ("pypi.org", 443, True), ("pypi.org", 80, False), ("upload.pypi.org", 443, False), ("api.github.com", 443, False), ("gist.github.com", 443, False),
    ("cas-server.xethub.hf.co", 443, True), ("xethub.hf.co.evil.example", 443, False), ("evil.example", 443, False), ("127.0.0.1", 443, False)])
def test_only_trusted_sites_and_package_hosts(host, port, ok):
    assert netgate.allowed(host, port, SITES) is ok


def test_the_list_holds_no_host_that_is_for_taking_data():
    from mentat import sites
    assert not [h for h in netgate.PACKAGES if sites._OPEN.fullmatch(h)] and all(h == h.lower().strip() for h in netgate.PACKAGES)


@pytest.fixture
def gate(monkeypatch):
    for v in ("http_proxy", "https_proxy", "all_proxy", "no_proxy"):
        monkeypatch.delenv(v, raising=False), monkeypatch.delenv(v.upper(), raising=False)
    seen, server = [], socket.create_server(("127.0.0.1", 0))

    def serve():
        while True:
            try:
                c, _ = server.accept()
            except OSError:
                return
            with c:
                got = b""
                while more := c.recv(65_536):
                    got += more
                    if got.endswith(b"END"):
                        break
                seen.append(got)
                c.sendall(b"answer " + str(len(got)).encode())
    threading.Thread(target=serve, daemon=True).start()
    trusted = []
    g = netgate.Gate(socket.create_server(("127.0.0.1", 0)), lambda: trusted)
    g.port, g.seen, g.list = server.getsockname()[1], seen, trusted
    yield g
    g.close()
    with contextlib.suppress(OSError):  # macOS and Windows: not connected
        server.shutdown(socket.SHUT_RDWR)  # wakes accept(), which else takes a later test's connections once its number is reused
    server.close()


def ask(gate, *parts: bytes) -> bytes:
    with socket.create_connection(gate.listener.getsockname(), 5) as s:
        s.settimeout(5)
        out = b""
        for p in parts:
            s.sendall(p)
            if p is not parts[-1]:
                out += s.recv(4096)
        while more := s.recv(65_536):
            out += more
        return out


def test_a_tunnel_opens_once_the_site_is_trusted_and_counts_what_leaves(gate):
    first = f"CONNECT 127.0.0.1:{gate.port} HTTP/1.1\r\nHost: x\r\n\r\n".encode()
    assert ask(gate, first).startswith(b"HTTP/1.1 403 mentat: 127.0.0.1:") and not gate.seen and gate.refused[f"127.0.0.1:{gate.port}"] == 1
    gate.list.append(f"127.0.0.1:{gate.port}")  # no restart
    big = b"x" * 300_000 + b"END"
    assert ask(gate, first, big).endswith(b"answer 300003") and gate.seen == [big] and gate.sent["127.0.0.1"] == len(big)


def test_a_plain_request_goes_out_without_the_proxys_own_lines(gate):
    gate.list.append(f"127.0.0.1:{gate.port}")
    ask(gate, f"POST http://127.0.0.1:{gate.port}/a?b=1 HTTP/1.1\r\nHost: h\r\nProxy-Authorization: Basic eA==\r\nConnection: keep-alive\r\nContent-Length: 3\r\nX: y\r\n\r\nEND".encode())
    assert gate.seen == [b"POST /a?b=1 HTTP/1.1\r\nHost: h\r\nContent-Length: 3\r\nX: y\r\nConnection: close\r\n\r\nEND"]


@pytest.mark.parametrize("line", ["GET / HTTP/1.1", "CONNECT pypi.org HTTP/1.1", "CONNECT pypi.org:443@evil.example:443 HTTP/1.1", "CONNECT evil.example:443#pypi.org:443 HTTP/1.1",
                                  "GET http://grafana.corp@evil.example/ HTTP/1.1", "GET https://pypi.org/ HTTP/1.1", "GET ftp://pypi.org/ HTTP/1.1", "nonsense",
                                  "CONNECT pypi.org\\.evil.example:443 HTTP/1.1", "CONNECT pypi.org:0 HTTP/1.1", "CONNECT [::1:443 HTTP/1.1"])
def test_other_requests_are_refused(gate, monkeypatch, line):
    monkeypatch.setattr(netgate, "_connect", lambda *a: pytest.fail(f"connected to {a}"))
    assert ask(gate, line.encode() + b"\r\n\r\n").startswith(b"HTTP/1.1 403")


def test_a_name_that_leads_to_a_place_with_keys_is_not_followed(monkeypatch):
    monkeypatch.setattr(netgate, "getproxies", lambda: {})
    monkeypatch.setattr(netgate.socket, "create_connection", lambda *a: pytest.fail("connected"))
    for host, ip in (("x.corp", "169.254.169.254"), ("x.corp", "::ffff:169.254.169.254"), ("x.corp", "fd00:ec2::254"), ("x.corp", "100.100.100.200"), ("pypi.org", "192.168.1.1"), ("pypi.org", "127.0.0.1")):
        monkeypatch.setattr(netgate.socket, "getaddrinfo", lambda *a, ip=ip, **k: [(0, 0, 0, "", (ip, 443))])
        with pytest.raises(OSError, match="no address"):
            netgate._connect(host, 443)


def test_the_networks_own_proxy_is_used(monkeypatch):
    server, got = socket.create_server(("127.0.0.1", 0)), []

    def serve():
        c, _ = server.accept()
        got.append(c.recv(4096))
        c.sendall(b"HTTP/1.1 200 ok\r\n\r\n"), c.close()
    threading.Thread(target=serve, daemon=True).start()
    monkeypatch.setattr(netgate, "getproxies", lambda: {"https": f"http://u:p%40@127.0.0.1:{server.getsockname()[1]}"})
    monkeypatch.setattr(netgate, "proxy_bypass", lambda h: False)
    netgate._connect("pypi.org", 443).close()
    server.close()
    assert got[0].startswith(b"CONNECT pypi.org:443 HTTP/1.1\r\n") and b"Basic dTpwQA==" in got[0]


def test_many_at_a_time_and_a_silent_one(gate):
    gate.list.append(f"127.0.0.1:{gate.port}")
    silent = [socket.create_connection(gate.listener.getsockname()) for _ in range(20)]
    first, out = f"CONNECT 127.0.0.1:{gate.port} HTTP/1.1\r\n\r\n".encode(), []
    ts = [threading.Thread(target=lambda: out.append(ask(gate, first, b"END"))) for _ in range(20)]
    [t.start() for t in ts], [t.join(10) for t in ts], [s.close() for s in silent]
    assert len(out) == 20 and all(x.endswith(b"answer 3") for x in out)


def test_a_second_request_on_the_connection_goes_nowhere(gate):
    gate.list.append(f"127.0.0.1:{gate.port}")
    at = f"http://127.0.0.1:{gate.port}"
    ask(gate, f"POST {at}/ HTTP/1.1\r\nContent-Length: 3\r\nConnection : keep-alive\r\n\r\nENDGET http://b.corp/ HTTP/1.1\r\nAuthorization: x\r\n\r\n".encode())
    assert gate.seen == [b"POST / HTTP/1.1\r\nContent-Length: 3\r\nConnection: close\r\n\r\nEND"]
    assert ask(gate, f"POST {at}/ HTTP/1.1\r\nContent-Length: 3\r\nContent-Length: 5\r\n\r\n".encode()).startswith(b"HTTP/1.1 400")
    ask(gate, f"GET {at}/ HTTP/1.1\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\nEND".encode())
    assert b"Connection: Upgrade\r\n\r\nEND" in gate.seen[-1]


def test_the_list_of_refused_names_stays_short(gate):
    for i in range(600):
        gate._count(gate.refused, f"h{i}", 1)
    assert len(gate.refused) == 501 and gate.refused["others"] == 100


def test_what_a_yes_opened_ends_with_the_command(gate, monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as there:
        monkeypatch.setattr(netgate, "_connect", lambda *a: socket.create_connection(there.getsockname()))
        gate.open(("docs.corp:443",))
        with socket.create_connection(gate.listener.getsockname(), 5) as s:
            s.sendall(b"CONNECT docs.corp:443 HTTP/1.1\r\n\r\n")
            assert b"200" in s.recv(100)
            gate.open(())
            assert s.recv(100) == b"" and gate.let == ()


def test_this_computer_by_any_number(monkeypatch):
    assert all(map(netgate.here, ("127.2", "2130706434", "0", "[::1]", "::ffff:127.0.0.1", socket.gethostname())))
    assert not any(map(netgate.here, ("docs.corp", "198.51.100.7", "")))
    monkeypatch.setattr(netgate, "getproxies", lambda: {"https": "http://127.0.0.1:9"})  # its own proxy isn't asked for it either
    with pytest.raises(OSError, match="it is this computer"):
        netgate._connect("127.2", 443, far=True)


def test_after_outside_text_only_places_that_take_nothing_stay_open():
    for host in ("github.com", "registry.npmjs.org", "registry.yarnpkg.com", "plugins.gradle.org", "huggingface.co", "objects.githubusercontent.com", "harbor.corp"):
        assert not netgate.allowed(host, 443, None), host
    assert netgate.allowed("registry.npmjs.org", 443, []) and netgate.allowed("files.pythonhosted.org", 443, None)


def test_a_plain_request_on_443_is_refused_while_connect_and_plain_ports_work(gate, monkeypatch):
    seen = []
    with socket.create_server(("127.0.0.1", 0)) as there:
        def serve():
            while True:
                try:
                    c, _ = there.accept()
                except OSError:
                    return
                with c:
                    seen.append(c.recv(4096))
                    c.sendall(b"HTTP/1.1 200 ok\r\n\r\n")
        threading.Thread(target=serve, daemon=True).start()
        monkeypatch.setattr(netgate, "_connect", lambda *a: socket.create_connection(there.getsockname()))
        gate.list.extend(["harbor.corp", "http.corp:80"])
        for host in ("harbor.corp", "pypi.org"):
            assert ask(gate, f"GET http://{host}:443/ HTTP/1.1\r\nHost: {host}\r\n\r\n".encode()).startswith(f"HTTP/1.1 403 mentat: {host} gets no plain http".encode())
        gate.open(("harbor.corp:443",))
        assert ask(gate, b"GET http://harbor.corp:443/ HTTP/1.1\r\nHost: harbor.corp\r\n\r\n").startswith(b"HTTP/1.1 403 mentat: harbor.corp gets no plain http")
        gate.open(())
        assert not seen and not netgate.allowed("harbor.corp", 443, ["harbor.corp"], plain=True)
        gate.list.append("git.corp:22")
        assert ask(gate, b"GET http://git.corp:22/ HTTP/1.1\r\nHost: git.corp\r\n\r\n").startswith(b"HTTP/1.1 403 mentat: git.corp gets no plain http") and not seen
        assert netgate.allowed("git.corp", 22, ["git.corp:22"]) and not netgate.allowed("git.corp", 22, ["git.corp:22"], plain=True)
        assert ask(gate, b"CONNECT harbor.corp:443 HTTP/1.1\r\nHost: harbor.corp:443\r\n\r\n", b"hi").startswith(b"HTTP/1.1 200") and seen[-1] == b"hi"
        assert ask(gate, b"CONNECT pypi.org:443 HTTP/1.1\r\nHost: pypi.org:443\r\n\r\n", b"pkg").startswith(b"HTTP/1.1 200") and seen[-1] == b"pkg"
        assert ask(gate, b"GET http://http.corp/ HTTP/1.1\r\nHost: http.corp\r\n\r\n").startswith(b"HTTP/1.1 200") and seen[-1].startswith(b"GET / HTTP/1.1\r\n")
