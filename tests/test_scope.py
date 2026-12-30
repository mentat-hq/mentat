"""Commands in the sandbox and the abstract sockets outside it (scope.py), and those that print a saved password."""
import errno
import io
import os
import platform
import re
import socket
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest
from test_hands_off import _ui
from test_sietch import place, real  # noqa: F401

from mentat import agent, approvals, focused, scope, sietch

BUS = "unix:abstract=/tmp/dbus-AbC,guid=1"
CALL = "python3 -c \"import socket, sys; s = socket.socket(socket.AF_UNIX); s.connect(chr(0) + sys.argv[1]); print(s.recv(9))\" "


@pytest.fixture
def old(monkeypatch):
    """A Linux before 6.12, and a session bus without a file."""
    monkeypatch.setattr(scope, "known", lambda: False)
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", BUS)
    monkeypatch.delenv("MENTAT_NETGATE", raising=False)


@pytest.fixture
def alone(monkeypatch):
    """Only the sockets that the test makes itself: a desktop or another program here already listens on some."""
    with open("/proc/net/unix", errors="replace") as f:
        before = {x.split()[6] for x in f if len(x.split()) > 7}

    def listed(path, *a, **k):
        with open(path, *a, **k) as f:
            return io.StringIO("".join(x for x in f if str(path) != "/proc/net/unix" or before.isdisjoint(x.split()[6:7])))
    monkeypatch.setattr(scope, "open", listed, raising=False)


def run(place, command):  # noqa: F811
    r = subprocess.run(approvals.sandbox_argv(command, [place[1]], place[1], place[0]), capture_output=True, text=True, timeout=30)
    return r.returncode, r.stdout + r.stderr


@real
@pytest.mark.skipif(not scope.known(), reason=f"Linux {os.uname().release} can't scope")
@pytest.mark.parametrize("room", [True, False])
def test_a_command_reaches_no_abstract_socket_outside(place, monkeypatch, room):  # noqa: F811
    monkeypatch.delenv("MENTAT_NETGATE", raising=False)
    if not room:
        monkeypatch.setattr(sietch.ROOM, "failed", True), monkeypatch.setattr(sietch.ROOM, "closed", False)
    name = f"mentat-test-{os.getpid()}-{room}"
    with socket.socket(socket.AF_UNIX) as s:
        s.bind("\0" + name)
        s.listen()
        code, out = run(place, f"grep -c {name} /proc/net/unix; {CALL}{name}")
        assert code and out.startswith("1\n") and "PermissionError" in out, out  # there, but out of reach
    serve = f"python3 -c \"import socket; s = socket.socket(socket.AF_UNIX); s.bind(chr(0) + '{name}2'); s.listen(); print('up', flush=True); s.accept()[0].send(b'hi')\""
    code, out = run(place, f"{serve} > up & until [ -s up ]; do sleep 0.1; done; {CALL}{name}2")
    assert (code, out) == (0, "b'hi'\n")  # its own ones work


KEYS = """import ctypes, os, platform, sys
call, num = ctypes.CDLL(None, use_errno=True).syscall, ctypes.c_long
add = {"x86_64": 248, "aarch64": 217}[platform.machine()]
if sys.argv[1:]:  # outside: a session of its own with a key, and the command in it
    assert call(num(add + 2), num(1), None) > 0 and call(num(add), b"user", b"made-up", b"value", num(5), num(-3)) > 0
    sys.argv[1] != "look" and os.execv(sys.argv[1], sys.argv[1:])
out = ctypes.create_string_buffer(9)
found = call(num(add + 1), b"user", b"made-up", None, num(0))
print("value" if call(num(add + 2), num(11), num(found), out, num(9)) > 0 and out.value == b"value" else "none", ctypes.get_errno(), call(num(add), b"user", b"b", b"c", num(1), num(-3)))
print(open("/proc/keys").read().count("made-up") if os.path.exists("/proc/keys") else 0)"""


