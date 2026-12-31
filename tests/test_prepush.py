import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from mentat import workspace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepush_lib as p  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def test_verdict_ok_warn_fail():
    assert p.verdict(82, 80, 900) == ("ok", "tests 82 s (base 80 s, +2%)")
    assert p.verdict(100, 80, 900)[0] == "warn"
    assert p.verdict(125, 80, 900)[0] == "warn"  # advisory, never fail
    assert p.verdict(790, 800, 900)[0] == "warn"  # within 2 min of the timeout
    assert p.verdict(50, None, 900) == ("ok", "tests 50 s (no baseline yet)")


def test_ui_and_docs_detection():
    assert p.ui_changed(["README.md", "src/mentat/page/media/panel.css"])
    assert not p.ui_changed(["src/mentat/agent.py"])
    assert p.docs_only(["README.md", "docs/a.png"]) and not p.docs_only(["README.md", "src/x.py"])
    assert not p.docs_only([])


def test_hook_and_script_exist_and_parse():
    for f in (".githooks/pre-push", "scripts/prepush.sh"):
        assert (ROOT / f).stat().st_mode & 0o111
        assert subprocess.run(["bash", "-n", str(ROOT / f)]).returncode == 0


def test_hook_skips_branch_deletes():
    r = subprocess.run([str(ROOT / ".githooks/pre-push")], input="(delete) " + "0" * 40 + " refs/heads/x " + "1" * 40 + "\n",
                       text=True, capture_output=True)
    assert r.returncode == 0 and not r.stdout


def test_hook_skips_only_a_push_that_changes_no_file(tmp_path: Path):
    def git(*a):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=tmp_path, check=True, text=True, capture_output=True).stdout.strip()
    git("init", "-q")
    (tmp_path / "scripts").mkdir()
    gate = tmp_path / "scripts/prepush.sh"
    gate.write_text("#!/bin/sh\necho gate\n")
    gate.chmod(0o755)
    shas = []
    for message in ("Work", "Abandoned: why", "More work"):
        if message == "More work":
            (tmp_path / "f").write_text("x")
        git("add", ".")
        git("commit", "-q", "--allow-empty", "-m", message)
        shas.append(git("rev-parse", "HEAD"))
    work, empty, more = shas

    def ran(*pairs):
        lines = "".join(f"refs/heads/x {local} refs/heads/x {remote}\n" for local, remote in pairs)
        r = subprocess.run([str(ROOT / ".githooks/pre-push")], input=lines, cwd=tmp_path, text=True, capture_output=True)
        assert r.returncode == 0
        return "gate" in r.stdout
    assert not ran((empty, work))
    assert ran((more, empty)) and ran((empty, "0" * 40)) and ran((empty, "1" * 40))
    assert ran((empty, work), (more, empty)) and ran((more, empty), (empty, work)) and ran(("0" * 40, work), (more, empty))


def test_git_env_cleared_in_prepush_workspace_and_conftest():
    prepush = (ROOT / "scripts/prepush.sh").read_text()
    assert "unset" in prepush and "git rev-parse --local-env-vars" in prepush and "GIT_DIR" in prepush

    env = workspace.command_env({"GIT_DIR": "/repo/.git/worktrees/x", "GIT_WORK_TREE": "/repo", "PATH": "/usr/bin"})
    assert "GIT_DIR" not in env and "GIT_WORK_TREE" not in env
    assert env["PATH"] == "/usr/bin"

    assert "GIT_DIR" not in os.environ


def test_prepush_failure_reports_failed_lines_and_rerun_hint(tmp_path: Path):
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    sh = repo / "scripts" / "prepush.sh"
    sh.write_text((ROOT / "scripts" / "prepush.sh").read_text())
    sh.chmod(0o755)

    for args in (
        ["init", "-q"],
        ["add", "scripts/prepush.sh"],
        ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"],
    ):
        subprocess.run(["git", *args], cwd=repo, check=True)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    shims = {
        "python3": '#!/bin/sh\nif printf "%s" "$*" | grep -q "docs_only"; then exit 1; fi\nexit 0\n',
        "node": "#!/bin/sh\nexit 0\n",
        "uv": (
            '#!/bin/sh\n'
            'if printf "%s" "$*" | grep -q "pytest"; then\n'
            '  echo "FAILED tests/test_a.py::test_x - assert 1 == 2"\n'
            '  echo "ERROR tests/test_b.py"\n'
            '  echo "2 failed in 0.01s"\n'
            '  exit 1\n'
            'fi\n'
            'exit 0\n'
        ),
    }
    for name, body in shims.items():
        p_bin = bin_dir / name
        p_bin.write_text(body)
        p_bin.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    env["XDG_CACHE_HOME"] = str(tmp_path / "cache")
    r = subprocess.run([str(sh)], cwd=repo, env=env, text=True, capture_output=True)
    assert r.returncode == 1
    assert "FAILED tests/test_a.py::test_x" in r.stderr
    assert "ERROR tests/test_b.py" in r.stderr
    assert "uv run --group dev pytest -q -n 8" in r.stderr


