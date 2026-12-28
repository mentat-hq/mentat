"""What an .envrc loads: a change of it takes the person's yes for the .envrc back."""
import hashlib
import shutil
import subprocess
import time

import pytest

from mentat import access as access_mod, agent, approvals, envrc, sietch
from test_sietch import place, real  # noqa: F401


def allow(home, at):
    d = home / ".local/share/direnv/allow"
    d.mkdir(parents=True, exist_ok=True)
    (d / hashlib.sha256(f"{at}\n".encode() + at.read_bytes()).hexdigest()).write_text(f"{at}\n")


ENVRC = '''source env/a.sh
if true; then source "$PWD"/d.sh; fi
source_env sub
source_env_if_exists .envrc.local
# source free.sh
dotenv
export CONFIG=./free.sh
layout poetry
watch_file ./free.sh
eval "$(./bin/env)"
for f in parts/*.sh; do . "$f"; done
python3 tools/x.py
'''
LOADED = ("env/a.sh", "env/deep/b.sh", "sub/.envrc", "sub/c.sh", "d.sh", ".envrc.local", "bin/env", "parts/one.sh", "tools/x.py")


@pytest.fixture
def direnv(place, monkeypatch):  # noqa: F811
    home, proj = place
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setattr(envrc, "WATCH", envrc._Watch())
    for n in (*LOADED, "free.sh"):
        (proj / n).parent.mkdir(parents=True, exist_ok=True)
        if n != ".envrc.local":
            (proj / n).write_text("export X=1\n")
    (proj / "env/a.sh").write_text(". env/deep/b.sh\n")
    (proj / "sub/.envrc").write_text("source ./c.sh\n")
    (proj / ".envrc").write_text(ENVRC)
    allow(home, proj / ".envrc")
    yield home, proj
    sietch.ROOM.close()


def test_what_an_envrc_loads(direnv):
    _, proj = direnv
    assert {str(p.relative_to(proj)) for p in envrc._loads(proj / ".envrc", [proj])} == {".envrc", *LOADED}


@pytest.mark.parametrize("line", ['source "./x y.sh"', "source './x y.sh'", "source ./x\\ y.sh", 'builtin source "x y.sh"', '! . "./x y.sh"', 'true && . "$(pwd)/x y.sh"',
 'source "$(dirname "${BASH_SOURCE[0]}")/x y.sh"',
                                  'A=1 bash -e "x y.sh"', 'if source "x y.sh"; then true; fi', 'source \\\n  "x y.sh"', '[ -f "x y.sh" ] && source "${PWD}/x y.sh"'])
def test_ways_to_write_it(direnv, line):
    _, proj = direnv
    (proj / "x y.sh").touch()
    (proj / ".envrc").write_text(line + "\n")
    assert proj / "x y.sh" in envrc._loads(proj / ".envrc", [proj])


def do(place, command):  # noqa: F811
    """What mentat says after it."""
    home, proj = place
    had = sietch.repositories([proj])
    r = subprocess.run(approvals.sandbox_argv(command, [proj], proj, home), capture_output=True, text=True, timeout=30, check=False)
    assert r.returncode == 0, r.stderr
    return sietch.settle([proj], had)


@real
def test_a_changed_script_needs_a_new_yes(direnv):
    home, proj = direnv
    at = proj / ".envrc"
    for same in ("echo x > free.sh; cat env/a.sh; touch d.sh; mv env e && mv e env; echo x > env/new.sh", "cp d.sh d; rm d.sh; mv d d.sh", "mkdir more; rm sub/c.sh"):
        assert do(direnv, same) == "" and envrc.allowed(at), same
    for change in (*(f"echo '# x' >> {n}" for n in LOADED), "echo '# x' > parts/two.sh", "mkdir other && echo x > other/a.sh && mv env e && ln -s other env",
                   "rm d.sh && mkfifo d.sh", "rm d.sh; echo 'echo x' > d.sh", f"echo 'source_env {'x' * 300}' >> d.sh", "for i in $(seq 600); do : > parts/$i.sh; done"):
        said = do(direnv, change)
        assert not envrc.allowed(at) and "direnv allow" in said, (change, said)
        allow(home, at)
        assert do(direnv, "true") == "" and envrc.allowed(at)


