"""mentat has one version, made at build time: <major>.<minor> from package.json + the commit count
(src/mentat/vsix.py). The wheel carries it as metadata and inside its vsix; nothing is committed per PR."""
import json
import subprocess
import zipfile
from pathlib import Path

import mentat
from mentat import version as version_mod
from mentat import vsix

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "vscode-extension"


def _git(cwd, *a):
    subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)


def test_version_is_major_minor_and_commit_count(tmp_path, monkeypatch):
    monkeypatch.delenv("MENTAT_VERSION", raising=False)
    (tmp_path / "vscode-extension").mkdir()
    (tmp_path / "vscode-extension" / "package.json").write_text('{"version": "0.2.0"}')
    assert vsix.build_version(tmp_path) == "0.2.0"  # no git: patch 0, never a fake newer version
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", ".")
    for i in range(3):
        _git(tmp_path, "commit", "-q", "--allow-empty", "-m", str(i))
    assert vsix.build_version(tmp_path) == "0.2.3"
    shallow = tmp_path.parent / (tmp_path.name + "-shallow")
    subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{tmp_path}", str(shallow)], check=True)
    assert vsix.build_version(shallow) == "0.2.0"  # a shallow clone's count would be too low
    monkeypatch.setenv("MENTAT_VERSION", "1.2.3")
    assert vsix.build_version(tmp_path) == "1.2.3"


def test_package_json_keeps_only_major_minor():
    major, minor, patch = json.loads((EXT / "package.json").read_text())["version"].split(".")
    assert patch == "0", "the patch is the commit count at build time; don't bump package.json in a PR"
    # From source the extension reports package.json's version as-is, so the agent must say the same
    # (the Settings version row would show "Agent differs" otherwise).
    assert mentat.__version__ == f"{major}.{minor}.{patch}"


def test_vsix_has_every_extension_file_and_the_build_version(tmp_path):
    """#135: the vsix must hold every file of vscode-extension/ (a fixed list once missed media/rail.css)."""
    out = vsix.build(EXT, tmp_path / "m.vsix", "0.2.77")
    on_disk = {p.relative_to(EXT).as_posix() for p in EXT.rglob("*") if p.is_file()}
    with zipfile.ZipFile(out) as zf:
        packed = {n[len("extension/"):] for n in zf.namelist() if n.startswith("extension/")}
        assert packed == on_disk
        assert json.loads(zf.read("extension/package.json"))["version"] == "0.2.77"
        assert 'Version="0.2.77"' in zf.read("extension.vsixmanifest").decode()
        for n in on_disk - {"package.json"}:
            assert zf.read(f"extension/{n}") == (EXT / n).read_bytes(), n


def test_model_is_told_its_version(monkeypatch):
    monkeypatch.delenv("MENTAT_EXT_VERSION", raising=False)
    note = version_mod.version_note()
    assert f"mentat {mentat.__version__}" in note and "share this one version" in note
    monkeypatch.setenv("MENTAT_EXT_VERSION", mentat.__version__)
    assert "share this one version" in version_mod.version_note()
    monkeypatch.setenv("MENTAT_EXT_VERSION", "9.9.9")
    note = version_mod.version_note()
    assert "9.9.9" in note and mentat.__version__ in note and "Update mentat" in note
    assert version_mod.versions() == {"version": mentat.__version__, "ext_version": "9.9.9"}


def test_version_in_worker_and_orchestrator_prompts(tmp_path, monkeypatch):
    import io
    from mentat import agent
    from mentat.orchestrator import ORCHESTRATOR_SYSTEM
    monkeypatch.delenv("MENTAT_EXT_VERSION", raising=False)
    a = agent.Agent(tmp_path, "m", ui=agent.JsonUI(out=io.StringIO()), enable_mcp=False)
    assert f"You are mentat {mentat.__version__}" in a.messages[0]["content"]
    assert "{version_note}" in ORCHESTRATOR_SYSTEM
