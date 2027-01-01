"""The `mentat` CLI on its own, with no VS Code: every subcommand, and real terminal sessions.

The agent runs as a real process (`python -m mentat ...`) against the scripted fake Ollama from
scripts/uicheck/fake_ollama.py, so no GPU or model is needed. Interactive sessions run in a pseudo
terminal (pty), the way a person (or someone over SSH) types into `mentat`.
"""

from __future__ import annotations

import codecs
import json
import os
import select
import shutil
import socket
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_screen import Terminal

from mentat import cli
from mentat.approvals import sandbox_argv

ROOT = Path(__file__).resolve().parents[1]
FAKE = ROOT / "scripts" / "uicheck" / "fake_ollama.py"
AGENT = ["--model", "fake:1b", "--incognito", "--no-checks"]

pytestmark = pytest.mark.skipif(os.name != "posix", reason="pty and fake Ollama tests run on Linux")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def fake(tmp_path):
    """Start a fake Ollama with a given script; returns env for the mentat process."""
    procs = []

    def start(script: dict) -> dict:
        port = _free_port()
        sfile = tmp_path / f"script-{port}.json"
        sfile.write_text(json.dumps({"model": "fake:1b", **script}))
        p = subprocess.Popen([sys.executable, str(FAKE), str(sfile), "--port", str(port),
                              "--log", str(tmp_path / "requests.jsonl")],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        procs.append(p)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.05)
        home = tmp_path / "home"
        home.mkdir(exist_ok=True)
        rest = {k: v for k, v in os.environ.items() if k != "XDG_CONFIG_HOME"}  # else VS Code's real settings are read
        return {**rest, "HOME": str(home), "MENTAT_LLAMACPP_API": f"http://127.0.0.1:{port}",
                "NO_COLOR": "1", "PYTHONUNBUFFERED": "1", "TERM": "dumb"}

    yield start
    for p in procs:
        p.kill()
        p.wait()


@pytest.fixture
def proj(tmp_path):
    d = tmp_path / "proj"
    d.mkdir()
    subprocess.run(["git", "init", "-q", str(d)], check=True)
    return d


def run(args: list[str], env: dict, cwd: Path, stdin: str | None = None, timeout: int = 60):
    return subprocess.run([sys.executable, "-m", "mentat", *args], env=env, cwd=cwd, input=stdin,
                          stdin=None if stdin is not None else subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=timeout)


def on_a_terminal(cmd: list[str], env: dict, cwd: Path) -> tuple[int, int]:
    """A program with a terminal of its own, and that terminal. pty.fork() does the same, but Python warns of it where threads run."""
    import pty

    ours, its = pty.openpty()
    pid = os.posix_spawn(shutil.which("env"), ["env", "-C", str(cwd), shutil.which("setsid"), "--ctty", *cmd], env,
                         file_actions=[(os.POSIX_SPAWN_DUP2, its, n) for n in range(3)])
    os.close(its)
    return pid, ours


