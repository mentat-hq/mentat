"""The page's door (src/mentat/web.py): who gets in and who gets a 403."""
import hmac
import http.client
import json
import os
import socket
import struct
import shutil
import subprocess
import sys
import threading
import time

from pathlib import Path

import pytest

from mentat import basics, web

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="mentat's page runs on Linux and WSL")
ROUTES = [("GET", "/"), ("GET", "/media/a.js"), ("GET", "/none"), ("POST", "/key"), ("POST", "/send"), ("POST", "/events"), ("POST", "/proof"), ("POST", "/piece")]


def _has_six() -> bool:
    try:
        with socket.create_server(("::1", 0), family=socket.AF_INET6):
            return True
    except OSError:
        return False


HAS_SIX = _has_six()


@pytest.fixture
def door():
    got = []
    d = web.Door(lambda nonce, rules: f"<script nonce={nonce} src=/media/a.js></script>", {"a.js": b"1", "x.bin": b"2"}, got.append, ports=(0,))
    d.got = got
    yield d
    if not d._closed:
        d.close()


def ask(door, method, path, body=None, host=None, **headers):
    con = http.client.HTTPConnection("127.0.0.1", door.server_port, timeout=10)
    con.putrequest(method, path, skip_host=True)
    con.putheader("Host", host or door.name)
    if body is not None:
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        headers.setdefault("Content-Length", str(len(body)))
    for name, value in headers.items():
        con.putheader(name.replace("_", "-"), value)
    con.endheaders(body)
    return con.getresponse()


def mine(door, key=None):
    """The headers that the page itself sends."""
    return {"Origin": f"http://{door.name}", "Sec_Fetch_Site": "same-origin", **({"X_Mentat_Key": key} if key else {})}


def code_of(door):
    return door.address().partition("#")[2]


def enter(door):
    r = ask(door, "POST", "/key", {"code": code_of(door)}, **mine(door))
    assert r.status == 200
    return json.loads(r.read())["key"]


def until(ready):
    end = time.monotonic() + 10
    while not ready():
        assert time.monotonic() < end, "waited 10 s"
        time.sleep(0.01)


def test_the_page_gets_in_sends_and_receives(door):
    r = ask(door, "GET", "/", Sec_Fetch_Site="none")
    page, rules = r.read().decode(), r.headers["Content-Security-Policy"]
    nonce = page.split("nonce=")[1].split(" ")[0]
    assert r.status == 200 and f"script-src 'nonce-{nonce}'" in rules and "frame-ancestors 'none'" in rules
    assert "unsafe" not in rules.split("script-src")[1] and "connect-src 'self';" in rules
    assert r.headers["Cache-Control"] == "no-store" and r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["Cross-Origin-Opener-Policy"] == r.headers["Cross-Origin-Resource-Policy"] == "same-origin"
    assert nonce not in ask(door, "GET", "/").read().decode()
    assert ask(door, "GET", "/media/a.js", Sec_Fetch_Site="same-origin").read() == b"1"
    key = enter(door)
    stream = ask(door, "POST", "/events", b"", **mine(door, key))
    assert stream.status == 200 and stream.readline() == b"\n"
    door.publish({"hello": "\u2713\n"})
    assert json.loads(stream.readline()) == {"hello": "\u2713\n"}
    assert ask(door, "POST", "/send", {"text": "hi"}, **mine(door, key)).status == 204
    assert door.got == [{"text": "hi"}]


