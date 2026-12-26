import os
import shutil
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
    assert p.ui_changed(["README.md", "vscode-extension/panel.js"])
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


def test_real_recipes_filters_manual_and_skipped(tmp_path: Path):
    normal = tmp_path / "a.json"
    manual = tmp_path / "b.json"
    skipped = tmp_path / "c.json"
    ssh_fake = tmp_path / "d.json"
    normal.write_text('{"name": "a"}')
    manual.write_text('{"name": "b", "real": true, "sshHosts": "/tmp/manual-only"}')
    skipped.write_text('{"name": "c", "realSkip": "run.mjs only"}')
    ssh_fake.write_text('{"name": "d", "sshHosts": "/tmp/mentat-ssh-hosts"}')

    all_paths = [str(normal), str(manual), str(skipped), str(ssh_fake)]
    kept = p.real_recipes(all_paths)
    assert kept == [str(normal), str(ssh_fake)]
    assert p.ssh_host_dirs(kept) == ["/tmp/mentat-ssh-hosts"]

    cli = subprocess.run(
        [sys.executable, "-I", str(ROOT / "scripts/prepush_lib.py"), "real-recipes", *all_paths],
        text=True, capture_output=True, check=True,
    )
    assert cli.stdout.splitlines() == kept

    repo_real = sorted(str(f) for f in (ROOT / "scripts/uicheck/real").glob("*.json"))
    repo_kept = [Path(f).name for f in p.real_recipes(repo_real)]
    assert "rail-end-dot.json" in repo_kept
    assert "gemma-ssh-tmux.json" not in repo_kept
    assert "short-reply-gemma.json" not in repo_kept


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


def _running(pid: str) -> bool:
    out = subprocess.run(["ps", "-o", "stat=", "-p", pid], capture_output=True, text=True).stdout.strip()
    return bool(out) and not out.startswith("Z")


@pytest.mark.parametrize("setting, override, runs", [("true", "", True), ("yes", "", True), (None, "", False), ("false", "", False),
                                                     ("nonsense", "", False), ("true", "0", False), (None, "1", True)])
def test_real_check_runs_where_the_clone_asks_for_it(tmp_path: Path, setting, override, runs):
    """Run as a push hook does from a linked worktree: the setting sits in the main clone."""
    repo, bin_, calls = tmp_path / "repo", tmp_path / "bin", tmp_path / "calls"
    (repo / "scripts").mkdir(parents=True)
    bin_.mkdir()
    shutil.copy(ROOT / "scripts" / "prepush.sh", repo / "scripts" / "prepush.sh")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@local"]
    subprocess.run([*git, "add", "."], cwd=repo, check=True)
    subprocess.run([*git, "commit", "-qm", "x"], cwd=repo, check=True)
    tree = tmp_path / "tree"
    subprocess.run(["git", "worktree", "add", "-q", str(tree)], cwd=repo, check=True)
    if setting:
        subprocess.run(["git", "config", "mentat.realCheck", setting], cwd=repo, check=True)
    fakes = {"python3": 'case "$*" in *docs_only*) exit 1;; *verdict*) echo ok fine;; *real-recipes*) echo a.json;; *min\\(8*) echo 1;; esac',
             "node": f'echo "$*" >>{calls}', "uv": "exit 0"}
    for name, body in fakes.items():
        (bin_ / name).write_text(f"#!/bin/bash\n{body}\n")
        (bin_ / name).chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "XDG_CACHE_HOME": str(tmp_path / "cache"), "MENTAT_PREPUSH_SCOPE": "1",
           "MENTAT_PREPUSH_REAL": override, "GIT_CONFIG_GLOBAL": "/dev/null",
           "GIT_CONFIG_SYSTEM": "/dev/null", "GIT_DIR": str(repo / ".git/worktrees/tree")}
    r = subprocess.run(["bash", "scripts/prepush.sh"], cwd=tree, env=env, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert ("vscode-real-check.mjs --regions a.json" in calls.read_text()) == runs
    assert ("real VS Code check skipped" in r.stdout) != runs
    assert ("WARNING: mentat.realCheck" in r.stderr) == (setting == "nonsense")
