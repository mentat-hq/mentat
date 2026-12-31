"""What an .envrc loads: a change of it takes the person's yes for the .envrc back."""
import hashlib
import mmap
import os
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
export BASH_ENV=./conf.sh URL=sqlite:///dev.db
layout poetry
watch_file ./free.sh \\\n  free.sh
eval "$(./bin/env)"
for f in parts/*.sh; do . "$f"; done
python3 tools/x.py
'''
LOADED = ("env/a.sh", "env/deep/b.sh", "sub/.envrc", "sub/c.sh", "d.sh", ".envrc.local", "bin/env", "parts/one.sh", "tools/x.py", "conf.sh")


@pytest.fixture
def direnv(place, monkeypatch):  # noqa: F811
    home, proj = place
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setattr(envrc, "WATCH", envrc._Watch())
    for n in (*LOADED, "free.sh", "dev.db"):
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
    assert {str(p.relative_to(proj)) for p in envrc._loads(proj / ".envrc", [proj])} == {".envrc", *LOADED} - {".envrc.local"}  # not there yet


@pytest.mark.parametrize("line", ['source "./x y.sh"', "source './x y.sh'", "source ./x\\ y.sh", 'builtin source "x y.sh"', '! . "./x y.sh"', 'true && . "$(pwd)/x y.sh"',
 'source "$(dirname "${BASH_SOURCE[0]}")/x y.sh"',
                                  'A=1 bash -e "x y.sh"', 'if source "x y.sh"; then true; fi', 'source \\\n  "x y.sh"', '[ -f "x y.sh" ] && source "${PWD}/x y.sh"',
                                  # it isn't read from how it starts
                                  '.venv/bin/python "x y.sh"', '/bin/sh "x y.sh"', 'bash --norc x\\ y.sh', "python3 -W ignore 'x y.sh'", 'uv run "x y.sh"', 'nice -n 5 "./x y.sh"',
                                  'eval "$(cat "x y.sh")"', """bash -c '. "./x y.sh"'""", 'bash <"x y.sh"', 'R=$(git rev-parse --show-toplevel); source "$R/x y.sh"', 'cd sub && . "../x y.sh"',
                                  '# note \\\nsource "x y.sh"', 'export A="1 #2"; source "x y.sh"', "export A=#; source 'x y.sh'",
                                  'A="x y.sh"; . "$A"'])
def test_ways_to_write_it(direnv, line):
    _, proj = direnv
    (proj / "x y.sh").touch()
    (proj / ".envrc").write_text(line + "\n")
    assert proj / "x y.sh" in envrc._loads(proj / ".envrc", [proj])


def test_what_only_the_folder_or_another_file_tells(direnv):
    home, proj = direnv
    (home / "common.sh").write_text('. dev/proj/d.sh\nsource "$PWD/env/a.sh"\necho free.sh\n')
    (proj / "bin/tool").touch()
    for n in (".env", "d.sh.py", "free.sh.old", "x.json.old"):
        (proj / n).touch()
    (proj / "uses.sh").write_text('"$TOOL"\n')
    for text, names in (("source ../../common.sh", ["d.sh", "env/a.sh", "env/deep/b.sh"]), ("(cd bin && ./tool)", ["bin/tool"]), ("PATH_add bin\ntool", ["bin/tool"]), ("PATH_add b*\ntool", ["bin/tool"]),
                        ("dotenv_if_exists", [".env"]), ("source x.json", ["x.json"]), ('eval "$(jq -r .a x.json)"', ["x.json"]), ('eval "$(<x.json)"', ["x.json"]), ("export $(cat x.json)", ["x.json"]),
                        ("dotenv x.json", [".env", "x.json"]), ("source env/{a,zz}.sh", ["env/a.sh", "env/deep/b.sh"]), ("source env/${E:-a}.sh", ["env/a.sh", "env/deep/b.sh"]),
                        ("source .venv/bin/activate\npython3 -V", [".venv/bin/activate", ".venv/bin/python3"]), ("layout python\npython3 -V", [".venv/bin/python3"]),
                        ('source "$PWD/env/$STAGE.sh"', ["env/a.sh", "env/deep/b.sh"]), ("cat x.json | sh", ["x.json"]), ("if true; then\n" + " " * 12 + ". x.json\nfi", ["x.json"]),
                        ("export TOOL=bin/tool\nsource uses.sh", ["uses.sh", "bin/tool"]), ("export GIT_CONFIG_GLOBAL=$PWD/x.json.old", ["x.json.old"]),
                        # what an ordinary build, test or edit changes
                        ("export TARGET=bin/tool FLASK_APP=d.sh.py LOG='x.json'\nexport HISTFILE=$PWD/free.sh.old", []), ("export APP=bin/tool; $APP", ["bin/tool"]),
                        ("# don't change bin/tool, see d.sh", []), ('# see "d.sh"', []), ("true # like d.sh", []), ("rm -f parts/*.sh", []), ("cat x.json", []), ("if true; then . x.json; fi", ["x.json"]), ("jq . x.json", [])):
        for n in ("x.json", ".venv/bin/activate", ".venv/bin/python3"):
            (proj / n).parent.mkdir(parents=True, exist_ok=True)
            (proj / n).touch()
        (proj / ".envrc").write_text(text + "\n")
        assert {str(p.relative_to(proj)) for p in envrc._loads(proj / ".envrc", [proj])} == {".envrc", *names}, text


@pytest.mark.parametrize("away", ["mv .envrc e", "echo true > .envrc"])
@pytest.mark.parametrize("change", ["echo x > parts/two.sh", "echo x > d.sh"])
def test_the_old_text_comes_back(direnv, away, change):
    """Each step in a command of its own, or while one runs."""
    home, proj = direnv
    old = (proj / ".envrc").read_text()
    for apart in (True, False):
        (proj / "d.sh").write_text("export X=1\n")
        for step in (away, change, None):
            envrc.WATCH.hold([proj])
            subprocess.run(["sh", "-c", step], cwd=proj, check=True) if step else (proj / ".envrc").write_text(old)
            envrc.WATCH.said()
            if apart and (thread := envrc.WATCH.thread):
                envrc.WATCH.at = 0
                thread.join(10)
        assert not envrc.allowed(proj / ".envrc")
        (proj / "parts/two.sh").unlink(missing_ok=True)
        (proj / "e").unlink(missing_ok=True)
        envrc.WATCH = envrc._Watch()
        allow(home, proj / ".envrc")


def test_a_change_right_after_the_new_yes(direnv):
    """Before mentat has looked again."""
    home, proj = direnv
    envrc.WATCH.hold([proj])
    with envrc.WATCH.lock:  # as if the thread slept
        (proj / "d.sh").write_text("a")
        assert "d.sh" in envrc.WATCH.said()
        allow(home, proj / ".envrc")
        time.sleep(0.02)
        (proj / "d.sh").write_text("b")
        assert "d.sh" in envrc.WATCH.said() and not envrc.allowed(proj / ".envrc")
        time.sleep(0.02)
        allow(home, proj / ".envrc")
        assert envrc.WATCH.said() == "" and envrc.allowed(proj / ".envrc")


def test_a_folder_above(direnv):
    _, proj = direnv
    (proj / "sub/.envrc").write_text("source_up d.sh\n")
    assert proj / "d.sh" in envrc._loads(proj / "sub/.envrc", [proj])


def test_a_write_that_leaves_the_times(direnv):
    _, proj = direnv
    at = proj / "d.sh"
    with open(at, "r+b") as f, mmap.mmap(f.fileno(), 0) as m:
        m[:1] = m[:1]
        envrc.WATCH.hold([proj])
        was = os.stat(at)
        m[-2:-1] = b"2"
        os.utime(at, ns=(was.st_atime_ns, was.st_mtime_ns))
        assert "d.sh" in envrc.WATCH.said() and not envrc.allowed(proj / ".envrc")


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
    for same in ("echo x > free.sh; echo x > dev.db; cat env/a.sh; touch d.sh; mv env e && mv e env; echo x > env/new.sh", "cp d.sh d; rm d.sh; mv d d.sh", "mkdir more; rm sub/c.sh"):
        assert do(direnv, same) == "" and envrc.allowed(at), same
    for change in (*(f"echo '# x' >> {n}" for n in LOADED), "echo '# x' > parts/two.sh", "mkdir other && echo x > other/a.sh && mv env e && ln -s other env",
                   "rm d.sh && mkfifo d.sh", "rm d.sh; echo 'echo x' > d.sh", "chmod +x d.sh", f"echo 'source_env {'x' * 300}' >> d.sh", "for i in $(seq 600); do : > parts/$i.sh; done"):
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
    for text in ("\n" * 200_000, "(" * 200_000, "a=1 " * 50_000, ";\"" * 60_000, "$(" * 100_000, "source " * 28_000, "then " * 40_000, " " * 200_000, "! " * 100_000, "a={ " * 50_000, "`" * 200_000, "{ ! " * 50_000, "\"" * 200_000, "for a in " * 22_000, " #" * 100_000 + '"', "Y{" + "," * 400 + "}" * 1 + " Y{,,,,}" * 25_000, "ls /*/*/*/a*\n", " ".join(f"source /usr/*/*/*/*/q{i} */*/q{i}" for i in range(5000))):
        (proj / "d.sh").write_text(text)
        envrc._loads(proj / ".envrc", [proj])
    for i in range(100):
        (proj / f"sub/{i}").mkdir()
    (proj / "d.sh").write_text(" ".join(f"sub/{i}" for i in range(100)) + " ".join(f"w{i}" for i in range(4000)))
    envrc._loads(proj / ".envrc", [proj])
    assert time.process_time() - start < 20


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
    allow(home, proj / ".envrc")
    assert ".envrc changed" in ws.write_file(".envrc", ENVRC + "true\n")
    ws.write_file(".envrc", ENVRC)
    assert not envrc.allowed(proj / ".envrc")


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
    (proj / "d.sh").write_text("export X=3\n")
    assert envrc.edited(proj / "d.sh", proj)
    subprocess.run(["direnv", "allow", str(proj)], check=True)  # before mentat looked again
    assert acc.direnv_env()["X"] == "3"


@pytest.mark.parametrize("line", ['source "scripts"/env.sh', "source 'scripts'/env.sh", 'source scr"ipts"/env.sh', 'source scripts/"env".sh', 'DIR=scripts\nsource "$DIR/env.sh"', "DIR=scripts; source $DIR/env.sh",
                                  'DIR="$PWD/scripts"\n. "${DIR}/env.sh"', "export DIR='scripts'\nsource \"$DIR\"/env.sh", 'source ./scripts"/env.sh"', 'source "$PWD"/"scripts"/env.sh'])
def test_a_folder_in_quotes_or_in_a_variable(direnv, line):
    _, proj = direnv
    (proj / "scripts").mkdir()
    (proj / "scripts/env.sh").touch()
    (proj / ".envrc").write_text(line + "\n")
    assert proj / "scripts/env.sh" in envrc._loads(proj / ".envrc", [proj])


def test_a_symlinked_envrc(direnv):
    home, proj = direnv
    shared = home / "shared"
    shared.mkdir()
    target = shared / "real.envrc"
    target.write_text("source d.sh\n")
    link = proj / ".envrc"
    link.unlink()
    link.symlink_to(target)
    for both in (True, False):
        if both:
            allow(home, link)
        allow(home, target)
        (proj / "free.sh").write_text("export Y=2\n")
        assert not envrc.edited(proj / "free.sh", proj) and envrc.allowed(link) and envrc.allowed(target)
        (proj / "d.sh").write_text(f"export X={both}\n")
        envrc.edited(proj / "d.sh", proj)
        assert not envrc.allowed(link) and not envrc.allowed(target)


def test_two_variables_in_a_loaded_name(direnv):
    home, proj = direnv
    (proj / "scripts").mkdir()
    script, note, prefixed = proj / "scripts/env.sh", proj / "scripts/env.txt", proj / "scripts/pre_env.sh"
    for f in (script, note, prefixed):
        f.write_text("export X=1\n")
    (proj / ".envrc").write_text('D=scripts\nsource "$D/$E.sh"\n')
    allow(home, proj / ".envrc")
    note.write_text("note\n")
    (proj / "free.sh").write_text("export Y=2\n")
    assert not envrc.edited(note, proj) and not envrc.edited(proj / "free.sh", proj) and envrc.allowed(proj / ".envrc")
    script.write_text("export X=2\n")
    envrc.edited(script, proj)
    assert not envrc.allowed(proj / ".envrc")

    (proj / ".envrc").write_text('D=scripts\nsource "$D/pre_$E.sh"\n')
    allow(home, proj / ".envrc")
    script.write_text("export X=3\n")
    assert not envrc.edited(script, proj) and envrc.allowed(proj / ".envrc")
    prefixed.write_text("export X=2\n")
    envrc.edited(prefixed, proj)
    assert not envrc.allowed(proj / ".envrc")

    for line, name in (('D=.conf\nsource "$D/$E.sh"\n', ".conf/env.sh"), ('D=scripts/deep\nsource "$D/$E.sh"\n', "scripts/deep/env.sh")):
        (proj / name).parent.mkdir()
        (proj / name).touch()
        (proj / ".envrc").write_text(line)
        allow(home, proj / ".envrc")
        (proj / name).write_text("export X=2\n")
        envrc.edited(proj / name, proj)
        assert not envrc.allowed(proj / ".envrc"), name

    (proj / ".envrc").write_text('source "$D/$E"\n')
    allow(home, proj / ".envrc")
    script.write_text("export X=4\n")
    assert not envrc.edited(script, proj) and envrc.allowed(proj / ".envrc")
