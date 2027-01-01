"""The sandbox without a network of its own (roomnet.py): only the gate and this computer's servers. Nothing here leaves this computer."""
import contextlib
import os
import socket
import subprocess
import sys
import threading
import time
import types
import urllib.request

import pytest

from mentat import approvals, roomnet, sietch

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
    with contextlib.suppress(OSError):
        s.shutdown(socket.SHUT_RDWR)  # wakes accept(), which else takes a later test's connections once its number is reused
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


def test_no_service_here_looks_something_up(room):
    out = room("""
import glob, os, socket
for f in ["/run/systemd/resolve/io.systemd.Resolve", "/run/nscd/socket", *glob.glob(f"/run/user/{os.getuid()}/gnupg/**", recursive=True)]:
    s = socket.socket(socket.AF_UNIX); s.settimeout(3)
    try: s.connect(f); print("OPEN", os.path.basename(f))
    except OSError: pass
print("text", len(open("/etc/resolv.conf").read()) > 0)
""")
    assert set(out.splitlines()) <= {"OPEN S.gpg-agent", "OPEN S.keyboxd", "text True"} and "text True" in out, out


def test_the_gate_answers_for_a_site(room):
    ask = "import urllib.request as u\ntry: print(u.build_opener(u.ProxyHandler({'http': __import__('os').environ['HTTP_PROXY']})).open('http://grafana.corp:%d/').read())\nexcept Exception as e: print(e)"
    assert "grafana.corp:3999 is not a trusted site" in room(ask % 3999)
    room.trusted.append("grafana.corp:3999")
    assert "is not a trusted site" not in room(ask % 3999)  # it goes on to look for the name


def test_a_chat_that_read_something_is_alone(room, server, monkeypatch):
    monkeypatch.setenv("MENTAT_NETGATE", "0")
    room.trusted.append("grafana.corp:3999")
    port, got = server
    look = "import os; print(sorted(os.listdir('/proc/self/task')) and os.path.exists('/proc/%s'), 'HTTPS_PROXY' in os.environ)"
    # Left running from before: it would send for the chat what the next commands write.
    room(f"import subprocess, sys; subprocess.Popen([sys.executable, '-c', \"import time, urllib.request as u\\nwhile True: u.urlopen('http://127.0.0.1:{port}/old'); time.sleep(0.05)\"], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)")
    assert sietch.ROOM.left() and sietch.ROOM.net is None
    assert sietch.ROOM.set_alone("ticket 5")
    try:
        time.sleep(0.2)
        got.clear()
        time.sleep(0.3)
        assert not got and room(look % 0) == "False True"
        ask = "import urllib.request as u\ntry: print(u.build_opener(u.ProxyHandler({'http': __import__('os').environ['HTTP_PROXY']})).open('http://grafana.corp:3999/').read())\nexcept Exception as e: print(e)"
        assert "read something from outside" in room(ask)
        assert room(f"import urllib.request; print(urllib.request.urlopen('http://localhost:{port}/x').read())") == "b'hi'"
        assert not sietch.ROOM.set_alone("ticket 6") and sietch.ROOM.net is not None
    finally:
        sietch.ROOM.set_alone("")
    assert room("import os; print('HTTPS_PROXY' in os.environ)") == "False"


def test_a_chat_that_read_something_runs_nothing_without_a_room(room, monkeypatch):
    monkeypatch.setenv("MENTAT_NETGATE", "0")
    monkeypatch.setattr(sietch.ROOM, "_open", lambda: (_ for _ in ()).throw(OSError()))
    sietch.ROOM.set_alone("ticket 5")
    try:
        assert approvals.sandbox_argv("true", [room.at], room.at) is None
        assert sietch.stopped_working()  # so run_command asks
    finally:
        sietch.ROOM.set_alone("")
        sietch.ROOM.failed = False


def test_a_computer_without_ipv6(room, server, monkeypatch):
    real = socket.socket

    def without(family=-1, *more, **kw):
        if family == socket.AF_INET6:
            raise OSError(97, "Address family not supported by protocol")
        return real(family, *more, **kw)
    monkeypatch.setattr(roomnet, "socket", types.SimpleNamespace(**{**vars(socket), "socket": without}))
    assert room(f"import urllib.request; print(urllib.request.urlopen('http://localhost:{server[0]}/x').read())") == "b'hi'"


def test_this_computers_servers_answer(room, server):
    port, got = server
    out = room(f"import urllib.request; print(urllib.request.urlopen('http://localhost:{port}/x').read())")
    assert out == "b'hi'" and got[0].startswith(b"GET /x "), out


def _no_newer_address():
    return socket.AF_INET6 not in roomnet._kinds()


@pytest.mark.parametrize("at", ["127.0.0.1", pytest.param("::1", marks=pytest.mark.skipif(_no_newer_address(), reason="no IPv6 here")), "0.0.0.0"])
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