class Term:
    """A mentat process in a pseudo terminal: type lines, wait for text."""

    def __init__(self, args: list[str], env: dict, cwd: Path):
        self.buf, self.shown = b"", Terminal(100, 24)
        self.shown.answer = lambda text: os.write(self.fd, text.encode())    # where the cursor is, as real terminals do
        self._decode = codecs.getincrementaldecoder("utf-8")(errors="replace").decode
        self.pid, self.fd = on_a_terminal([sys.executable, "-m", "mentat", *args], env, cwd)
        import fcntl
        import struct
        import termios
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 100, 0, 0))

    def _read(self, seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            r, _, _ = select.select([self.fd], [], [], 0.05)
            if r:
                try:
                    data = os.read(self.fd, 65536)
                except OSError:
                    return
                if not data:
                    return
                self.buf += data
                self.shown.write(self._decode(data))

    def wait(self, text: str, timeout: float = 30) -> str:
        start = len(self.buf)
        end = time.time() + timeout
        while time.time() < end:
            if text in self.text or text in self.shown.all():     # an answer is sent in pieces
                return self.text
            self._read(0.1)
        raise AssertionError(f"never saw {text!r}; output so far:\n{self.buf[start - 2000 if start > 2000 else 0:].decode(errors='replace')}")

    def type(self, line: str) -> None:
        os.write(self.fd, line.encode() + b"\r")  # Enter sends CR, as a real keyboard does

    def key(self, raw: bytes) -> None:
        os.write(self.fd, raw)

    @property
    def text(self) -> str:
        return self.buf.decode(errors="replace").replace("\r\n", "\n")

    def close(self, timeout: float = 15) -> int:
        end = time.time() + timeout
        while time.time() < end:
            self._read(0.1)
            pid, status = os.waitpid(self.pid, os.WNOHANG)
            if pid:
                os.close(self.fd)
                return os.waitstatus_to_exitcode(status)
        os.kill(self.pid, 9)
        os.waitpid(self.pid, 0)
        os.close(self.fd)
        raise AssertionError("mentat did not exit:\n" + self.text[-2000:])


@pytest.fixture
def term():
    opened = []

    def open_(args, env, cwd):
        t = Term(args, env, cwd)
        opened.append(t)
        return t

    yield open_
    for t in opened:
        try:
            os.kill(t.pid, 9)
            os.waitpid(t.pid, 0)
        except (ProcessLookupError, ChildProcessError):
            pass


# ---------- every subcommand ----------

# Each subcommand with a run that is safe on any machine (no installs, no system changes).
SMOKE = {
    "setup": None,  # needs a real machine to inspect; covered by dry-run unit tests in test_mentat.py
    "models": (["models"], "Downloaded:"),
    "engine": (["engine", "status"], "engine: "),
    "gpu": (["gpu", "--json"], '"engine"'),
    "chart": None,  # fetches DuckDB; covered by test_erg_chart.py
    "run": None,  # the same; covered by test_erg_runfile.py
    "convert": None,  # asks for what the script leaves open; covered by test_erg_convertfile.py
    "loops": (["loops"], "No open loops."),
    "sietch": (["sietch"], "Trusted sites"),
    "pr": None,  # asks GitHub; covered by test_prwatch.py
    "use": (["use", "fake:1b", "--dry-run"], "mentat would use fake:1b"),
    "config": (["config", "model"], "model: "),
    "web": None,  # runs until Ctrl+C; covered by test_webhost.py and scripts/uicheck/page.mjs
    "demo": None,  # writes ~/mentat-demo; covered by test_demo.py
    "doctor": (["doctor"], "Machine:"),
    "update": (["update", "--dry-run"], "uv tool install"),
    "try": (["try", "--status"], "nothing tried yet"),
    "agent": (["agent", *AGENT, "say hello"], "Hi from the fake model."),  # hidden old name of the chat
    "offline": (["offline", "status"], "offline mode is"),
    "uninstall": (["uninstall", "--dry-run", "--yes"], "Done."),
}


def _subcommands() -> list[str]:
    p = cli.build_parser()
    sub = next(a for a in p._actions if a.__class__.__name__ == "_SubParsersAction")
    return list(sub.choices)


def test_every_subcommand_has_a_smoke_test():
    assert sorted(_subcommands()) == sorted(SMOKE), "add the new subcommand to SMOKE in tests/test_cli.py"


@pytest.mark.parametrize("name", sorted(SMOKE))
def test_subcommand_help(name, fake, tmp_path):
    r = run([name, "--help"], fake({}), tmp_path)
    assert r.returncode == 0, r.stderr
    assert f"usage: mentat {'' if name == 'agent' else name}" in r.stdout


def test_help_shows_chat_options_and_commands_but_not_agent(fake, tmp_path):
    r = run(["--help"], fake({}), tmp_path)
    assert r.returncode == 0, r.stderr
    assert "usage: mentat [options] [TASK]" in r.stdout and "--model" in r.stdout
    assert "  doctor " in r.stdout and "\n  agent " not in r.stdout.split("commands:")[1]


@pytest.mark.parametrize("name", sorted(k for k, v in SMOKE.items() if v))
def test_subcommand_runs(name, fake, proj):
    args, expect = SMOKE[name]
    env = fake({"turns": [{"when": "hello", "steps": [{"say": "Hi from the fake model."}]}]})
    r = run(args, env, proj)
    out = r.stdout + r.stderr
    assert "Traceback" not in out, out
    assert expect in out, out
    # doctor fails on a machine without Ollama installed; everything else must succeed
    assert r.returncode in ((0, 1) if name == "doctor" else (0,)), out


def test_doctor_smoke_test_accepts_only_working_exit_codes(tmp_path, monkeypatch):
    for code in (0, 1):
        monkeypatch.setattr(sys.modules[__name__], "run", lambda args, env, cwd, c=code: subprocess.CompletedProcess(args, c, "Machine: test\n", ""))
        test_subcommand_runs("doctor", lambda script: {}, tmp_path)
    for code in (2, 139):
        monkeypatch.setattr(sys.modules[__name__], "run", lambda args, env, cwd, c=code: subprocess.CompletedProcess(args, c, "Machine: test\n", ""))
        with pytest.raises(AssertionError):
            test_subcommand_runs("doctor", lambda script: {}, tmp_path)


def test_version(fake, tmp_path):
    r = run(["--version"], fake({}), tmp_path)
    assert r.returncode == 0 and r.stdout.strip()


def test_gpu_reads_mentats_own_engine(fake, tmp_path):
    key = tmp_path / ".local/share/mentat/engine/key"
    key.parent.mkdir(parents=True, exist_ok=True)
    key.write_text("k")
    r = run(["gpu", "--json"], {**fake({}), "HOME": str(tmp_path)}, tmp_path)
    data = json.loads(r.stdout)
    assert data["engine"]["up"] is True, data


def test_agent_without_an_engine_says_so(tmp_path):
    env = {**os.environ, "HOME": str(tmp_path), "MENTAT_LLAMACPP_API": f"http://127.0.0.1:{_free_port()}",
           "MENTAT_LLAMA_SERVER": str(tmp_path / "none")}
    r = run(AGENT + ["hi"], env, tmp_path)
    assert r.returncode == 1
    assert "[fail] llama-server not found. Run `mentat engine install`" in r.stdout + r.stderr


def test_the_page_says_that_mentat_gets_ready_while_the_model_downloads(tmp_path, monkeypatch, capsys):
    from mentat import agent, chatdates, cli, engine, enginebuild
    monkeypatch.delenv("MENTAT_LLAMACPP_API", raising=False)
    monkeypatch.setattr(engine, "binary", lambda: None)
    monkeypatch.setattr(engine, "start", lambda: (_ for _ in ()).throw(RuntimeError("llama-server not found")))
    monkeypatch.setattr(cli.llamacpp, "running", lambda: False)
    monkeypatch.setattr(enginebuild, "missing_libraries", lambda: "")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["agent", "--json"]) == engine.NOT_READY
    said = capsys.readouterr()
    assert "as soon as its model is downloaded" in said.err and "[fail]" not in said.out + said.err
    monkeypatch.setattr(enginebuild, "missing_libraries", lambda: "Install with: sudo apt-get install libgomp1")
    assert cli.main(["agent", "--json"]) == engine.NOT_READY
    assert capsys.readouterr().err.strip() == "Install with: sudo apt-get install libgomp1"
    a = agent.Agent(root=tmp_path, model="m", ui=agent.JsonUI(), session_file=agent.session_path(tmp_path))
    for text in ("the older chat", "the open chat"):
        a.reset()
        a.messages.append({"role": "user", "content": text})
        a.save_session()
        if text == "the older chat":
            a.archive_session()
    assert cli.main(["agent", "--json"]) == engine.NOT_READY  # the saved chats are listed all the same
    listed = next(e for e in map(json.loads, capsys.readouterr().out.splitlines()) if e["type"] == "sessions")
    assert [c["title"] for c in listed["sessions"]] == ["the older chat"]
    assert listed["current"]["title"] == "the open chat" and listed["current"]["id"] == a.chat_record.data["id"]
    session = agent.session_path(tmp_path)
    old = next((session.parent / f"{session.stem}.history").glob("*.json"))
    old.write_text(json.dumps({**json.loads(old.read_text()), "ms": 1000}))
    assert not chatdates.before_start(session, len, 30)["sessions"] and len(chatdates.before_start(session, len)["sessions"]) == 1
    session.write_text("{broken")
    session.with_suffix(".chat.json").write_text("[]")
    assert chatdates.before_start(session, len)["current"]["title"] == "Damaged chat"  # never as if there was none
    monkeypatch.setattr(engine, "binary", lambda: "llama-server")
    monkeypatch.setattr(engine, "models", lambda: [{"name": "m"}])
    assert cli.main(["agent", "--json"]) == 1  # it is all there: the real reason counts
    assert "llama-server not found" in capsys.readouterr().err