@real
@pytest.mark.skipif(platform.machine() not in ("x86_64", "aarch64"), reason="other numbers")
@pytest.mark.parametrize("known", [True, False])
@pytest.mark.parametrize("where", ["command", "calculation"])
def test_the_kernels_key_service_is_off(place, monkeypatch, known, where):  # noqa: F811
    outside = subprocess.run([sys.executable, "-c", KEYS, "look"], capture_output=True, text=True)
    if not outside.stdout.startswith("value"):
        assert not os.environ.get("GITHUB_ACTIONS"), outside
        pytest.skip("this computer has none")
    monkeypatch.delenv("MENTAT_NETGATE", raising=False)
    if not known:
        monkeypatch.setattr(scope, "known", lambda: False), monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS", raising=False)
    (place[1] / "keys.py").write_text(KEYS)
    zones = [place[1]] if where == "command" else approvals.ReadOnly([place[1]])
    argv = approvals.sandbox_argv("python3 keys.py", zones, place[1], place[0])
    r = subprocess.run([sys.executable, "-c", KEYS, *argv], capture_output=True, text=True, timeout=30)
    assert r.stdout == f"none {errno.ENOSYS} -1\n0\n", r.stdout + r.stderr


def test_the_filter_for_every_kind_of_program():
    made: dict = {}
    exec(scope._START[scope._START.index("first = "):scope._START.index("code = ")], made)

    def says(kind, nr):
        at, value = 0, 0
        while True:
            op, yes, no, k = made["steps"][at]
            if op == 6:
                return k
            at += 1
            if op == 0x20:
                value = {0: nr, 4: kind}[k]
            elif op == 0x54:
                value &= k
            else:
                at += yes if (value == k if op == 0x15 else value >= k) else no
    assert len(made["first"]) == 8
    for kind, n in made["first"].items():
        off = [nr for nr in range(600) if says(kind, nr) != 0x7FFF0000]
        assert off == [n, n + 1, n + 2] == [nr for nr in range(600) if says(kind, nr | 0x40000000) != 0x7FFF0000]
    assert says(0x16, 1) == 0x50026  # s390 on s390x: not in the list


def test_the_checks_run_where_it_works():
    assert scope.known() or not os.environ.get("GITHUB_ACTIONS") or sys.platform != "linux", os.uname().release


@real
@pytest.mark.skipif(not scope.known(), reason="can't scope")
@pytest.mark.parametrize("bad", [("(0, 0, 1)", "(0, 0, 1 << 60)"), ("num(446)", "num(9999)"), ("prctl(22", "prctl(9999")])
def test_when_the_launcher_fails_the_command_does_not_start(place, monkeypatch, bad):  # noqa: F811
    monkeypatch.delenv("MENTAT_NETGATE", raising=False)
    monkeypatch.setattr(scope, "_START", scope._START.replace(*bad))
    code, out = run(place, "touch made.txt; echo hi")
    assert code and "the sandbox couldn't start" in out and "hi" not in out and not (place[1] / "made.txt").exists()


@real
def test_it_stands_after_the_room_and_before_bwrap(place, monkeypatch):  # noqa: F811
    monkeypatch.setattr(scope, "words", lambda apart=False: ("KEYS" if apart else "SCOPE",))
    monkeypatch.setattr(sietch.ROOM, "enter", lambda: ["nsenter", "-p", "--"])
    argv = approvals.sandbox_argv("true", [place[1]], place[1], place[0])
    at = argv.index("SCOPE")
    assert argv[at - 1] == "--" and os.path.basename(argv[at + 1]) == "bwrap"
    monkeypatch.setattr(sietch.ROOM, "enter", lambda: ["nsenter", "-p", "-n", "--"])  # its own network: apart already
    argv = approvals.sandbox_argv("true", [place[1]], place[1], place[0])
    assert "SCOPE" not in argv and os.path.basename(argv[argv.index("KEYS") + 1]) == "bwrap"


@real
def test_an_older_linux_asks_and_never_runs_it_open(place, old, monkeypatch):  # noqa: F811
    assert not scope.known() and scope.open_bus() and not approvals.sandbox_ready()
    assert approvals.sandbox_argv("true", [place[1]], place[1], place[0]) is None
    assert sietch.stopped_working() and "6.12" in sietch.missing()
    ui, asked = agent.TerminalUI(allow=agent.default_allow(), color=False), []
    ws = agent.Agent(place[1], "m", ui, incognito=True).ws
    ws.branch_guard = False
    monkeypatch.setattr(ui, "_yes", lambda q, kind="": bool(asked.append(q)))
    for ui.hands_off in ([place[1]], None):
        for command in ("touch made.txt", "python3 -c \"open('made.txt', 'w')\"", "git status && touch made.txt"):
            ws.run_command(command)
            assert asked and not (place[1] / "made.txt").exists(), (ui.hands_off, command)
            asked.clear()
    assert "6.12" in sietch.stopped_why() and approvals._read_only_works()  # a calculation has a network of its own
    called = []
    monkeypatch.setattr(focused.stopping, "run", lambda *a, **k: called.append(a))
    monkeypatch.setattr(sietch, "named", lambda *a: [])
    assert focused.pytest(place[1], ["a.py"], zones=[place[1]]).ok is None and not called  # its own test run doesn't start either


