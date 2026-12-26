"""mentat starts again to pick up a changed setting: which settings do that, and what the new process hears first."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from mentat import settings
from test_agent_stderr import JS

EXT = Path(__file__).resolve().parents[1] / "vscode-extension" / "extension.js"
HEAD = JS[:JS.index("provider._ensureProcess();")].replace("stdin: { write() {},", "stdin: { write: (l) => heard.push(JSON.parse(l)),").replace(
    "let provider", "let heard = []; let provider")


def test_every_setting_used_at_start_restarts_mentat():
    js = EXT.read_text()
    start = js[js.index("  _ensureProcess() {"):js.index("    this._proc = proc;")]
    in_panel = set(re.findall(r'\b(?:setting|cfg\.get)\("(\w+)"', start))
    # mentat reads the others itself. historyKeep is sent to the running mentat, notify is the panel's own.
    at_start = {s.key for s in settings.TABLE.values() if s.arg} - {"historyKeep", "notify"}
    listed = set(re.findall(r'"(\w+)"', re.search(r"const AGENT_START_SETTINGS = \[(.*?)\]", js)[1]))
    assert "workerWorktrees" in at_start and at_start == listed
    assert in_panel <= listed | {"command"} and '["command", ...AGENT_START_SETTINGS].some(' in js


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_a_restarted_mentat_hears_the_mode_before_the_message():
    code = HEAD + """
      Object.assign(vscode.workspace, { textDocuments: [], notebookDocuments: [] });
      provider._liveMode = { mode: "ask" };
      provider._ensureProcess();
      provider._onAgentEvent({ type: "ready", model: "m", root: "/tmp" });
      const first = heard; heard = [];
      provider._markRestart();
      provider._onWebviewMessage({ type: "task", text: "What does it do?" });
      provider._onAgentEvent({ type: "ready", model: "m", root: "/tmp" });
      console.log(JSON.stringify([first, heard, posted.filter((m) => m.type === "ready").map((m) => m.mode)]));
      process.exit(0);"""
    got = subprocess.run(["node", "-e", code, str(EXT)], capture_output=True, text=True, timeout=30)
    assert got.returncode == 0, got.stderr
    first, again, modes = json.loads(got.stdout)
    assert [m["type"] for m in first] == ["set_mode"]
    assert [m["type"] for m in again] == ["set_mode", "task"] and again[0]["mode"] == "ask" and again[0]["quiet"]
    assert modes == ["ask", "ask"]