@pytest.mark.parametrize("method,path", ROUTES)
def test_other_websites_get_403_on_every_route_even_with_the_key(door, method, path):
    key, home = enter(door), mine(door)["Origin"]
    port = door.server_port
    for bad in ({"host": f"evil.example:{port}"},  # its name points at 127.0.0.1
                {"host": f"localhost:{port}"}, {"host": f"127.0.0.1:{port}"}, {"host": door.name.split(":")[0]},
                {"Origin": "http://evil.example"}, {"Origin": "null"}, {"Origin": f"http://127.0.0.1:{port + 1}"},
                {"Sec_Fetch_Site": "cross-site"}, {"Sec_Fetch_Site": "same-site"}):
        r = ask(door, method, path, {"code": code_of(door), "asked": "ab" * 32}, **{**mine(door, key), **bad})
        assert (r.status, r.read()) == (403, b""), bad
        assert not [h for h in r.headers if h.lower().startswith("access-control")]
    if method == "POST":  # a browser always says where a POST comes from
        assert ask(door, method, path, {"code": code_of(door), "asked": "ab" * 32}, X_Mentat_Key=key).status == 403
        assert ask(door, "OPTIONS", path, Origin=home).status == 403
    assert door.got == []


def test_the_own_page_gets_the_proof_without_sending_its_key(door):
    assert ask(door, "POST", "/proof", {"asked": "ab" * 32}, **mine(door)).status == 403  # no tab, no key
    key = enter(door)
    r = ask(door, "POST", "/proof", {"asked": "ab" * 32}, **mine(door))
    assert r.status == 200 and json.loads(r.read()) == {"proof": hmac.new(key.encode(), b"mentat page " + b"ab" * 32, "sha256").hexdigest()}


@pytest.mark.parametrize("path", ["/send", "/events", "/none", "/key"])
def test_a_local_program_without_the_key_gets_403(door, path):
    for key in (None, "", "x" * 43, "\xe9"):
        assert ask(door, "POST", path, {"code": "guess"}, **mine(door, key)).status == 403
    assert door.got == []


def test_a_header_sent_twice_is_refused(door):
    for hosts in ((door.name, "evil.example"), ("evil.example", door.name)):
        con = http.client.HTTPConnection("127.0.0.1", door.server_port, timeout=10)
        con.putrequest("GET", "/", skip_host=True)
        for host in hosts:
            con.putheader("Host", host)
        con.endheaders()
        assert con.getresponse().status == 403


def test_a_request_without_headers_is_refused(door):
    with socket.create_connection(("127.0.0.1", door.server_port), timeout=10) as s:
        s.sendall(b"GET /\r\n")
        s.shutdown(socket.SHUT_WR)
        assert b"<script" not in s.makefile("rb").read()


@pytest.mark.parametrize("method", ["PUT", "DELETE", "HEAD", "TRACE", "FOO"])
def test_other_methods_are_refused(door, method):
    r = ask(door, method, "/<b>", **mine(door, enter(door)))
    assert r.status == 403 and r.read() == b""


def test_a_code_works_once_and_not_for_long(door, monkeypatch):
    code = code_of(door)
    assert ask(door, "POST", "/key", {"code": code}, **mine(door)).status == 200
    assert ask(door, "POST", "/key", {"code": code}, **mine(door)).status == 403
    for odd in ({"code": None}, {"code": ["x"]}, {}, [], b"{", b"[" * 1000):
        assert ask(door, "POST", "/key", odd, **mine(door)).status == 403
    late = code_of(door)
    monkeypatch.setattr(web.time, "monotonic", lambda real=time.monotonic: real() + web.CODE_LIFE + 1)
    assert door.redeem(late) is None


def test_every_start_has_a_new_name_and_the_old_key_fails(door):
    key, old = enter(door), door.name
    door.close()
    again = web.Door(door.page, {}, door.got.append, ports=(door.server_port,))  # the same port, at once
    try:
        assert again.server_port == door.server_port
        assert ask(again, "GET", "/", host=old).status == 403
        assert ask(again, "POST", "/send", {"text": "old"}, **mine(again, key)).status == 403
        enter(again)
        assert ask(again, "POST", "/send", {"text": "old"}, **mine(again, key)).status == 403
    finally:
        again.close()
    assert door.got == []


def test_the_next_tab_ends_the_key_of_the_one_before(door):
    first, second = enter(door), enter(door)
    assert ask(door, "POST", "/send", {}, **mine(door, first)).status == 403
    assert ask(door, "POST", "/send", {}, **mine(door, second)).status == 204