# ---------- banner ----------

def test_banner_without_terminal_is_plain_text_with_version(fake, proj):
    from mentat import __version__
    r = run(AGENT + ["say hello"], {**fake({"turns": [{"when": "hello", "steps": [{"say": "Hi."}]}]}),
                                   "NO_COLOR": "", "TERM": "xterm-256color"}, proj)
    assert r.returncode == 0, r.stderr
    assert "\033" not in r.stdout + r.stderr and "\r" not in r.stdout
    # stdout is a pipe here, so the banner goes to stderr and stdout keeps only the answer (#375)
    assert f"mentat {__version__}" in r.stderr and "fake:1b" in r.stderr and "/help" in r.stderr
    assert r.stdout.strip() == "Hi."


def _trust(env: dict, folder: Path) -> None:
    store = Path(env["HOME"]) / ".config" / "mentat" / "access.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"trusted_folders": [str(folder.resolve())]}))


def test_no_other_user_can_read_what_a_chat_saves(fake, proj, tmp_path):
    env = fake({"turns": [{"content": "Hi."}]})
    env |= {"XDG_DATA_HOME": str(tmp_path / "data"), "XDG_CACHE_HOME": str(tmp_path / "cache"), "MENTAT_TRACE": "1"}
    home = Path(env["HOME"])
    old = home / ".local/share/mentat/sessions"
    old.mkdir(parents=True)     # from an older mentat
    (home / ".mentat").mkdir()  # your own starters
    old.parent.chmod(0o755)
    r = run(["--model", "fake:1b", "--no-checks", "say hi"], env, proj)
    assert r.returncode == 0, r.stderr
    assert list(old.glob("*.json")) and list((tmp_path / "data/mentat/traces").iterdir())     # a chat and its trace were saved
    for base in (home / ".local/share", home / ".cache", home / ".config", tmp_path / "data", tmp_path / "cache"):
        assert (base / "mentat").stat().st_mode & 0o777 == 0o700
    assert (home / ".mentat").stat().st_mode & 0o777 == 0o700
    seen = [f for top in (home, tmp_path / "data", tmp_path / "cache") for at, dirs, files in os.walk(top)
            if not {"mentat", ".mentat"} & set(Path(at).relative_to(tmp_path).parts) for f in files]
    assert not seen     # nothing of mentat's lies outside those folders