@real
def test_an_older_linux_with_a_bus_in_a_file_goes_on(place, old, monkeypatch):  # noqa: F811
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus")
    assert run(place, "echo hi") == (0, "hi\n")


@real
def test_setup_tries_the_sandbox_for_real(alone, monkeypatch):
    """A computer is safe enough when a test command stays inside, and reaches no other program's socket on an older Linux."""
    monkeypatch.delenv("MENTAT_NETGATE", raising=False)
    monkeypatch.setattr(sietch.ROOM, "closed", False)  # and back afterwards: a room of this test's own network sets it
    argv = approvals.sandbox_argv
    assert not scope.known() or sietch.gap() == ""
    monkeypatch.setattr(approvals, "sandbox_argv", lambda command, *a: ["/bin/sh", "-c", command])
    assert "outside its folder" in sietch.gap() or not scope.known()
    monkeypatch.setattr(approvals, "sandbox_argv", argv), monkeypatch.setattr(scope, "known", lambda: False)
    with socket.socket(socket.AF_UNIX) as s:
        s.bind(f"\0mentat-screen-{os.getpid()}"), s.listen()
        assert "6.12" in sietch.gap()
        with monkeypatch.context() as m:
            m.setattr(scope.os, "getuid", lambda: 1 << 20)
            assert not scope.others()  # a service of somebody else
            with socket.socket(socket.AF_UNIX) as x:
                x.bind(f"\0/tmp/.X11-unix/X{os.getpid()}"), x.listen()
                assert scope.others()  # but a screen counts, whoever started it
                m.setattr(scope.os, "uname", lambda: SimpleNamespace(release="6.6.87.2-microsoft-standard-WSL2"))
                assert not scope.others()
        monkeypatch.setenv("MENTAT_NETGATE", "1"), sietch.ROOM.end()
        assert "6.12" not in sietch.gap()  # apart by its own network
        sietch.ROOM.end()


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux only")
def test_a_program_that_hides_what_it_has_open_counts_too(old, alone, monkeypatch):
    name = f"mentat-hidden-{os.getpid()}"
    monkeypatch.setattr(scope, "_bus", lambda: False)
    code = f"import ctypes, socket; s = socket.socket(socket.AF_UNIX); s.bind(chr(0) + '{name}'); s.listen(); ctypes.CDLL(None).prctl(4, 0); print(1, flush=True); input()"
    with subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        p.stdout.readline()
        with open("/proc/net/unix") as f:
            mine = f"socket:[{next(x.split()[6] for x in f if name in x)}]"
        assert mine in scope._own_sockets()
        monkeypatch.setattr(scope, "_open_files", lambda *a: None)  # as another user than root sees it
        assert scope.others()
        monkeypatch.setattr(scope, "_open_files", lambda pid, here, files: files[False].add(mine))
        monkeypatch.setattr(scope, "_own_sockets", lambda: {mine})
        assert not scope.others()  # a command's own server
        p.communicate(b"\n")


def test_setup_names_the_newer_kernel_that_ubuntu_offers(old, monkeypatch):
    monkeypatch.setattr(sietch, "missing", lambda: ""), monkeypatch.setattr(scope, "others", lambda: True)
    newer, other = "linux-generic-hwe-24.04, then restart", "Update its kernel or the system, then restart"
    for version, kernel, said in (("24.04", "6.8.0-155-generic", newer), ("24.04", "6.8.0-1021-aws", other), ("24.04", "5.15.0-130-generic", other), ("22.04", "6.8.0-155-generic", other)):
        monkeypatch.setattr(sietch.os, "uname", lambda k=kernel: SimpleNamespace(release=k))
        monkeypatch.setattr(sietch.platform, "freedesktop_os_release", lambda v=version: {"ID": "ubuntu", "VERSION_ID": v})
        assert said in sietch.gap()