@pytest.mark.parametrize("script", ["prepush.sh", "gpu-run.sh"])
def test_heavy_scripts_move_into_their_own_scope_once(tmp_path: Path, script):
    """A fake systemd-run notes its arguments, then runs the command: the second start must not ask again."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "systemd-run").write_text(
        f'#!/bin/bash\necho "$*" >>{tmp_path}/calls\n[ "${{@: -1}}" = true ] && exit 0\n'
        f'echo "scope=$MENTAT_PREPUSH_SCOPE$MENTAT_GPU_SCOPE" >>{tmp_path}/calls\n')
    (bin_ / "systemd-run").chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "MENTAT_PREPUSH_SCOPE": "", "MENTAT_GPU_SCOPE": ""}
    run = subprocess.run(["bash", str(ROOT / "scripts" / script), "job", "cmd"], env=env, cwd=ROOT, timeout=30,
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    probe, real, seen = (tmp_path / "calls").read_text().splitlines()
    assert probe.endswith(" true") and "--scope" in real and real.endswith("job cmd") and seen == "scope=1"
    assert ("MemoryMax=12G" in real) == (script == "prepush.sh")  # a model file counts as cache: no limit there


def test_a_stopped_push_leaves_no_test_run_or_place_in_the_queue(tmp_path: Path):
    """SIGTERM to the script alone, once while its tests run and once while it waits for another run."""
    repo, bin_ = tmp_path / "repo", tmp_path / "bin"
    (repo / "scripts").mkdir(parents=True)
    bin_.mkdir()
    shutil.copy(ROOT / "scripts" / "prepush.sh", repo / "scripts" / "prepush.sh")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    fakes = {"python3": 'case "$*" in *docs_only*) exit 1;; esac', "node": "exit 0",
             "uv": f'case "$*" in *pytest*) echo $$ >{tmp_path}/tests; exec sleep 60;; esac'}
    for name, body in fakes.items():
        (bin_ / name).write_text(f"#!/bin/bash\n{body}\n")
        (bin_ / name).chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "XDG_CACHE_HOME": str(tmp_path / "cache"),
           "MENTAT_PREPUSH_SCOPE": "1"}

    def push(err):
        return subprocess.Popen(["bash", "scripts/prepush.sh"], cwd=repo, env=env, stdout=subprocess.DEVNULL, stderr=err)

    def until(check):
        end = time.time() + 20
        while not check():
            assert time.time() < end
            time.sleep(0.05)

    def children(pid):
        return subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split()

    pid_file = tmp_path / "tests"
    first = push(subprocess.DEVNULL)
    until(lambda: pid_file.exists() and pid_file.read_text().strip())
    with open(tmp_path / "err", "w") as err:
        second = push(err)
    until(lambda: "waiting for another" in (tmp_path / "err").read_text() and children(second.pid))
    queued = children(second.pid)
    for script, left in ((second, queued), (first, [pid_file.read_text().strip()])):
        script.terminate()
        assert script.wait(10) == 143
        until(lambda pids=left: not any(_running(p) for p in pids))


def test_ctrl_c_stops_what_a_test_starts():
    r = subprocess.run(["sh", "-c", "kill -INT $$; echo still here"], capture_output=True, text=True)
    assert (r.returncode, r.stdout) == (-signal.SIGINT, "")
    assert signal.getsignal(signal.SIGQUIT) is not signal.SIG_IGN  # Ctrl+\, only asked: sending it can leave a crash report


def test_ctrl_c_works_in_tests_that_a_script_starts_in_the_background():
    """As prepush.sh starts them: with `&`, where bash has Ctrl+C ignored, and in a worker."""
    probe = f"{Path(__file__).resolve()}::{test_ctrl_c_stops_what_a_test_starts.__name__}"
    r = subprocess.run(["bash", "-c", '"$@" & wait $!', "_", sys.executable, "-m", "pytest", "-q", "-n", "1", "-p", "no:cacheprovider", probe],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "1 passed" in r.stdout, r.stdout + r.stderr


def _running(pid: str) -> bool:
    out = subprocess.run(["ps", "-o", "stat=", "-p", pid], capture_output=True, text=True).stdout.strip()
    return bool(out) and not out.startswith("Z")