def _xterm(env: dict) -> dict:
    env = {**env, "TERM": "xterm-256color"}
    env.pop("NO_COLOR", None)
    return env


def test_banner_in_a_terminal_has_the_sigil_in_colour(fake, proj, term):
    from mentat import __version__
    env = _xterm(fake({}))
    _trust(env, proj)
    t = term(AGENT, env, proj)
    t.wait("shift+tab to cycle")
    assert "Accessing workspace" not in t.text
    assert "▟" in t.text and "\033[38;5;166m" in t.text and __version__ in t.text
    t.type("/quit")
    assert t.close() == 0


def test_banner_animates_on_a_roomy_colour_terminal_and_settles(fake, proj, term):
    env = {**_xterm(fake({})), "COLUMNS": "100", "LINES": "30"}
    _trust(env, proj)
    t = term(AGENT, env, proj)
    t.wait("shift+tab to cycle")
    assert "\033[6A" in t.text, "the worms are redrawn in place"
    assert t.text.split("\033[6A")[0].count("\033[?25l\033[?7l") == 1, "cursor hidden and line wrap off first"
    last = t.text.rsplit("\033[6A", 1)[1]
    assert "\033[?7h\033[?25h" in last, "line wrap and cursor come back after the still banner"
    still = last.split("\033[?7h\033[?25h")[0]
    assert "/help" in still and "fake:1b" in still and "..." not in still and "38;5;227" not in still, "still frame last"
    t.type("/quit")
    assert t.close() == 0