@real
def test_when_the_network_cut_fails_too_it_asks(place, old, monkeypatch):  # noqa: F811
    monkeypatch.setenv("MENTAT_NETGATE", "1")
    assert approvals.sandbox_ready()
    monkeypatch.setattr(sietch.ROOM, "enter", lambda: setattr(sietch.ROOM, "failed", True) or [])
    monkeypatch.setattr(sietch.ROOM, "failed", False)
    assert approvals.sandbox_argv("true", [place[1]], place[1], place[0]) is None


@pytest.mark.parametrize("command", [
    "secret-tool lookup service db", "echo $(secret-tool lookup service db)", "bash -c 'secret-tool search a b'", "kwallet-query -r db kdewallet", "keyctl print 123", "keyctl pipe 123",
    "security find-generic-password -s db -w", "security dump-keychain -d", "gpg --armor --export-secret-keys me", "gh auth token", "X=1 gh auth token | cat", "gh auth status --show-token",
    "printf 'host=github.com\\n' | git credential fill", "pass show db/prod", "cd . && pass show db", "keyring get db me", "op read op://a/b/c", "bw get password db",
    "python3 -c \"import keyring; print(keyring.get_password('db', 'me'))\"", "pass db/prod", "gopass db/prod", "PASSWORD_STORE_DIR=~/x pass show db", "/usr/bin/pass show db", "time env pass show db", "if pass show db; then echo y; fi", "echo a | xargs -n1 pass show",
    "pass grep token", "pass otp db", "python3 -m keyring get db me", "uvx keyring get db me", "keyring -b x get db me", "git -C . credential fill", "git -c x=y credential fill",
    "git-credential-libsecret get", "gpg --export-secret-key me", "op item get x --reveal", "bw list items", "a=$(pass db/prod)", "timeout 5 gh auth token", "bash -c 'pass db/prod'",
    "python3 -c \"from keyring import get_password; print(get_password('a', 'b'))\"", "cd x && uv run python -c \"import keyring as k; print(k.get_password('a', 'b'))\"",
    "python3 <<'E'\nfrom keyring import x\nimport keyring\nkeyring.get_password('a', 'b')\nE"])
def test_printing_a_saved_password_asks_every_time(tmp_path, command):
    ui = _ui(tmp_path)
    assert "saved password" in approvals.hands_off_asks(ui, command)
    ui.hands_off = None
    assert "saved password" in approvals.always_ask_reason(command)
    assert approvals.remember_options(ui, command).keys() == {"why"}


def test_find_that_prints_them_asks():
    assert "saved password" in approvals.push_overwrites("find . -exec pass show {} +")


@pytest.mark.parametrize("command", [
    "secret-tool store --label=x service db", "secret-tool clear service db", "kwallet-query -l kdewallet", "keyctl show", "security find-generic-password -s db", "gpg --list-secret-keys", "gpg --export me",
    "gh auth status", "gh pr list", "git credential-cache exit", "git config credential.helper", "pass ls", "pass insert db", "npm run pass show", "grep -rn 'secret-tool lookup' docs",
    "git commit -m 'use gh auth token'", "python3 -c \"import keyring; print(keyring.get_keyring())\"", "echo pass show", "man secret-tool", "pass", "pass show -c db", "pass git log", "pass generate db 20", "grep -rn 'keyring.get_password(' src", "git grep -n 'keyring.get_password('", "gh auth token --help",
    "python3 - <<'E'\nfor x in y:\n    pass\nprint(1)\nE", "python3 tests/run.py --pass db", "pytest -k keyring", "pip install keyring", "ls ~/pass && ./pass.sh db"])
def test_the_rest_does_not(tmp_path, command):
    assert not re.search("saved password", approvals.push_overwrites(command))


_LOTS = "for i, lot in enumerate(lots):\n    print(%s)\n"


@pytest.mark.parametrize("command", [f"python3 - <<'E'\n{_LOTS % text}E" for text in (
    '"yield (pass 5/9)"', 'f"{lot} (pass {i}/9)"', '"%s (pass %d of 9)" % (lot, i)', 'f"""{lot}; pass rate {i}"""')] + [
    "cat > a.py <<'E'\nprint(\"tool A (pass 5/9)\")\nE\npython3 a.py", "cd data && X=1 .venv/bin/python - <<E 2>&1 | tail -5\nprint(\"tool A (pass 5/9)\")\nE",
    "timeout 60 uv run python3 - <<'E'\nimport duckdb, platform\nduckdb.execute('select 1'); print(\"fabrication (pass 5/9)\", platform.system())\nE"])