def test_a_key_ends_some_time_after_its_tab_closed_but_not_while_it_is_open(door, monkeypatch):
    key = enter(door)
    monkeypatch.setattr(web.time, "monotonic", lambda real=time.monotonic: real() + web.KEY_LIFE + 1)
    door._tab = web.queue.Queue()
    assert door.has_key(key)
    door._tab, door._used = None, 0.0
    assert not door.has_key(key)


def test_tabless_requests_do_not_renew_a_key_after_its_tab_closed(door, monkeypatch):
    offset, real = [0.0], time.monotonic
    monkeypatch.setattr(web.time, "monotonic", lambda: real() + offset[0])
    key = enter(door)
    stream = ask(door, "POST", "/events", b"", **mine(door, key))
    assert stream.status == 200 and stream.readline() == b"\n"
    stream.close()
    until(lambda: (door.publish({"type": "ping"}), door._tab is None)[1])

    offset[0] += web.KEY_LIFE * 0.6
    assert ask(door, "POST", "/send", {"type": "draft", "text": "ping"}, **mine(door, key)).status == 204
    offset[0] += web.KEY_LIFE * 0.6
    late = ask(door, "POST", "/send", {"type": "task", "text": "after-close"}, **mine(door, key))
    assert late.status == 403 and {"type": "task", "text": "after-close"} not in door.got


def test_a_page_keeps_working_after_sleep_or_a_brief_break(door, monkeypatch):
    offset, real = [0.0], time.monotonic
    monkeypatch.setattr(web.time, "monotonic", lambda: real() + offset[0])
    key = enter(door)

    # Open longer than KEY_LIFE (e.g. overnight or after sleep), then a brief break and reload.
    s1 = ask(door, "POST", "/events", b"", **mine(door, key))
    assert s1.status == 200 and s1.readline() == b"\n"
    offset[0] += web.KEY_LIFE * 1.5
    assert ask(door, "POST", "/send", {"text": "awake"}, **mine(door, key)).status == 204
    s1.close()
    until(lambda: (door.publish({"type": "ping"}), door._tab is None)[1])
    assert ask(door, "POST", "/send", {"type": "draft", "text": "saved"}, **mine(door, key)).status == 204

    s2 = ask(door, "POST", "/events", b"", **mine(door, key))
    assert s2.status == 200 and s2.readline() == b"\n"
    offset[0] += web.KEY_LIFE * 1.5
    assert ask(door, "POST", "/send", {"text": "reconnected"}, **mine(door, key)).status == 204

    # Reopening a tab before KEY_LIFE expires keeps the key alive again.
    s2.close()
    until(lambda: (door.publish({"type": "ping"}), door._tab is None)[1])
    offset[0] += web.KEY_LIFE * 0.6
    s3 = ask(door, "POST", "/events", b"", **mine(door, key))
    assert s3.status == 200 and s3.readline() == b"\n"
    offset[0] += web.KEY_LIFE * 0.6
    assert ask(door, "POST", "/send", {"text": "still-open"}, **mine(door, key)).status == 204
    s3.close()


def test_a_port_that_another_program_has_is_left_alone(door):
    with socket.create_server(("127.0.0.1", 0)) as free:
        spare = free.getsockname()[1]
    other = web.Door(door.page, {}, print, ports=(door.server_port, spare))
    try:
        assert other.server_address[:2] == ("127.0.0.1", spare)
        with pytest.raises(web.PortsTaken, match=str(spare)):
            web.Door(door.page, {}, print, ports=(door.server_port, spare))
    finally:
        other.close()


@pytest.mark.skipif(not HAS_SIX, reason="no IPv6 on this computer")
def test_nobody_else_can_answer_on_the_same_port_over_ipv6(door):
    for reuse in (0, 1):
        with socket.socket(socket.AF_INET6) as s, pytest.raises(OSError):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, reuse)
            s.bind(("::1", door.server_port))
    with socket.create_server(("::1", 0), family=socket.AF_INET6) as stranger, pytest.raises(web.PortsTaken):
        web.Door(door.page, {}, print, ports=(stranger.getsockname()[1],))