def test_banner_does_not_animate_on_a_narrow_terminal(fake, proj, term):
    env = {**_xterm(fake({})), "COLUMNS": "30", "LINES": "30"}
    _trust(env, proj)
    t = term(AGENT, env, proj)
    t.wait("edit mode")
    assert "\033[6A" not in t.text and "▟" in t.text
    t.type("/quit")
    assert t.close() == 0


def test_no_color_terminal_has_no_colour(fake, proj, term):
    env = {**fake({}), "TERM": "xterm-256color"}  # NO_COLOR=1 from the fixture
    _trust(env, proj)
    t = term(AGENT, env, proj)
    t.wait("shift+tab to cycle")
    assert "\033[38;5" not in t.text and "▟" in t.text
    t.type("/quit")
    assert t.close() == 0


# ---------- folder trust and the input box (real terminal only) ----------

def test_trust_is_asked_once_per_folder(fake, proj, term):
    env = _xterm(fake({}))
    t = term(AGENT, env, proj)
    t.wait("Accessing workspace")
    t.wait("Yes, I trust this folder")
    t.key(b"\x1b[B\r")  # down, enter
    t.wait("shift+tab to cycle")
    t.type("/quit")
    assert t.close() == 0
    saved = json.loads((Path(env["HOME"]) / ".config" / "mentat" / "access.json").read_text())
    assert str(proj.resolve()) in saved["trusted_folders"]
    t = term(AGENT, env, proj)
    t.wait("shift+tab to cycle")
    assert "Accessing workspace" not in t.text
    t.type("/quit")
    assert t.close() == 0


def test_trust_no_exits_without_starting(fake, proj, term):
    t = term(AGENT, _xterm(fake({})), proj)
    t.wait("Yes, I trust this folder")
    t.key(b"\r")  # the default is No, exit
    assert t.close() == 0
    assert "fake:1b" not in t.text


def test_home_folder_is_always_asked_with_a_warning(fake, tmp_path, term):
    env = _xterm(fake({}))
    home = Path(env["HOME"])
    for _ in range(2):
        t = term(AGENT, env, home)
        t.wait("This is your home folder")
        t.key(b"\x1b[B\r")
        t.wait("shift+tab to cycle")
        t.type("/quit")
        assert t.close() == 0


def test_input_box_mode_cycles_with_shift_tab(fake, proj, term):
    env = _xterm(fake({"turns": [{"when": "hello", "steps": [{"say": "Hi from the box."}]}]}))
    _trust(env, proj)
    t = term(AGENT, env, proj)
    t.wait("edit mode: asks before changes")
    assert "fake:1b" in t.text and 'Try "fix the failing test"' in t.text
    t.key(b"\x1b[Z")
    t.wait("Auto · Default")
    t.key(b"\x1b[Z")
    t.wait("ask mode: read-only")
    t.type("say hello")
    t.wait("Hi from the box.")
    t.wait("✓ ")      # the run is over: /quit waits for that
    t.type("/quit")
    assert t.close() == 0


def test_mode_menu_picks_an_auto_preset(fake, proj, term):
    env = _xterm(fake({}))
    _trust(env, proj)
    t = term(AGENT, env, proj)
    t.wait("shift+tab to cycle")
    t.type("/mode")
    t.wait("Hands-off…")
    t.key(b"\x1b[C\r")                    # right to Auto, Enter opens its presets
    t.wait("Auto:")
    t.key(b"agg")
    t.wait("1 of 1")
    t.key(b"\r")
    t.wait("Auto · Aggressive")
    t.type("/mode")
    t.wait("edits and safe commands")
    t.key(b"\x1b")
    t.type("/status")
    t.wait("auto mode")
    assert "Auto · Aggressive" in t.shown.lines()[-1]
    t.type("/quit")
    assert t.close() == 0