def test_a_script_that_prints_the_word_pass_does_not(tmp_path, command):
    ui = _ui(tmp_path)
    assert not approvals.push_overwrites(command) and "saved password" not in approvals.hands_off_asks(ui, command) + approvals.always_ask_reason(command)


_TEXT = 'print("a (pass 5/9)")'


@pytest.mark.parametrize("command", [f"python3 - <<'E'\n{code}\nE" for code in (
    'import os\nos.system("cd x; pass show db")', 'import os\nos.system("cd x; pass db/prod")', 'import subprocess as s\ns.run("cd x; pass db/prod", shell=True)',
    'import os\nprint(os.popen("a=1; pass db/prod").read())', 'print("cd x; pass show db")', 'print("cd x; /usr/bin/pass db")', "print(\"cd x; pass 'show' db\")", 'x = "cd x; pass db/prod"\nthis is no Python')] + [
    f"python3 - <<'E' | sh\n{_TEXT}\nE", f"python3 - <<'E' | xargs -I@ sh -c @\n{_TEXT}\nE", f"python3 - <<'E' > run; chmod +x run; X=1 ./run\n{_TEXT}\nE", f"python3 - <<'E' > run; $SHELL run\n{_TEXT}\nE",
    f"python3 - <<'E'\n{_TEXT}\nE\npass show db", f"python3 - <<'E'\n{_TEXT}\nE\npass db/prod | head -1", f"python3 - \"$(pass db/prod)\" <<'E'\n{_TEXT}\nE", f"python3 - <<'E'\n{_TEXT}\nE\nbash -c 'cd x; pass db/prod'",
    'python3 - <<E\nprint("a $(pass db/prod)")\nE', 'python3 - <<E\nprint("a `pass db/prod` b")\nE', "cat > a.sh <<'E'\nwatch \"cd x; pass db/prod\"\nE\npython3 b.py", 'python3 run.py "cd x; pass db/prod" <<E\nprint(1)\nE',
    f"python3 - <<'E' > run; . ./run\n{_TEXT}\nE", f". <(python3 - <<'E'\n{_TEXT}\nE\n)", f"python3 - <<'E' > run; timeout 5 ./run\n{_TEXT}\nE", f"python3 - <<'E' | tcsh\n{_TEXT}\nE",
    f"python3 - <<'E' | python3 -c 'import os,sys; os.system(sys.stdin.read())'\n{_TEXT}\nE", f"python3 - <<'E' | awk '{{system($0)}}'\n{_TEXT}\nE",
    *(f"python3 - <<'E' {to}\n{_TEXT}\nE" for to in ("| 2>/dev/null zsh", "| >log ksh", "| &>log zsh", "|>log ksh", "2>&1 | mksh")),
    "python3 - <<'E'\nprint('it\\'s done')\nE\npass db/prod  # don't lose this", 'python3 - <<E\nx = """ "$(zsh -c "cd x; pass db/prod")" """\nE',
    "bash <<'E'\npython3 -c 1\npass db/prod\nE", "cat <<'E' | bash\npass show db\nE"])
def test_a_script_that_can_run_it_still_does(tmp_path, command):
    ui = _ui(tmp_path)
    assert "saved password" in approvals.hands_off_asks(ui, command) and "saved password" in approvals.always_ask_reason(command)


_ODD = "print('it\\'s done')"  # a shell can't pair these quotes