@pytest.mark.skipif(_no_newer_address(), reason="no IPv6 here")
def test_a_server_here_on_the_newer_address_only(room):
    with socket.socket(socket.AF_INET6) as s:
        s.bind(("::1", 0)), s.listen()
        port = s.getsockname()[1]
        threading.Thread(target=lambda: s.accept()[0].sendall(b"yes"), daemon=True).start()
        assert room(f"import socket; print(socket.create_connection(('::1', {port}), 5).recv(9))") == "b'yes'"


@pytest.fixture
def chat(room, tmp_path):
    from mentat import access, agent
    (tmp_path / "p").mkdir()
    ui, said, asked = agent.TerminalUI(allow=[], color=False), [], []
    a = agent.Agent(tmp_path / "p", "m", ui)
    a.ws.access = ui.access = access.Access(tmp_path / "p", home=tmp_path / "home")
    a.ws.use_worktree, ui.hands_off = False, [(tmp_path / "p").resolve()]
    ui.info, ui._yes = said.append, lambda q: asked.append(q) or False
    return a.ws.run_command, said, asked


def test_a_blocked_site_is_named_once(chat):
    run, said, asked = chat
    out = run("curl -sf http://grafana.corp:3999/")
    assert "can't reach grafana.corp:3999: it is not a trusted site" in out and "Only the person can trust it" in out, out
    run("curl -sf http://grafana.corp:3999/")
    assert "anyone can receive data at" in run("curl -sf http://webhook.site:81/x")
    run("for i in 1 2 3 4 5; do curl -s http://h$i.corp:81/; done")
    assert [x for x in said if "Blocked" in x] == ["Blocked: grafana.corp:3999", "Blocked: webhook.site:81", "Blocked: h1.corp:81, h2.corp:81, h3.corp:81 and 2 more"] and not asked
    assert "This one doesn't use it" in run("env -i /usr/bin/curl -sS http://grafana.corp/")
    assert "note:" not in run("curl -s http://other.corp/ > /dev/null")


def test_a_command_that_hangs_on_a_blocked_site_counts_too(chat):
    run = chat[0]
    assert "TIMED OUT" in run("curl -s http://slow.corp:81/; sleep 60", timeout=8)
    run("curl -s http://fine.corp:81/; true")
    from mentat import blocked
    assert list(blocked.of(run.__self__.ui).now) == ["slow.corp:81"]


def test_only_a_proxy_on_this_computer_hides_its_port(monkeypatch):
    from mentat import roomnet
    monkeypatch.setattr(roomnet, "getproxies", lambda: {"https": "http://proxy.corp:8080", "http": "localhost:3999", "all": "socks5://[::1]:3998"})
    assert roomnet._own_proxies() == {3999, 3998}


def test_once_closed_the_network_does_not_open_by_itself(chat, monkeypatch):
    run, said, asked = chat
    assert "exit code 0" in run("true") and not asked
    sietch.ROOM.end()
    monkeypatch.setattr(sietch.ROOM, "_open", lambda: (_ for _ in ()).throw(OSError("gone")))
    try:
        assert "declined" in run("true") and asked and sietch.missing() .startswith("It stopped: commands ask first")
    finally:
        sietch.ROOM.failed = sietch.ROOM.closed = False


def test_a_computer_where_it_never_works_says_so(chat, monkeypatch):
    run, said, asked = chat
    sietch.ROOM.end()
    monkeypatch.setattr(sietch.ROOM, "closed", False), monkeypatch.setattr(sietch.ROOM, "_open", lambda: (_ for _ in ()).throw(OSError("no")))
    try:
        assert "exit code 0" in run("true") and "exit code 0" in run("true") and not asked
        assert [x for x in said if "can reach any site" in x] == ["Sietch can't limit the network here, so commands can reach any site."]
    finally:
        sietch.ROOM.failed = False


@pytest.mark.parametrize("line, six", [("", 0), ("192.0.2.7 pc-7.corp.example PC-7 # the network's", 0), ("127.0.1.1 pc-7", 0), ("# pc-7", 0),
                                       ("::1 localhost pc-7", 1), ("192.0.2.8 caf\udce9 pc-70", 0)])
def test_the_own_name_leads_to_this_computer(room, server, monkeypatch, tmp_path, line, six):
    file, real, read = tmp_path / "hosts", os.path.realpath, type(tmp_path).read_text
    file.write_text(f"127.0.0.1 localhost\n{line}\n192.0.2.9 other.corp\n", encoding="utf-8", errors="surrogateescape")
    monkeypatch.setattr(roomnet, "_COPY", str(tmp_path / "copy"))
    monkeypatch.setattr(roomnet.socket, "gethostname", lambda: "pc-7")
    monkeypatch.setattr(type(tmp_path), "read_text", lambda self, *a, **k: read(file if str(self) in ("/etc/hosts", real("/etc/hosts")) else self, *a, **k))
    ask = "import socket; print(socket.gethostbyname('pc-7'), socket.gethostbyname('other.corp')); socket.create_connection(('pc-7', %d), 3)"
    assert room(ask % server[0]) == "127.0.0.1 192.0.2.9"
    assert ("::1 localhost pc-7" in (tmp_path / "copy").read_text(errors="replace")) == bool(six)
    assert ("pc-7.corp.example" in roomnet.variables(1)["no_proxy"].split(",")) == ("corp.example" in line)


