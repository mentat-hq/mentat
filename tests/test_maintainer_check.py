"""scripts/maintainer_check.py: it only looks, names what is missing with a fix, and fails only for "Every push"."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import maintainer_check as mc  # noqa: E402


def test_only_the_push_group_fails_the_check(capsys):
    ok, no = (True, "a", "fix a"), (False, "b", "fix b")
    assert mc.report([("Every push", [ok]), ("UI changes", [no])]) == 0
    out = capsys.readouterr().out
    assert "fix: fix b" in out and "fix a" not in out and "Ready to push" in out
    assert mc.report([("Every push", [ok, no]), ("UI changes", [])]) == 1
    assert "Ready to push" not in capsys.readouterr().out


def test_a_bare_machine_gets_a_fix_for_everything(monkeypatch):
    monkeypatch.setattr(mc.shutil, "which", lambda tool: None)
    monkeypatch.setattr(mc, "run", lambda *cmd: (127, ""))
    monkeypatch.setattr(mc.enginebuild.ctypes, "CDLL", lambda name: (_ for _ in ()).throw(OSError(name)))
    title, push = mc.groups()[0]
    assert title == "Every push"
    assert "sudo apt-get install libgomp1 libstdc++6" in [fix for _, _, fix in push]
    assert all(not ok and fix for ok, _, fix in push[1:])   # [0] is the Python that runs this test


def test_old_node_and_personal_email_are_missing(monkeypatch):
    answers = {"--version": "v18.20.0", "user.name": "Ada", "user.email": "ada@gmail.com"}
    monkeypatch.setattr(mc, "run", lambda *cmd: (0, answers[cmd[-1]]))
    monkeypatch.setattr(mc.shutil, "which", lambda tool: f"/bin/{tool}")
    assert not mc.node()[0] and not mc.email()[0]
    answers.update({"--version": "v22.1.0", "user.email": "ada@users.noreply.github.com"})
    assert mc.node()[0] and mc.email()[0]


def test_hooks_are_read_from_the_clone(tmp_path, monkeypatch):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    monkeypatch.setattr(mc, "ROOT", tmp_path.resolve())
    assert not mc.hooks()[0]
    subprocess.run(["git", "config", "core.hooksPath", ".githooks"], cwd=tmp_path, check=True)
    assert mc.hooks()[0]


def test_it_looks_where_the_check_scripts_look():
    real, ui = ((ROOT / "scripts" / f).read_text() for f in ("vscode-real-check.mjs", "uicheck/run.mjs"))
    assert all(f'"{p}"' in real for p in mc.VSCODE) and "MENTAT_VSCODE" in real
    assert all(f'"{p}"' in ui for p in mc.CHROME) and "MENTAT_UICHECK_CHROME" in ui


def test_the_page_names_files_that_exist():
    page = (ROOT / "docs/maintainers.md").read_text()
    assert "scripts/maintainer_check.py" in page
    for link in mc.re.findall(r"\]\((?!http)([^)#]+)", page):
        assert (ROOT / "docs" / link).exists(), link
    for path in mc.re.findall(r"`((?:scripts|bench|src)/[\w/.]+)`", page):
        assert (ROOT / path).exists(), path


@pytest.mark.skipif(bool(shutil.which("gitleaks", path="/usr/bin:/bin")), reason="gitleaks is installed system-wide")
def test_the_secret_scanner_is_used_only_if_its_checksum_matches(tmp_path):
    """The first commit downloads gitleaks: a file that isn't the pinned one is never installed, and the commit stops."""
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "curl").write_text('#!/bin/sh\nwhile [ "$1" != -o ]; do shift; done\necho "not gitleaks" > "$2"\n')
    (fake / "uname").write_text('#!/bin/sh\n[ "$1" = -s ] && echo Linux || echo x86_64\n')
    for f in fake.iterdir():
        f.chmod(0o755)
    r = subprocess.run(["bash", str(ROOT / "scripts/secret-scan.sh"), "--staged"], cwd=ROOT, capture_output=True, text=True,
                       env={"PATH": f"{fake}:/usr/bin:/bin", "HOME": str(tmp_path), "XDG_CACHE_HOME": str(tmp_path / "cache")})
    assert r.returncode == 2 and "gitleaks missing" in r.stderr
    assert not list((tmp_path / "cache/mentat/bin").iterdir())