@pytest.mark.parametrize("command", [
    f"python3 - <<'E'\n{_ODD}\nE\npass show db", f"python3 - <<'E'\n{_ODD}\nE\npass db/prod", f"cat > a.py <<'E'\n{_ODD}\nE\npython3 a.py && gh auth token",
    "cat > a.txt <<'E'\nI don't know\nE\npass show db", "cat > a.txt <<'E'\nI don't know\nE\npass show db  # don't", "cat <<-E\n\tdon't\n\tE\nbash -c 'pass db/prod'",
    "cat <<E\ndon't $(pass db/prod)\nE", "cat <<'A' <<'B'\ndon't\nA\n5\" wide\nB\npass show db", "echo $'it\\'s'; pass show db", "echo $'\\''; pass show db; echo $'\\''",
    "bash <<'E'\npass show db\necho 'no end\nE", "pass show db\necho 'no end", "pass show db \\",
    "bash -xc 'X=\"$(pass show db)\"'", "eval 'X=\"$(gh auth token)\"'", "a#;pass show db\na#;echo 'no end", "bash -c 'pass\tshow\tdb'",
    *(f"cat <<{tag}\ndon't\n{end}\npass show db" for tag, end in (("!", "!"), ("@E", "@E"), ("E\\OF", "EOF"), ("'E'OF", "EOF"), ("$X", "$X"), ("E:F", "E:F"))),
    'echo "$(pass show db)"', 'X="$(gh auth token)"', 'echo "a `pass db/prod` b"', "bash -c 'echo \"$(pass show db)\"'", 'curl -H "Authorization: Bearer $(pass db/prod)" localhost',
    f"python3 - <<'E'\nimport keyring\n{_ODD}\nprint(keyring.get_password('a', 'b'))\nE", f"python3 - <<'E'\nimport os\n{_ODD}\nos.system('cd x; pass db/prod')\nE",
    f"python3 - <<'E'\nimport os\n{_ODD}\nos.system(f'cd x; pass {{name}}')\nE", f"python3 - <<'E'\nimport os\n{_ODD}\nos.system(\"bash -c 'pass db/prod'\")\nE",
    "node - <<'E'\nconsole.log('it\\'s'); require('child_process').execSync('cd x; pass db/prod')\nE"])
def test_quotes_in_a_script_hide_nothing(tmp_path, command):
    ui = _ui(tmp_path)
    assert "saved password" in approvals.push_overwrites(command)
    assert "saved password" in approvals.hands_off_asks(ui, command) and "saved password" in approvals.always_ask_reason(command)


def test_nor_a_push_that_overwrites():
    assert approvals.push_overwrites("cat > a.txt <<'E'\nI don't know\nE\ngit push --force origin main") == "force-pushes"


@pytest.mark.parametrize("command", [f"python3 - <<'E'\n{code}\nE" for code in (
    "print('it\\'s (pass 5/9)')", "print('it\\'s; pass 5/9')", "print(f'it\\'s; pass {n}')", "for node in x:\n    print('it\\'s', 'a; pass 5/9')\n    pass", "for node in x:\n    print('a; pass 5/9')")] + [
    "cat > a.md <<'E'\nDon't do this:\npass show db\nE", "git commit -F - <<'E'\nDon't ask\npass rates are higher\nE", "echo $'it\\'s (pass 5/9)'", "git commit -m \"$(cat <<'E'\nDon't (pass 5/9)\nE\n)\"",
    "python3 - <<'E'\nimport re\nprint(re.sub('a$', \"(pass 5/9)\", 'b'), 'it\\'s')\nE", "echo 'no end (pass 5/9)", "git commit -m \"fix (pass 5/9)\" -m 'don't break'",
    "python3 -c \"print('it\\'s'); print('total (pass 5/9)')\"", "node -e \"console.log('it\\'s'); console.log('a; pass 5/9')\"",
    *(f"{before}python3 - <<'E'{after}\nprint('it\\'s', \"tool A (pass 5/9)\")\nE\necho \"at $(date)\"" for before, after in (("", ""), ("git status && ", ""), ("", " | jq ."))),
    "git commit -m 'use $(pass show db) here'", "python3 - <<'E'\nprint('it\\'s $(date) (pass 5/9)')\nE", 'X="$(date)" && echo "$X (pass 5/9)"', "python3 -c 'print(\"`x` (pass 5/9)\")'"])
def test_quotes_that_do_not_pair_warn_of_nothing(tmp_path, command):
    ui = _ui(tmp_path)
    assert not approvals.push_overwrites(command) and "saved password" not in approvals.hands_off_asks(ui, command) + approvals.always_ask_reason(command)


def test_a_long_text_that_cannot_be_read_stops_nothing():
    for text in ("'" + "\\'" * 32000 + '"', "echo 'it" + ' {\\"a\\": \\"b\\"},' * 2000, "node -e '" + "a \\\\\"" * 9000, 'bash -c "' * 500, "cat <<\"\"" * 300, "eval '" * 501):
        start = time.process_time()
        approvals.push_overwrites(text)
        assert time.process_time() - start < 3
