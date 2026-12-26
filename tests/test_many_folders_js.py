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
      vscode.Position = vscode.Range = class {}; vscode.languages = { onDidChangeDiagnostics: () => ({ dispose() {} }) };
      const [etl, front] = JSON.parse(process.argv[2]);
      await provider._openFile("frontend/src/main.js"); await provider._openFile(etl + "/lib/b.py");
      provider._replyDiagnostics(1, "etl/run.py"); await new Promise((r) => setTimeout(r, 100));
      const names = [etl + "/lib/b.py", front + "/new.js", ROOT + "/etl/run.py", "/elsewhere/x.py"].map((f) => provider._named(f));
      console.log(JSON.stringify({ args: spawned.slice(0, 6), seen, names }));""")
    etl, front = map(str, dirs)
    assert out["args"][:6] == ["--json", "--saved", "--dir", etl, "--dir", front]
    assert out["seen"] == [front + "/src/main.js", etl + "/lib/b.py", etl + "/run.py"]
    assert out["names"] == ["etl/lib/b.py", "frontend/new.js", "etl/run.py", "/elsewhere/x.py"]


def test_uncommitted_changes_and_the_context_cover_every_project(two):
    dirs, root = two
    (dirs[1] / "src" / "main.js").write_text("let z\n")
    out = node(dirs, root, """
      posted.length = 0;
      provider._onWebviewMessage({ type: "attach_diff" }); provider._sendRepoHints(); await new Promise((r) => setTimeout(r, 500));
      provider._onAgentEvent({ type: "context", context: { root: ROOT, pins: [] } });
      console.log(JSON.stringify(Object.fromEntries(posted.map((m) => [m.type, m]))));""")
    text = out["insert_input"]["text"]
    assert text.index("# etl\n") < text.index("+x = 2") < text.index("# frontend\n") < text.index("+let z")
    assert out["repo_hints"]["dirtyCount"] == 3 and out["context"]["context"]["root"] == "etl, frontend"


def test_one_folder_stays_as_it_was(two):
    dirs, _ = two
    (dirs[0] / "link").symlink_to(dirs[1])   # a project's own link is no second project
    out = node(dirs[:1], dirs[0], """
      console.log(JSON.stringify([spawned.slice(0, 4), provider._projects(), provider._named(ROOT + "/run.py"), provider._named(ROOT + "/link/new.js"), provider._named(ROOT)]));""")
    etl = str(dirs[0])
    assert out == [["--json", "--saved", "--dir", etl], {}, "run.py", "link/new.js", etl]


def test_folders_reached_through_a_link_or_gone_or_inside_another(two, tmp_path: Path):
    dirs, _ = two
    (tmp_path / "short").symlink_to(dirs[0])
    opened = [tmp_path / "short", dirs[1], tmp_path / "deleted"]
    out = node(opened, links.folder(dirs), """
      console.log(JSON.stringify([spawned.slice(0, 6), provider._real(ROOT + "/etl/run.py"), provider._named(provider._folders()[0] + "/run.py"), provider._label(provider._folders()[0])]));""")
    assert out == [["--json", "--saved", "--dir", str(opened[0]), "--dir", str(opened[1])], f"{opened[0]}/run.py", "etl/run.py", "etl"]
    out = node([dirs[0] / "lib", dirs[0]], links.folder([dirs[0] / "lib", dirs[0]]), """
      const [lib, etl] = JSON.parse(process.argv[2]);
      console.log(JSON.stringify([ROOT === etl, provider._named(lib + "/b.py"), provider._named(etl + "/run.py")]));""")
    assert out == [True, "lib/b.py", "run.py"]


def test_a_chats_files_open_from_its_worktrees(two):
    dirs, root = two
    trees = [d / ".mentat" / "worktrees" / "one" for d in dirs]
    for d, tree in zip(dirs, trees):
        subprocess.run(["git", "-C", str(d), "worktree", "add", "-q", "-b", "one", str(tree)], check=True)
    chat = links.fill(root.with_name(root.name + "-12345678"), {"etl": trees[0], "frontend": trees[1]})
    out = node(dirs, root, f"""
      const seen = []; vscode.workspace.openTextDocument = async (u) => seen.push(u.fsPath); vscode.window.showTextDocument = async () => {{}};
      vscode.Position = vscode.Range = class {{}};
      provider._onAgentEvent({{ type: "worktree", path: {json.dumps(str(chat))}, branch: "one" }});
      await provider._openFile("frontend/src/main.js"); await provider._openFile("frontend/new.js");
      require("fs").unlinkSync({json.dumps(str(chat / "etl"))}); await provider._openFile("etl/run.py");
      console.log(JSON.stringify(seen));""")
    assert out == [str(trees[1] / "src" / "main.js"), str(dirs[1] / "new.js"), str(dirs[0] / "run.py")]


def test_other_folders_bring_their_own_chat(two):
    dirs, root = two
    out = node(dirs, root, """
      provider._context = { workspaceState: { get: (_, d) => d } }; provider._workRoot = "/gone"; posted.length = 0;
      provider._onAgentEvent({ type: "ready", model: "m", root: ROOT }); const same = posted.map((m) => m.type);
      provider._onAgentEvent({ type: "ready", model: "m", root: "/other" });
      console.log(JSON.stringify([same, posted.map((m) => m.type).slice(same.length), provider._workRoot]));""")
    assert "cleared" not in out[0] and out[1].index("cleared") < out[1].index("ready") and out[2] is None


def test_without_a_folder_nothing_runs_and_the_home_folder_is_no_project(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    out = node([], tmp_path, """
      const sent = [], asked = []; provider._proc = { stdin: { write: (l) => sent.push(l) } }; posted.length = 0;
      vscode.window.showInformationMessage = async (text, how, button) => { asked.push(how.modal, button); return button; };
      vscode.commands.executeCommand = async (name) => asked.push(name);
      provider._onWebviewMessage({ type: "task", text: "list my files" }); await new Promise((r) => setTimeout(r, 50));
      console.log(JSON.stringify([spawned.slice(0, 4), sent, posted, asked]));""")
    empty = tmp_path / ".local" / "share" / "mentat" / "no-folder"
    assert out == [["--json", "--saved", "--dir", str(empty)], [], [{"type": "cancelled", "text": ""}, {"type": "insert_input", "text": "list my files"}],
                   [True, "Open Folder", "vscode.openFolder"]]
    assert empty.is_dir()


def test_a_file_that_is_no_text_opens_in_its_viewer(two):
    dirs, root = two
    (dirs[0] / "yield.png").write_bytes(b"\x89PNG\0")
    out = node(dirs, root, """
      const asked = []; vscode.workspace.openTextDocument = async () => { throw new Error("binary"); };
      vscode.commands.executeCommand = async (name, uri, how) => asked.push([name, uri.fsPath, how.preview]);
      await provider._openFile("etl/yield.png"); await provider._openFile("etl/gone.png");
      console.log(JSON.stringify(asked));""")
    assert out == [["vscode.open", str(dirs[0] / "yield.png"), True]]


@pytest.mark.parametrize("queued", [False, True])
def test_a_folder_removed_during_a_run_waits_for_its_end(two, queued):
    """File links keep working, and what was typed meanwhile goes to the chat on screen (issue 1212)."""
    dirs, root = two
    out = node(dirs, root, f"""
      const queued = {json.dumps(queued)}, seen = [], sent = [], started = [], tick = () => new Promise((r) => setTimeout(r, 30));
      vscode.workspace.openTextDocument = async (u) => seen.push(u.fsPath); vscode.window.showTextDocument = async () => {{}};
      vscode.Position = vscode.Range = class {{}}; vscode.window.showInformationMessage = async () => {{}};
      Object.assign(vscode.workspace, {{ textDocuments: [], notebookDocuments: [] }});
      const ensure = provider._ensureProcess.bind(provider), first = provider._proc;
      provider._ensureProcess = () => {{ const had = provider._proc; ensure(); if (provider._proc !== had) started.push(spawned.slice(0, 4)); }};
      provider._send = (m) => {{ provider._ensureProcess(); sent.push([m.text, spawned.filter((a) => a === "--dir").length]); }};
      provider._onWebviewMessage({{ type: "task", text: "one" }}); await tick();
      vscode.workspace.workspaceFolders = vscode.workspace.workspaceFolders.slice(0, 1); provider._foldersNow();
      await provider._openFile("etl/run.py"); const name = provider._named(JSON.parse(process.argv[2])[1] + "/new.js");
      const next = {{ id: 1, text: "two", mode: "after" }};
      if (queued) provider._onWebviewMessage({{ type: "queue", items: [next] }});
      provider._onAgentEvent({{ type: "done", text: "" }}); await tick();
      const before = started.length;
      if (queued) {{
        provider._onWebviewMessage({{ type: "queue", items: [] }}); provider._onWebviewMessage({{ type: "task", text: "two", queued: true }}); await tick();
        provider._onAgentEvent({{ type: "done", text: "" }}); await tick();
      }}
      provider._onWebviewMessage({{ type: "task", text: "three" }}); await tick();
      console.log(JSON.stringify({{ seen, name, before, started, sent }}));""")
    etl = str(dirs[0])
    assert out["seen"] == [etl + "/run.py"] and out["name"] == "frontend/new.js"
    assert out["before"] == (0 if queued else 1) and out["started"] == [["--json", "--saved", "--dir", etl]]
    assert out["sent"] == [["one", 2], *([["two", 2]] if queued else []), ["three", 1]]


@pytest.mark.parametrize("many", [False, True])
def test_file_links_find_the_worktree_when_a_chat_comes_back(two, many):
    """After a rollback, a reload or a switch, mentat sends the chat again, with its worktree (issue 1214)."""
    dirs, root = two
    opened = dirs if many else dirs[:1]
    trees = [d / ".mentat" / "worktrees" / "one" for d in opened]
    for d, tree in zip(opened, trees):
        subprocess.run(["git", "-C", str(d), "worktree", "add", "-q", "-b", "one", str(tree)], check=True)
        (tree / "added.py").write_text("z = 1\n")
    chat = links.fill(root.with_name(root.name + "-12345678"), dict(zip(["etl", "frontend"], trees))) if many else trees[0]
    name = "etl/added.py" if many else "added.py"
    out = node(opened, root if many else dirs[0], f"""
      const seen = []; vscode.workspace.openTextDocument = async (u) => seen.push(u.fsPath); vscode.window.showTextDocument = async () => {{}};
      vscode.Position = vscode.Range = class {{}};
      const back = (worktree) => {{ provider._onAgentEvent({{ type: "cleared" }}); provider._onAgentEvent({{ type: "restored", messages: [], chat: {{ worktree }} }}); }};
      back({{ path: {json.dumps(str(chat))} }}); await provider._openFile({json.dumps(name)});
      back(null); await provider._openFile({json.dumps(name)});
      console.log(JSON.stringify(seen));""")
    assert out == [str(trees[0] / "added.py")]
