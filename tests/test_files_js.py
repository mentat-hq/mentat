"""vscode-extension/files.js: what the files list in full screen gets from the project."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

FILES = Path(__file__).resolve().parents[1] / "vscode-extension" / "files.js"
pytestmark = pytest.mark.skipif(not (shutil.which("node") and shutil.which("git")), reason="needs node and git")


def js(cwd, expr):
    code = f"const f = require({json.dumps(str(FILES))}); Promise.resolve({expr}).then((x) => console.log(JSON.stringify(x)))"
    return json.loads(subprocess.run(["node", "-e", code], cwd=cwd, check=True, capture_output=True, text=True, timeout=30).stdout)


def git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    for name, text in {".gitignore": "out/\n", "out/x": "x", "app/[i].js": "a\n", "app/i.js": "b\n", "top.txt": "t\n"}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    return root


def test_list_leaves_out_ignored_files_and_shows_changes(repo):
    (repo / "app/i.js").write_text("c\n")
    (repo / "new file.txt").write_text("n")
    got = js(repo, 'f.list(process.cwd(), "", ["app", "../.."])')
    assert [r["path"] for r in got["dirs"][""]] == ["app", ".gitignore", "new file.txt", "top.txt"]
    assert sorted(got["dirs"]) == ["", "app"]  # nothing above the project
    assert sorted(got["changed"]) == ["app/i.js", "new file.txt"]


def test_a_project_inside_a_repository_and_a_workers_worktree(repo, tmp_path):
    (repo / "app/i.js").write_text("c\n")
    (repo / "top.txt").write_text("c\n")
    assert js(repo / "app", 'f.list(process.cwd(), "", [])')["changed"] == ["i.js"]
    git(repo, "worktree", "add", "-q", "-b", "mentat/w", str(tmp_path / "w"))
    (tmp_path / "w/app/i.js").write_text("w\n")
    got = js(repo / "app", 'f.list(process.cwd(), "mentat/w", [])')
    assert Path(got["root"]).resolve() == (tmp_path / "w/app").resolve() and got["changed"] == ["i.js"]


def test_a_diff_is_of_one_file_even_with_a_pattern_in_its_name(repo):
    (repo / "app/i.js").write_text("c\n")
    assert js(repo, 'f.diff(process.cwd(), "app/[i].js")') == ""
    assert "+c" in js(repo, 'f.diff(process.cwd(), "app/i.js")')


def test_only_short_text_is_read(repo):
    (repo / "bin").write_bytes(b"a\0b")
    (repo / "long").write_text("\n" * 20000)
    (repo / "crlf").write_bytes(b"a\r\nb\r\n")
    assert js(repo, '["bin", "long", "app", "gone", "crlf"].map(f.readText)') == [None, None, None, None, "a\nb"]
