"""mentat has one version, made at build time: BASE + the commit count (src/mentat/version.py).
The wheel carries it as metadata; nothing is committed per PR."""
import subprocess
from pathlib import Path

import mentat
from mentat import version as version_mod

ROOT = Path(__file__).resolve().parent.parent


def _git(cwd, *a):
    subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)


def test_version_is_major_minor_and_commit_count(tmp_path, monkeypatch):
    monkeypatch.delenv("MENTAT_VERSION", raising=False)
    assert version_mod.build_version(tmp_path) == "0.2.0"  # no git: patch 0, never a fake newer version
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", ".")
    for i in range(3):
        _git(tmp_path, "commit", "-q", "--allow-empty", "-m", str(i))
    assert version_mod.build_version(tmp_path) == "0.2.3"
    shallow = tmp_path.parent / (tmp_path.name + "-shallow")
    subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{tmp_path}", str(shallow)], check=True)
    assert version_mod.build_version(shallow) == "0.2.0"  # a shallow clone's count would be too low
    monkeypatch.setenv("MENTAT_VERSION", "1.2.3")
    assert version_mod.build_version(tmp_path) == "1.2.3"


def test_a_checkout_says_no_commit_count():
    assert mentat.__version__ == f"{version_mod.BASE}.0"


def test_a_release_is_newer_than_the_last_one_with_the_extension(monkeypatch):
    """0.2.1145 gave its base in vscode-extension/package.json. `mentat update` takes only a higher version."""
    monkeypatch.delenv("MENTAT_VERSION", raising=False)
    version = version_mod.build_version(ROOT)
    assert version.endswith(".0") or tuple(map(int, version.split("."))) > (0, 2, 1145)  # .0: a shallow clone, as in CI


def test_version_in_worker_and_orchestrator_prompts(tmp_path):
    import io
    from mentat import agent
    from mentat.orchestrator import ORCHESTRATOR_SYSTEM
    a = agent.Agent(tmp_path, "m", ui=agent.JsonUI(out=io.StringIO()))
    assert f"You are mentat {mentat.__version__}" in a.messages[0]["content"]
    assert "{version_note}" in ORCHESTRATOR_SYSTEM