def test_mode_menu_starts_hands_off_in_a_typed_folder(fake, proj, term, tmp_path):
    env = _xterm(fake({}))
    _trust(env, proj)
    (tmp_path / "raw photos").mkdir()
    t = term(AGENT, env, proj)
    t.wait("shift+tab to cycle")
    t.type("/mode")
    t.wait("Hands-off…")
    t.key(b"\x1b[C\x1b[C\r")              # to Hands-off, Enter opens its folders: the git project is ticked
    t.wait("+ folder")
    t.key(b"+\r")
    t.wait("add folder: ")
    t.key(f"{tmp_path}/raw\t".encode())   # Tab completes, a space in the name and all
    t.wait("photos")
    t.key(b"\r")
    t.wait("■ …/raw photos")
    t.key(b"\r")
    t.wait("shift+tab leaves")
    t.type("/status")
    t.wait("hands-off mode")
    t.type("/quit")
    assert t.close() == 0


@pytest.mark.skipif(sandbox_argv("true", [Path("/tmp")], Path("/tmp")) is None, reason="no usable bwrap: running a script asks")
def test_hands_off_works_in_a_second_project_and_offers_it_again(fake, proj, term, tmp_path):
    """Two projects at once, such as a pipeline and its web page: edit, run and commit in the added one without a question."""
    web = tmp_path / "home" / "web"
    git = ["git", "-C", str(web), "-c", "user.name=t", "-c", "user.email=t@localhost"]
    calls = [("write_file", {"path": f"{web}/cart.py", "content": "print(6 * 7)\n"}),
             ("run_command", {"command": f"cd {web} && {sys.executable} -B cart.py > out.txt"}),
             ("run_command", {"command": f"cd {web} && git switch -c mentat/cart && git add -A && git commit -m 'Add the cart'"})]
    turns = [{"steps": [{"tool": {"name": n, "arguments": a}}]} for n, a in calls]
    env = _xterm(fake({"turns": [{"when": "cart", "steps": [{"tool": {"name": "dispatch_worker", "arguments": {}}}]}, *turns, {"steps": [{"say": "Both projects are fine."}]}]}))
    _trust(env, proj)
    subprocess.run(["git", "init", "-q", "-b", "main", str(web)], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "init"], check=True)
    for k, v in (("user.name", "t"), ("user.email", "t@localhost")):
        subprocess.run([*git, "config", k, v], check=True)
    agent = [a for a in AGENT if a != "--incognito"]  # a ghost chat remembers no folders
    t = term(agent, env, proj)
    t.wait("shift+tab to cycle")
    t.type("/mode")
    t.wait("Hands-off…")
    t.key(b"\x1b[C\x1b[C\r")
    t.wait("+ folder")
    t.key(b"+\r")
    t.wait("add folder: ")
    t.key(b"~/web\r")
    t.wait("■ ~/web")
    t.key(b"\r")
    t.wait("shift+tab leaves")
    t.type("add the cart")
    t.wait("Both projects are fine.")     # a question would hold the run here
    t.wait("✓ ")      # the run is over: /quit waits for that
    assert (web / "out.txt").read_text() == "42\n"
    assert "Add the cart" in subprocess.run([*git, "log", "--oneline"], capture_output=True, text=True).stdout
    t.type("/quit")
    assert t.close() == 0
    t = term(agent, env, proj)            # next time both are ticked again
    t.wait("shift+tab to cycle")
    t.type("/mode")
    t.wait("Hands-off…")
    t.key(b"\x1b[C\x1b[C\r")
    t.wait("■ ~/web")


def test_shift_tab_leaves_hands_off(fake, proj, term, tmp_path):
    env = _xterm(fake({}))
    _trust(env, proj)
    zone = tmp_path / "zone"
    zone.mkdir()
    t = term([*AGENT, "--hands-off", str(zone), "--hands-off", "/"], env, proj)
    t.wait("Hands-off in ")
    t.wait("Hands-off won't take /")
    assert "Hands-off won't take /" in t.shown.all(), "still there once the box is open"
    t.type("/status")
    t.wait("hands-off mode")
    t.key(b"\x1b[Z")
    t.wait("ask mode: read-only")
    t.type("/quit")
    assert t.close() == 0