def test_slow_connections_cannot_keep_every_place(door, monkeypatch):
    monkeypatch.setattr(web, "SLOW", 1)
    slow = [socket.create_connection(("127.0.0.1", door.server_port)) for _ in range(web.MOST)]
    until(lambda: door._places._value == 0)
    with socket.create_connection(("127.0.0.1", door.server_port), timeout=10) as s:
        assert s.recv(1) == b""  # full: closed at once
    end = time.monotonic() + 10
    while door._places._value < web.MOST:
        assert time.monotonic() < end
        for s in slow:
            try:
                s.sendall(b"G")
            except OSError:
                pass
        time.sleep(0.1)
    assert ask(door, "GET", "/").status == 200


def test_nothing_gets_in_after_close(door):
    key, code = enter(door), code_of(door)
    door.close()
    assert not door.has_key(key) and not door.has_key("") and door.redeem(code) is None
    wrote = []
    door.stream(wrote.append)
    assert wrote == [b"\n"]


def test_a_second_mentat_gets_an_address_from_the_first(door, tmp_path):
    first, second = web.Bell(tmp_path), web.Bell(tmp_path)
    assert first.held and not second.held and second.ask() is None
    first.answer(lambda wanted: door.address())
    assert (tmp_path / "web.sock").stat().st_mode & 0o777 == 0o600
    assert door.redeem(second.ask().partition("#")[2])
    first.close()
    second.close()
    third = web.Bell(tmp_path)
    assert third.held and third.ask() is None
    third.close()


def test_a_long_home_folder_is_no_problem_for_the_socket(tmp_path):
    bell = web.Bell(tmp_path / ("long" * 30))
    bell.answer(lambda wanted: ",".join(wanted))
    assert bell.ask([Path("/a"), Path("/b")]) == "/a,/b"
    bell.close()


def test_a_message_too_big_or_without_a_length_is_refused_unread(door):
    key = enter(door)
    for length in (str(web.MAX_BODY + 1), "-1", "\xb2"):
        assert ask(door, "POST", "/send", b"", **mine(door, key), Content_Length=length).status == 403
    assert ask(door, "POST", "/send", **mine(door, key)).status == 403


def test_a_piece_of_a_file_arrives_as_it_is(door):
    got, key = [], enter(door)
    assert ask(door, "POST", "/piece", b"x", **mine(door, key), X_Mentat_Piece="a 0 0").status == 409  # nobody takes them
    door.on_piece = lambda word, data: not got.append((word, data))
    assert ask(door, "POST", "/piece", b"\0\xff{", **mine(door, key), X_Mentat_Piece="a 0 0").status == 204
    assert got == [("a 0 0", b"\0\xff{")] and door.got == []
    assert ask(door, "POST", "/piece", b"", **{**mine(door, key), "Content_Length": str(web.MAX_PIECE + 1)}).status == 403
    assert ask(door, "POST", "/piece", b"x", **mine(door), X_Mentat_Piece="a 0 0").status == 403 and len(got) == 1


def test_a_new_tab_ends_the_stream_of_the_old_one(door):
    key = enter(door)
    old = ask(door, "POST", "/events", b"", **mine(door, key))
    old.readline()
    new = ask(door, "POST", "/events", b"", **mine(door, key))
    new.readline()
    assert old.read() == b'{"type": "over"}\n'
    door.publish({"n": 1})
    assert json.loads(new.readline()) == {"n": 1}


def test_a_tab_that_stopped_reading_is_dropped(door, monkeypatch):
    monkeypatch.setattr(web, "MAX_WAITING", 30)  # each message has 8 characters
    go, wrote = threading.Event(), []
    t = threading.Thread(target=door.stream, args=(lambda b: (wrote.append(b), go.wait(10)),))
    t.start()
    until(lambda: wrote)
    for n in range(5):
        door.publish({"n": n})
    go.set()
    t.join(10)
    assert not t.is_alive() and door._tab is None


