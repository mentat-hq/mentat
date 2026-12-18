"""The `mentat` CLI on its own, with no VS Code: every subcommand, and real terminal sessions.

The agent runs as a real process (`python -m mentat ...`) against the scripted fake Ollama from
scripts/uicheck/fake_ollama.py, so no GPU or model is needed. Interactive sessions run in a pseudo
terminal (pty), the way a person (or someone over SSH) types into `mentat`.
"""

from __future__ import annotations

import json
import os
import select
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from mentat import cli

ROOT = Path(__file__).resolve().parents[1]
FAKE = ROOT / "scripts" / "uicheck" / "fake_ollama.py"
AGENT = ["--model", "fake:1b", "--incognito", "--reviewer", "off", "--no-checks"]

pytestmark = pytest.mark.skipif(os.name != "posix", reason="pty and fake Ollama tests run on Linux/macOS")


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
        return {**os.environ, "HOME": str(home), "MENTAT_OLLAMA_API": f"http://127.0.0.1:{port}",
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


class Term:
    """A mentat process in a pseudo terminal: type lines, wait for text."""

    def __init__(self, args: list[str], env: dict, cwd: Path):
        import pty

        self.buf = b""
        self.pid, self.fd = pty.fork()
        if self.pid == 0:  # child
            os.chdir(cwd)
            os.execvpe(sys.executable, [sys.executable, "-m", "mentat", *args], env)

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

    def wait(self, text: str, timeout: float = 30) -> str:
        start = len(self.buf)
        end = time.time() + timeout
        while time.time() < end:
            if text.encode() in self.buf:
                return self.text
            self._read(0.1)
        raise AssertionError(f"never saw {text!r}; output so far:\n{self.buf[start - 2000 if start > 2000 else 0:].decode(errors='replace')}")

    def type(self, line: str) -> None:
        os.write(self.fd, line.encode() + b"\n")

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
    "gpu": (["gpu", "--json"], '"ollama"'),
    "use": (["use", "fake:1b", "--dry-run"], "mentat now uses fake:1b"),
    "demo": None,  # writes ~/mentat-demo; covered by test_demo_command_no_open
    "doctor": (["doctor"], "Machine:"),
    "update": (["update", "--dry-run"], "uv tool install"),
    "try": (["try", "--status"], "dev:"),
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
    assert r.returncode == (r.returncode if name == "doctor" else 0), out


def test_version(fake, tmp_path):
    r = run(["--version"], fake({}), tmp_path)
    assert r.returncode == 0 and r.stdout.strip()


def test_gpu_reads_the_configured_ollama(fake, tmp_path):
    r = run(["gpu", "--json"], fake({}), tmp_path)
    data = json.loads(r.stdout)
    assert data["ollama"]["up"] is True, data


def test_agent_without_ollama_says_so(tmp_path):
    env = {**os.environ, "HOME": str(tmp_path), "MENTAT_OLLAMA_API": f"http://127.0.0.1:{_free_port()}"}
    r = run(AGENT + ["hi"], env, tmp_path)
    assert r.returncode == 1
    assert "Ollama isn't answering" in r.stdout + r.stderr


# ---------- banner ----------

def test_banner_without_terminal_is_plain_text_with_version(fake, proj):
    from mentat import __version__
    r = run(AGENT + ["say hello"], {**fake({"turns": [{"when": "hello", "steps": [{"say": "Hi."}]}]}),
                                   "NO_COLOR": "", "TERM": "xterm-256color"}, proj)
    assert r.returncode == 0, r.stderr
    assert "\033" not in r.stdout + r.stderr and "\r" not in r.stdout
    assert f"mentat {__version__}" in r.stdout and "fake:1b · review off" in r.stdout and "/help" in r.stdout


def test_banner_in_a_terminal_has_the_sigil_in_colour(fake, proj, term):
    from mentat import __version__
    env = {**fake({}), "TERM": "xterm-256color"}
    env.pop("NO_COLOR")
    t = term(AGENT, env, proj)
    t.wait("act>")
    head = t.text.split("act>")[0]
    assert "▀" in head and "\033[38;5;166m" in head and __version__ in head
    t.type("/quit")
    assert t.close() == 0


def test_banner_animates_on_a_roomy_colour_terminal_and_settles(fake, proj, term):
    env = {**fake({}), "TERM": "xterm-256color", "COLUMNS": "100", "LINES": "30"}
    env.pop("NO_COLOR")
    t = term(AGENT, env, proj)
    t.wait("act>")
    head = t.text.split("act>")[0]
    assert "\033[6A" in head, "the worms are redrawn in place"
    assert head.count("\033[?25l\033[?7l") == 1 and head.rstrip().endswith("\033[?25h"), "cursor hidden, then given back"
    assert head.count("\033[?7h") == 1, "line wrap comes back after the still banner"
    last = head.rsplit("\033[6A", 1)[1]
    assert "/help" in last and "fake:1b" in last and "..." not in last and "38;5;227" not in last, "still frame last"
    t.type("/quit")
    assert t.close() == 0


def test_banner_does_not_animate_on_a_narrow_terminal(fake, proj, term):
    env = {**fake({}), "TERM": "xterm-256color", "COLUMNS": "30", "LINES": "30"}
    env.pop("NO_COLOR")
    t = term(AGENT, env, proj)
    t.wait("act>")
    assert "\033[6A" not in t.text and "\033[?25l" not in t.text and "▀" in t.text
    t.type("/quit")
    assert t.close() == 0


def test_no_color_terminal_has_no_colour(fake, proj, term):
    t = term(AGENT, {**fake({}), "TERM": "xterm-256color"}, proj)  # NO_COLOR=1 from the fixture
    t.wait("act>")
    assert "\033[38;5" not in t.text and "▀" in t.text
    t.type("/quit")
    assert t.close() == 0


# ---------- non-interactive use (scripts, CI, ssh host 'cmd') ----------

def test_one_shot_task_prints_reply(fake, proj):
    env = fake({"turns": [{"when": "hello", "steps": [{"say": "Hi from the fake model."}]}]})
    r = run(AGENT + ["say hello"], env, proj)
    assert r.returncode == 0
    assert "Hi from the fake model." in r.stdout


def test_piped_tasks_run_one_per_line(fake, proj):
    env = fake({"turns": [{"when": "first", "steps": [{"say": "Answer one."}]},
                          {"when": "second", "steps": [{"say": "Answer two."}]}]})
    r = run(AGENT, env, proj, stdin="first question\n\nsecond question\n")
    assert r.returncode == 0, r.stderr
    assert "Answer one." in r.stdout and "Answer two." in r.stdout


def test_without_terminal_edits_are_refused_unless_auto_edit(fake, proj):
    script = {"turns": [{"when": "make", "steps": [{"tool": {"name": "write_file",
                                                             "arguments": {"path": "note.txt", "content": "hi\n"}}}]},
                        {"when": "make", "steps": [{"say": "Finished."}]}]}
    r = run(AGENT + ["make the note"], fake(script), proj)
    assert "not a terminal: refused" in r.stdout
    assert not (proj / "note.txt").exists()

    r = run(AGENT + ["--auto-edit", "make the note"], fake(script), proj)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (proj / "note.txt").read_text() == "hi\n"


def test_orchestrator_one_shot(fake, proj):
    env = fake({"default": "Plain answer from the orchestrator."})
    r = run(AGENT + ["--orchestrator", "what is this project"], env, proj)
    assert r.returncode == 0, r.stderr
    assert "Plain answer from the orchestrator." in r.stdout


# ---------- interactive terminal sessions ----------

def test_terminal_chat_edit_approval_and_quit(fake, proj, term):
    env = fake({"turns": [
        {"when": "hello", "steps": [{"say": "Hi from the fake model."}]},
        {"when": "make", "steps": [{"tool": {"name": "write_file", "arguments": {"path": "note.txt", "content": "hello\n"}}}]},
        {"when": "make", "steps": [{"say": "Wrote note.txt."}]},
        {"when": "skip", "steps": [{"tool": {"name": "write_file", "arguments": {"path": "nope.txt", "content": "x\n"}}}]},
        {"when": "skip", "steps": [{"say": "Left it alone."}]},
    ]})
    t = term(AGENT, env, proj)
    t.wait("act>")
    assert "ollama 127.0.0.1" in t.text
    t.type("say hello")
    t.wait("Hi from the fake model.")
    t.type("make a note")
    t.wait("Apply this change to note.txt? [y/N]")
    assert "+hello" in t.text
    t.type("y")
    t.wait("Wrote note.txt.")
    assert (proj / "note.txt").read_text() == "hello\n"
    t.type("skip this one")
    t.wait("Apply this change to nope.txt? [y/N]")
    t.type("n")
    t.wait("Left it alone.")
    assert not (proj / "nope.txt").exists()
    t.type("/undo")
    t.wait("reverted")
    assert not (proj / "note.txt").exists()
    t.type("/quit")
    assert t.close() == 0


def test_terminal_command_approval(fake, proj, term):
    env = fake({"turns": [
        {"when": "run", "steps": [{"tool": {"name": "run_command", "arguments": {"command": "touch ran.txt"}}}]},
        {"when": "run", "steps": [{"say": "Ran it."}]},
    ]})
    t = term(AGENT, env, proj)
    t.wait("act>")
    t.type("run the thing")
    t.wait("$ touch ran.txt")
    t.wait("Allow this command? [y/N]")
    t.type("y")
    # it may offer to remember the rule for this project; say no
    deadline = time.time() + 20
    while "Ran it." not in t.text and time.time() < deadline:
        if "in this project? [y/N]" in t.text and not t.text.rstrip().endswith("n"):
            t.type("n")
            t.wait("Ran it.")
            break
        t._read(0.2)
    t.wait("Ran it.")
    assert (proj / "ran.txt").exists()
    t.type("/quit")
    assert t.close() == 0


def test_terminal_modes_help_and_ctrl_d(fake, proj, term):
    t = term(AGENT, fake({}), proj)
    t.wait("act>")
    t.type("/plan")
    t.wait("PLAN: read-only")
    t.wait("plan>")
    t.type("/act")
    t.wait("ACT: edits")
    t.type("/nonsense")
    t.wait("Commands: /plan")
    t.key(b"\x04")  # Ctrl-D ends the session
    assert t.close() == 0


def test_terminal_ctrl_c_stops_a_reply_and_keeps_the_session(fake, proj, term):
    env = fake({"turns": [{"when": "slow", "steps": [{"say": "Starting"}, {"pause": 20000}, {"say": "never shown"}]},
                          {"when": "after", "steps": [{"say": "Still here."}]}]})
    t = term(AGENT, env, proj)
    t.wait("act>")
    t.type("slow answer please")
    t.wait("Starting")
    t.key(b"\x03")  # Ctrl-C
    t.wait("(stopped)", timeout=15)
    t.type("after the stop")
    t.wait("Still here.")
    assert "never shown" not in t.text
    t.type("/quit")
    assert t.close() == 0


def test_repo_map_stops_in_a_huge_folder(tmp_path):
    """Started in a home folder, the first look at the project read every file under it (6 s on odin)."""
    from mentat import agent
    for i in range(30):
        d = tmp_path / f"d{i:02}"
        d.mkdir()
        for j in range(20):
            (d / f"m{j}.py").write_text(f"def f{j}():\n    pass\n")
    full = agent.repo_map(tmp_path, max_files=1000, max_chars=100000)
    capped = agent.repo_map(tmp_path, max_files=1000, max_chars=100000, max_scan=100)
    assert "d00/" in capped and "d29/" not in capped and "d29/" in full