def test_standard_commands_and_keys(fake, proj, term):
    env = _xterm(fake({"turns": [{"when": "two", "steps": [{"say": "Got two lines."}]},
                                 {"when": "again", "steps": [{"say": "Again."}]}]}))
    _trust(env, proj)
    t = term(AGENT, env, proj)
    t.wait("shift+tab to cycle")
    t.key(b"/he\t\r")                      # Tab completes /help
    t.wait("/status")
    t.wait("Alt+Enter new line")
    t.key(b"/status\r")
    t.wait("context 0 of")
    t.key(b"/model nope:1b\r")
    t.wait("nope:1b isn't installed")
    t.key(b"line one\x1b\rtwo\r")          # Alt+Enter adds a line, Enter sends both
    t.wait("Got two lines.")
    t.wait("✓ ")
    t.key(b"say again\r")
    t.wait("Again.")
    t.key(b"\x1b[A\x1b[A\x1b[A\x1b[A")      # Up walks back through history
    t._read(1)
    assert "/model nope:1b" in t.text.split("Again.")[-1]
    t.key(b"\x03")                          # Ctrl-C clears the line
    t.key(b"\x03")                          # on an empty line it asks for a second one
    t.wait("press Ctrl-C again to exit")
    t.key(b"\x03")
    assert t.close() == 0
    reqs = [json.loads(x) for x in (proj.parent / "requests.jsonl").read_text().splitlines()]
    assert any("line one\ntwo" in json.dumps(r) or "line one\\ntwo" in json.dumps(r) for r in reqs)
    hist = Path(env["HOME"]) / ".local" / "share" / "mentat" / "cli-history"
    assert not hist.exists()  # AGENT runs --incognito: no history on disk


def test_history_is_kept_across_sessions(fake, proj, term):
    env = _xterm(fake({}))
    _trust(env, proj)
    args = [a for a in AGENT if a != "--incognito"]
    t = term(args, env, proj)
    t.wait("shift+tab to cycle")
    t.key(b"/status\r")
    t.wait("context 0 of")
    t.key(b"/exit\r")
    assert t.close() == 0
    t = term(args, env, proj)
    t.wait("shift+tab to cycle")
    t.key(b"\x1b[A")
    t._read(1)
    assert "/exit" in t.text.split("shift+tab to cycle")[-1]   # the last line typed last time
    t.key(b"\x03\x03\x03")
    assert t.close() == 0


def test_repo_map_stops_in_a_huge_folder(tmp_path):
    """Started in a home folder, the first look at the project read every file under it (6 s on one computer)."""
    from mentat import agent
    for i in range(30):
        d = tmp_path / f"d{i:02}"
        d.mkdir()
        for j in range(20):
            (d / f"m{j}.py").write_text(f"def f{j}():\n    pass\n")
    full = agent.repo_map(tmp_path, max_files=1000, max_chars=100000)
    capped = agent.repo_map(tmp_path, max_files=1000, max_chars=100000, max_scan=100)
    assert "d00/" in capped and "d29/" not in capped and "d29/" in full


def test_piped_once_prints_only_the_answer_and_fixes_sampling(fake, proj, tmp_path):
    """#375: banner and thinking go to stderr when stdout is a pipe. #376: --temperature/--seed reach the engine."""
    env = fake({"turns": [{"when": "triage", "steps": [{"think": "pondering the labels"}, {"say": '{"Type": "Bug"}'}]}]})
    r = run([*AGENT, "--plan", "--once", "--temperature", "0", "--seed", "7", "triage this"], env, proj)
    assert r.returncode == 0, r.stderr
    assert r.stdout == '{"Type": "Bug"}\n', repr(r.stdout)
    assert "pondering" in r.stderr and "mentat" in r.stderr
    chats = [json.loads(l) for l in (tmp_path / "requests.jsonl").read_text().splitlines() if '/chat/completions' in l]
    assert chats and all(c["options"].get("temperature") == 0 and c["options"].get("seed") == 7 for c in chats)