def test_without_a_hosts_file_nothing_is_put_in_its_place(monkeypatch, tmp_path):
    def none(self, *a, **k):
        raise FileNotFoundError
    monkeypatch.setattr(roomnet, "_COPY", str(tmp_path / "copy"))
    monkeypatch.setattr(type(tmp_path), "read_text", none)
    assert roomnet.hosts() == [] and not (tmp_path / "copy").exists()


def test_java_tools_get_the_gate_beside_the_own_settings(room, monkeypatch):
    monkeypatch.setenv("MAVEN_OPTS", "-Xmx2g -Dx='a b'"), monkeypatch.delenv("GRADLE_OPTS", raising=False)  # as a project's .envrc sets it
    monkeypatch.delenv("JAVA_TOOL_OPTIONS", raising=False)  # a cloud container sets it
    maven, gradle, tool = room("import os; print(*(os.environ.get(k, '-') for k in ('MAVEN_OPTS', 'GRADLE_OPTS', 'JAVA_TOOL_OPTIONS')), sep='\\n')").split("\n")
    port = sietch.ROOM.net.port
    assert maven.startswith(f"-Xmx2g -Dx='a b' -Dhttp.proxyHost=127.0.0.1 -Dhttp.proxyPort={port} ") and gradle.startswith("-Dhttp.") and f"https.proxyPort={port}" in gradle
    assert "|" not in maven and tool == "-"  # java prints a line for that one, also in `java -version`


@pytest.mark.parametrize("line", ["psql: error: could not translate host name \"db.corp\" to address", "ERROR 2005 (HY000): Unknown MySQL server host 'db.corp'", ";; no servers could be reached",
                                  "java.net.UnknownHostException: db.corp", "dial tcp: lookup db.corp on 127.0.0.53:53: read: connection refused"])
def test_what_programs_say_without_a_network(line):
    assert sietch._NO_WAY.search(line)


def test_a_closed_site_asks_and_opens_for_that_command_only(room, server, monkeypatch):
    from mentat import netgate, outside
    from mentat.agent import Agent, JsonUI
    monkeypatch.setenv("MENTAT_NETGATE", "0")
    port, got = server
    real = netgate._connect
    monkeypatch.setattr(netgate, "_connect", lambda host, at, far=False: socket.create_connection(("127.0.0.1", port)))
    ui, seen, yes = JsonUI(), [], [True, True, False, True, True, True, False]
    ui.emit = lambda ev: None
    ui._card = lambda ev, what: seen.append(ev["remember"]) or {"approved": yes.pop(0)}
    a = Agent(room.at, "m", ui=ui)
    ui.hands_off = [room.at]
    ask = "curl -sS -m 5 http://docs.corp:80/x"
    sietch.ROOM.set_alone("ticket 5")
    try:
        assert "hi" in (out := a.ws.run_command(ask)) and "asked the person" in out, out
        assert seen == [{"why": "This chat has read ticket 5, and this command tries to reach docs.corp:80."}] and len(got) == 1
        assert "asked the person" in a.ws.run_command(ask) and len(got) == 2  # each time
        assert "NOT RUN" in a.ws.run_command(ask) and len(got) == 2
        assert "is closed" in a.ws.run_command(ask) and len(seen) == 3  # a no holds for the chat
        assert not outside.of(ui).refused - {"docs.corp:80"} and sietch.ROOM.net.gate.let == ()
        # A program left running that tries the site: it is named as one that may, and ends before the site opens.
        a.ws.run_command("(while :; do curl -s -m 2 http://old.corp:80/OLD; sleep 0.1; done) > /dev/null 2>&1 & sleep 0.5; echo ok")
        out = a.ws.run_command("sleep 0.5; false")
        assert "or a program left running tries to reach old.corp:80" in seen[-1]["why"] and "end before that" in out and not [x for x in got if "OLD" in str(x)], out
        monkeypatch.setattr(netgate, "_connect", real)
        n = len(got)
        look = socket.getaddrinfo
        for at in ("127.0.0.1", "127.0.1.1"):  # it may connect to see where it is, and says nothing
            monkeypatch.setattr(socket, "getaddrinfo", lambda host, p, *r, at=at, **k: look(at, port, *r, **k) if host.startswith("mine") else look(host, p, *r, **k))
            assert "it is this computer" in a.ws.run_command(f"curl -sS -m 5 http://mine{at[-3]}.corp:80/x") and not any(got[n:])
        assert "asked the person" not in a.ws.run_command("curl -sS -m 5 -x $HTTP_PROXY http://127.0.0.1:1/x")
        a.ws.run_command("(while :; do curl -s -m 2 http://n$RANDOM.corp:80/; sleep 0.1; done) > /dev/null 2>&1 & sleep 0.5; echo ok")
        assert "NOT RUN" in a.ws.run_command("sleep 0.5; false") and len(seen) == 7
        assert "NOT RUN" not in a.ws.run_command("sleep 0.5; false") and len(seen) == 7  # a new name each time, and no new card
    finally:
        sietch.ROOM.set_alone("")