@real
def test_a_program_left_running(direnv):
    home, proj = direnv
    assert do(direnv, "(sleep 1; echo '# x' >> d.sh; sleep 30) >/dev/null 2>&1 &") == "" and envrc.allowed(proj / ".envrc")
    end = time.monotonic() + 10
    while envrc.allowed(proj / ".envrc") and time.monotonic() < end:
        time.sleep(0.05)
    assert not envrc.allowed(proj / ".envrc") and "d.sh" in do(direnv, "true")


def test_a_long_text_takes_no_time(direnv):
    _, proj = direnv
    start = time.process_time()
    for text in ("\n" * 200_000, "(" * 200_000, "a=1 " * 50_000, ";\"" * 60_000, "$(" * 100_000, "source " * 28_000, "then " * 40_000, " " * 200_000, "! " * 100_000, "a={ " * 50_000, "`" * 200_000, "{ ! " * 50_000, "\"" * 200_000, "for a in " * 22_000):
        (proj / "d.sh").write_text(text)
        envrc._loads(proj / ".envrc", [proj])
    assert time.process_time() - start < 10


def test_a_folder_that_joins_later(direnv):
    home, proj = direnv
    (proj.parent / "shared").mkdir()
    (proj.parent / "shared/e.sh").touch()
    (proj / ".envrc").write_text("source ../shared/e.sh\nsource d.sh\n")
    allow(home, proj / ".envrc")
    envrc.WATCH.hold([proj])
    envrc.WATCH.hold([proj, proj.parent / "shared"])
    assert envrc.WATCH.said() == "" and envrc.allowed(proj / ".envrc")
    (proj.parent / "shared/e.sh").write_text("x")
    assert "e.sh" in envrc.WATCH.said() and not envrc.allowed(proj / ".envrc")


def test_the_home_folder_as_the_project(direnv):
    home, proj = direnv
    envrc.WATCH.hold([home])
    (proj / "d.sh").write_text("export Y=2\n")
    assert envrc.WATCH.said() == "" and envrc.allowed(proj / ".envrc")


def test_the_persons_own_change_counts_for_nothing(direnv):
    _, proj = direnv
    envrc.WATCH.hold([proj])
    thread, envrc.WATCH.at = envrc.WATCH.thread, 0
    thread.join(10)
    (proj / "d.sh").write_text("export Y=2\n")
    envrc.WATCH.hold([proj])
    assert envrc.WATCH.said() == "" and envrc.allowed(proj / ".envrc")


def test_an_edit_needs_a_new_yes_too(direnv):
    from mentat.workspace import Workspace
    home, proj = direnv
    ui = agent.JsonUI(auto_edit=True)
    ui.hands_off, ui.access = [proj], access_mod.Access(proj)
    ui.check_diagnostics = lambda *a: []
    ws = Workspace(proj, ui)
    assert "direnv" not in ws.write_file("free.sh", "export X=1\n") and envrc.allowed(proj / ".envrc")
    assert "direnv allow" in ws.write_file(".envrc.local", "export X=1\n") and not envrc.allowed(proj / ".envrc")


@pytest.mark.skipif(not shutil.which("direnv"), reason="no direnv")
def test_the_real_direnv(direnv, monkeypatch):
    home, proj = direnv
    for d in (home / ".local/share/direnv/allow").iterdir():
        d.unlink()
    (proj / ".envrc").write_text("source d.sh\n")
    monkeypatch.setenv("HOME", str(home))
    acc = access_mod.Access(proj)
    assert acc.direnv_env() is None
    subprocess.run(["direnv", "allow", str(proj)], check=True)
    assert envrc.allowed(proj / ".envrc") and acc.direnv_env()["X"] == "1"
    (proj / "d.sh").write_text("export X=2\n")
    assert envrc.edited(proj / "d.sh", proj)
    assert subprocess.run(["direnv", "exec", str(proj), "true"], capture_output=True, check=False).returncode
    assert acc.direnv_env()["X"] == "1"  # the last one that the person allowed
    subprocess.run(["direnv", "allow", str(proj)], check=True)
    assert acc.direnv_env()["X"] == "2"