def test_the_kernel_says_who_is_calling(tmp_path):
    head = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
    row = "   0: {} {} 01 00000000:00000000 00:00000000 00000000  {}        0 1 1 0000000000000000 20 4 30 10 -1\n"
    peer, here = ("127.0.0.1", 0xABCD), ("127.0.0.1", 0x1F40)
    assert web.owner(peer, here, tmp_path) is None
    a, b = ("0100007F:ABCD", "0100007F:1F40") if sys.byteorder == "little" else ("7F000001:ABCD", "7F000001:1F40")
    closed = row.replace("{} {} 01", "{} {} 08").format(a, b, 0)
    (tmp_path / "tcp").write_text(head + closed)
    assert web.owner(peer, here, tmp_path) == basics.NOBODY
    (tmp_path / "tcp").write_text(head + row.format(b, a, 7) + closed + row.format(a, b, 1001))
    assert web.owner(peer, here, tmp_path) == 1001
    six = "0000000000000000FFFF0000" if sys.byteorder == "little" else "00000000000000000000FFFF"
    (tmp_path / "tcp").write_text(head)
    (tmp_path / "tcp6").write_text(head + row.format(six + a, six + b, 1002))
    assert web.owner(peer, here, tmp_path) == 1002


@pytest.mark.parametrize("wsl", [False, True])
def test_a_connection_closed_one_way_is_refused(monkeypatch, wsl):
    door = web.Door(lambda *a: "", {}, lambda m: None, wsl, (0,))
    try:
        with socket.create_server(("127.0.0.1", 0)) as listener, socket.create_connection(listener.getsockname()) as c:
            c.shutdown(socket.SHUT_WR)
            who = web.owner(c.getsockname(), listener.getsockname())
        monkeypatch.setattr(web, "owner", lambda *a: who)
        with socket.create_connection(("127.0.0.1", door.server_port), 5) as c:
            assert who == basics.NOBODY and b" 403 " in c.recv(99)
    finally:
        door.close()


def test_a_caller_that_hangs_up_while_it_is_refused_stops_nothing(door, monkeypatch):
    monkeypatch.setattr(web, "owner", lambda *a: basics.NOBODY)
    for _ in range(300):
        with socket.create_connection(("127.0.0.1", door.server_port), 5) as c:
            c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            c.shutdown(socket.SHUT_WR)
    with socket.create_connection(("127.0.0.1", door.server_port), 5) as c:
        assert b" 403 " in c.recv(99)


def test_a_long_home_folder_works_with_the_bell(tmp_path):
    bell = web.Bell(tmp_path / ("long" * 30))
    bell.answer(lambda folders: "an address")
    assert bell.ask() == "an address"
    bell.close()


def test_another_account_is_refused_with_the_key(door, monkeypatch):
    key = enter(door)
    me = os.getuid()
    for uid, wsl, status in ((me, False, 204), (me + 1, False, 403), (0 if me else 5, False, 403), (None, False, 403),
                             (me + 1, True, 403), (0, True, 204), (None, True, 204)):
        monkeypatch.setattr(web, "owner", lambda *a, uid=uid: uid)
        door.wsl = wsl
        try:
            got = ask(door, "POST", "/send", {}, **mine(door, key)).status
        except OSError:
            got = 403  # another account is cut off without reading what it sends
        assert got == status, (uid, wsl)


@pytest.mark.skipif(os.getuid() != 0, reason="only root can start a program as another account")
def test_a_real_second_account_is_refused(door):
    call = ("import http.client, sys; c = http.client.HTTPConnection('127.0.0.1', int(sys.argv[1]), timeout=10); "
            "c.request('GET', '/', headers={'Host': sys.argv[2]}); print(c.getresponse().status)")
    py = shutil.which("python3", path="/usr/bin:/bin") or sys.executable  # uv's own lies in root's home, closed to the other account
    for uid, status in ((0, "200"), (65534, "403")):
        out = subprocess.run([py, "-I", "-S", "-c", call, str(door.server_port), door.name], user=uid, cwd="/", env={}, capture_output=True, text=True, check=False)
        assert out.stdout.strip() == status, out.stderr