def test_answer_left_in_thinking_reaches_piped_stdout(fake, proj):
    """#380: the model only thinks, twice. The CLI asks once, then prints the end of the thinking, not a blank."""
    env = fake({"turns": [{"when": "triage", "steps": [{"think": "musing\n\nAnswer: Bug"}]},
                          {"when": "Automatic note", "steps": [{"think": "still musing\n\nAnswer: Bug"}]}]})
    r = run([*AGENT, "--plan", "--once", "triage this"], env, proj)
    assert r.returncode == 0, r.stderr
    assert r.stdout.startswith("(mentat: the model wrote no reply") and r.stdout.rstrip().endswith("Answer: Bug"), r.stdout


@pytest.mark.parametrize("bad", [["--temperature", "nan"], ["--temperature", "inf"], ["--temperature", "-1"], ["--seed", "-3"]])
def test_sampling_flags_reject_bad_values(bad, fake, proj):
    r = run([*AGENT, *bad, "--once", "x"], fake({}), proj)
    assert r.returncode == 2 and "finite number" in r.stderr, r.stderr


# ---------- the thinking line (#536) ----------

def _slow(fake, proj) -> dict:
    env = _xterm(fake({"turns": [{"when": "slow", "steps": [{"pause": 2500}, {"say": "Pong."}]}] * 2}))     # a turn answers once
    env["NO_COLOR"] = "1"
    _trust(env, proj)
    return env


def test_the_status_row_says_what_mentat_does(fake, proj, term):
    t = term(AGENT, _slow(fake, proj), proj)
    t.wait("shift+tab to cycle")
    t.type("slow one")
    t.wait("thinking · 1s")
    assert "Pong." not in t.shown.all()
    t.wait("Pong.")
    t.wait("✓ ")
    assert "slow one" in t.shown.all() and "thinking" not in t.shown.all()
    t.type("/quit")
    assert t.close() == 0


def test_ctrl_c_stops_a_run_and_the_chat_goes_on(fake, proj, term):
    t = term(AGENT, _slow(fake, proj), proj)
    t.wait("shift+tab to cycle")
    t.type("slow one")
    t.wait("thinking · ")
    t.key(b"\x03")
    t.wait("stopped")
    t.type("slow two")
    end = time.time() + 30
    while "thinking · " not in t.shown.all() and time.time() < end:     # wait() would find the first run's
        t._read(0.1)
    os.kill(t.pid, signal.SIGINT)       # with nothing to stop it ends the chat
    while t.shown.all().count("stopped") < 2 and time.time() < end:
        t._read(0.1)
    t.type("/status")
    t.wait("context 0 of")
    assert "Pong." not in t.shown.all()
    t.type("/quit")
    assert t.close() == 0


@pytest.mark.parametrize("task, says", [("ping", "Pong."), (" /status", "context 0 of"), ("  ", "")])
def test_once_in_a_terminal_ends_by_itself(fake, proj, term, task, says):
    env = _xterm(fake({"turns": [{"when": "ping", "steps": [{"say": "Pong."}]}]}))
    _trust(env, proj)
    t = term([*AGENT, "--once", task], env, proj)
    t.wait(says)
    assert t.close() == 0


def test_a_terminal_that_cannot_show_the_box_gets_a_plain_chat(fake, proj, term):
    env = {**_xterm(fake({"turns": [{"when": "ping", "steps": [{"say": "Pong."}]}]})), "TERM": "dumb"}
    _trust(env, proj)
    t = term(AGENT, env, proj)
    t.wait("edit> ")
    t.type("ping")
    t.wait("Pong.")
    t.type("/quit")
    assert t.close() == 0


def test_no_thinking_line_without_a_terminal(fake, proj):
    env = fake({"turns": [{"when": "slow", "steps": [{"pause": 500}, {"say": "Pong."}]}]})
    r = run([*AGENT, "--once", "slow one"], {**env, "TERM": "xterm-256color"}, proj)
    assert r.returncode == 0 and r.stdout == "Pong.\n", r.stdout + r.stderr
    assert "thinking ·" not in r.stdout + r.stderr
