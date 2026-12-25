"""A VS Code window with several folders: mentat gets all of them, and its names and VS Code's paths find each other."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from mentat import links
from test_agent_stderr import JS
from test_projects import _repo

EXT = Path(__file__).resolve().parents[1] / "vscode-extension"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
HEAD = JS[:JS.index("provider._ensureProcess();")].replace("cp.spawn = () => (", "let spawned; cp.spawn = (cmd, args) => (spawned = args, ").replace(
    'workspaceFolders: [{ uri: uri("/tmp") }]', "workspaceFolders: JSON.parse(process.argv[2]).map((p) => ({ uri: uri(p) }))")


def node(dirs: list[Path], root: Path, js: str):
    ready = f"const ROOT = {json.dumps(str(root))}; provider._post = (m) => posted.push(m); provider._ensureProcess(); provider._lastReady = {{ root: ROOT }};"
    code = HEAD + "(async () => {" + ready + js + "process.exit(0); })().catch((e) => { console.error(e); process.exit(1); });"
    got = subprocess.run(["node", "-e", code, str(EXT / "extension.js"), json.dumps([str(d) for d in dirs])], capture_output=True, text=True, timeout=30)
    assert got.returncode == 0, got.stderr
    return json.loads(got.stdout)


@pytest.fixture
def two(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    dirs = [_repo(tmp_path / "a" / "etl", {"run.py": "x = 1\n", "lib/b.py": "y = 1\n"}), _repo(tmp_path / "b" / "frontend", {"src/main.js": "let x\n"})]
    (dirs[0] / "run.py").write_text("x = 2\n")
    (dirs[1] / "new.js").write_text("let y\n")
    return dirs, links.folder(dirs)


def test_every_folder_goes_to_mentat_and_names_lead_both_ways(two, tmp_path: Path):
    dirs, root = two
    out = node(dirs, root, """
      const seen = []; vscode.workspace.openTextDocument = async (u) => seen.push(u.fsPath); vscode.window.showTextDocument = async () => {};
      vscode.Position = vscode.Range = class {};
      vscode.languages = { getDiagnostics: (u) => { seen.push(u.fsPath); return []; } };
      const [etl, front] = JSON.parse(process.argv[2]);
      await provider._openFile("frontend/src/main.js"); await provider._openFile(etl + "/lib/b.py");
      provider._replyDiagnostics(1, "etl/run.py"); await new Promise((r) => setTimeout(r, 600));
      const names = [etl + "/lib/b.py", front + "/new.js", ROOT + "/etl/run.py", "/elsewhere/x.py"].map((f) => provider._named(f));
      console.log(JSON.stringify({ args: spawned.slice(0, 6), seen, names }));""")
    etl, front = map(str, dirs)
    assert out["args"][:5] == ["--json", "--dir", etl, "--dir", front]
    assert out["seen"] == [front + "/src/main.js", etl + "/lib/b.py", etl + "/run.py"]
    assert out["names"] == ["etl/lib/b.py", "frontend/new.js", "etl/run.py", "/elsewhere/x.py"]


def test_the_files_list_and_the_diff_cover_every_project(two):
    dirs, root = two
    out = node(dirs, root, """
      await provider._files({ op: "list", dirs: ["etl", "frontend/src"] });
      const list = posted.pop(); provider._fullScreen = true; provider._view = { visible: true };
      await provider._files({ op: "diff", path: "etl/run.py" });
      const file = posted.pop();
      provider._onWebviewMessage({ type: "attach_diff" }); provider._sendRepoHints(); await new Promise((r) => setTimeout(r, 500));
      provider._onAgentEvent({ type: "context", context: { root: ROOT, pins: [] } });
      console.log(JSON.stringify({ list, file, rest: posted }));""")
    got = out["list"]
    assert got["root"] == str(root) and sorted(got["changed"]) == ["etl/run.py", "frontend/new.js"]
    assert got["dirs"][""] == [{"path": "etl", "dir": True}, {"path": "frontend", "dir": True}]
    assert [r["path"] for r in got["dirs"]["etl"]] == ["etl/lib", "etl/run.py"] and got["dirs"]["frontend/src"] == [{"path": "frontend/src/main.js", "dir": False}]
    assert out["file"]["path"] == "etl/run.py" and out["file"]["file"] == f"{root}/etl/run.py" and "+x = 2" in out["file"]["diff"]
    kinds = {m["type"]: m for m in out["rest"]}
    assert "# etl\ndiff --git" in kinds["insert_input"]["text"] and "frontend" not in kinds["insert_input"]["text"]
    assert kinds["repo_hints"]["dirtyCount"] == 2 and kinds["context"]["context"]["root"] == "etl, frontend"


def test_one_folder_stays_as_it_was(two):
    dirs, _ = two
    (dirs[0] / "link").symlink_to(dirs[1])   # a project's own link is no second project
    out = node(dirs[:1], dirs[0], """
      console.log(JSON.stringify([spawned.slice(0, 4), provider._projects(), provider._named(ROOT + "/run.py"), provider._named(ROOT + "/link/new.js"), provider._named(ROOT)]));""")
    etl = str(dirs[0])
    assert out == [["--json", "--dir", etl, "--orchestrator"], {}, "run.py", "link/new.js", etl]


def test_folders_reached_through_a_link_or_gone_or_inside_another(two, tmp_path: Path):
    dirs, _ = two
    (tmp_path / "short").symlink_to(dirs[0])
    opened = [tmp_path / "short", dirs[1], tmp_path / "deleted"]
    out = node(opened, links.folder(dirs), """
      console.log(JSON.stringify([spawned.slice(0, 6), provider._real(ROOT + "/etl/run.py"), provider._named(provider._folders()[0] + "/run.py"), provider._label(provider._folders()[0])]));""")
    assert out == [["--json", "--dir", str(opened[0]), "--dir", str(opened[1]), "--orchestrator"], f"{opened[0]}/run.py", "etl/run.py", "etl"]
    out = node([dirs[0] / "lib", dirs[0]], links.folder([dirs[0] / "lib", dirs[0]]), """
      const [lib, etl] = JSON.parse(process.argv[2]);
      await provider._files({ op: "list", dirs: [] });
      console.log(JSON.stringify([ROOT === etl, provider._named(lib + "/b.py"), provider._named(etl + "/run.py"), posted.pop().root]));""")
    assert out == [True, "lib/b.py", "run.py", str(dirs[0])]


def test_a_chats_worktrees_are_listed_and_shown_from_where_they_are(two):
    dirs, root = two
    trees = [d / ".mentat" / "worktrees" / "one" for d in dirs]
    for d, tree in zip(dirs, trees):
        subprocess.run(["git", "-C", str(d), "worktree", "add", "-q", "-b", "one", str(tree)], check=True)
    chat = links.fill(root.with_name(root.name + "-12345678"), {"etl": trees[0], "frontend": trees[1]})
    (trees[1] / "src" / "main.js").write_text("let z\n")
    out = node(dirs, root, f"""
      provider._onAgentEvent({{ type: "worktree", path: {json.dumps(str(chat))}, branch: "one" }});
      await provider._files({{ op: "list", dirs: [] }}); const list = posted.pop();
      const shown = []; vscode.Uri.from = (u) => ({{ ...u, fsPath: u.path }}); provider._diffProvider = {{ set() {{}} }}; vscode.commands.executeCommand = async (c, a, b) => shown.push(c, b && b.fsPath);
      provider._tab = {{ on: true, beside: 2 }};
      await provider._files({{ op: "diff", path: "frontend/src/main.js" }});
      require("fs").unlinkSync({json.dumps(str(chat / "etl"))});
      await provider._files({{ op: "list", dirs: [] }}); const less = posted.pop();
      console.log(JSON.stringify({{ list, shown, less }}));""")
    assert out["list"]["root"] == str(chat) and out["list"]["changed"] == ["frontend/src/main.js"]
    assert out["shown"] == ["vscode.diff", str(trees[1] / "src" / "main.js")]
    assert out["less"]["dirs"][""] == [{"path": "frontend", "dir": True}]


def test_other_folders_bring_their_own_chat(two):
    dirs, root = two
    out = node(dirs, root, """
      provider._context = { workspaceState: { get: (_, d) => d } }; provider._workRoot = "/gone"; posted.length = 0;
      provider._onAgentEvent({ type: "ready", model: "m", root: ROOT }); const same = posted.map((m) => m.type);
      provider._onAgentEvent({ type: "ready", model: "m", root: "/other" });
      console.log(JSON.stringify([same, posted.map((m) => m.type).slice(same.length), provider._workRoot]));""")
    assert "cleared" not in out[0] and out[1].index("cleared") < out[1].index("ready") and out[2] is None


def test_both_projects_diffs_are_attached(two):
    dirs, root = two
    (dirs[1] / "src" / "main.js").write_text("let z\n")
    out = node(dirs, root, """
      provider._onWebviewMessage({ type: "attach_diff" }); await new Promise((r) => setTimeout(r, 500));
      console.log(JSON.stringify(posted.pop().text));""")
    assert out.index("# etl\n") < out.index("+x = 2") < out.index("# frontend\n") < out.index("+let z")