def test_looking_for_the_pages_ports_writes_no_settings():
    from mentat import settings
    assert web.own_ports() == set(web.PORTS)
    assert not settings.folder().exists() or not list(settings.folder().iterdir())


def handed(door, folder, monkeypatch, **more):
    """What the next version finds. `door` stays in this process, so it lets go of what is the same now."""
    bell = web.Bell(folder)
    monkeypatch.setenv(web.LEFT, door.hand(bell._lock.fileno(), **more))
    left = web.left_over()
    for s in filter(None, (door.socket, door._six)):
        s.detach()
    bell._lock.close()
    return left


def test_the_next_version_keeps_the_port_the_name_and_the_key(door, monkeypatch, tmp_path):
    key = enter(door)
    door._show(web._Tab())
    lines = door._tab.lines
    left = handed(door, tmp_path, monkeypatch, draft="half")
    assert json.loads(lines.get()) == {"type": "over", "again": True} and lines.get() is None and not door.has_key(key)
    with pytest.raises(OSError):  # nobody can take it meanwhile
        socket.create_server(("127.0.0.1", door.server_port))
    late = socket.create_connection(("127.0.0.1", door.server_port))  # and who comes now waits
    assert left["draft"] == "half" and web.LEFT not in os.environ and web.left_over() is None and not any(s.get_inheritable() for s in left["sockets"])
    new = web.Door(door.page, {}, print, ports=(1,), left=left)
    try:
        late.sendall(f"GET / HTTP/1.0\r\nHost: {door.name}\r\n\r\n".encode())
        assert late.recv(100).startswith(b"HTTP/1.0 200") and (new.name, new.server_port) == (door.name, door.server_port) and new.has_key(key)
        assert [new.proof(x) for x in (None, 5, "", "AB" * 32, "ab" * 33, key)] == [None] * 6
    finally:
        late.close()
        new.close()


def test_an_update_makes_no_old_key_young_again(door, monkeypatch, tmp_path):
    key = enter(door)
    door._used = time.monotonic() - web.KEY_LIFE - 1
    left = handed(door, tmp_path, monkeypatch)
    new = web.Door(door.page, {}, print, ports=(1,), left=left)
    assert left["key"] == key and not new.has_key(key)
    new.close()


@pytest.mark.parametrize("change", [{"format": 2}, {"key": None}, {"used": "now"}, None])
def test_what_another_version_left_and_this_one_cannot_read_is_let_go(change, tmp_path, monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as page, web.Bell(tmp_path)._lock as lock:
        port, numbers = page.getsockname()[1], (os.memfd_create("mentat"), os.dup(lock.fileno()), os.dup(page.fileno()))
    if change:
        os.write(numbers[0], json.dumps({"format": 1, "name": "n", "key": "k", "used": 1.5, **change}).encode())
    monkeypatch.setenv(web.LEFT, " ".join(map(str, numbers)))
    held = web.Bell(tmp_path)
    assert not held.held
    held._lock.close()
    assert web.left_over() == {}
    socket.create_server(("127.0.0.1", port)).close()  # the fresh start can have both
    fresh = web.Bell(tmp_path)
    assert fresh.held
    fresh.close()


def test_the_bell_asks_a_page_to_become_the_new_version(tmp_path):
    rung, bell = [], web.Bell(tmp_path)
    bell.answer(lambda folders: f"for {folders}", lambda: rung.append(1), lambda: busy)
    other, busy = web.Bell(tmp_path), "a run"
    assert other.ask(again=True) == "busy" and rung == []
    busy = ""
    assert other.ask(again=True) == "again" and other.ask([tmp_path]) == f"for {[str(tmp_path)]}" and rung == [1]
    other._lock.close()
    bell.close()
