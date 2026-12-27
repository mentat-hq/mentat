"""vscode-extension/shared.js: VS Code's settings page and mentat's own settings file stay equal, against the real `mentat config`."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from mentat import settings, workspace

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / "vscode-extension"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")

# Two windows of one VS Code: they share `user`, and each change reaches both. The second one is behind.
FAKE = """
const Module = require("module"), fs = require("fs"), [ext, python, given] = process.argv.slice(1);
const user = JSON.parse(given), told = [], wrote = [], windows = [];
const props = require(ext + "/package.json").contributes.configuration.properties;
const usual = (k) => props["mentat." + k].default;
const cfg = { get: (k, d) => user[k] ?? usual(k) ?? d, inspect: (k) => ({ defaultValue: usual(k), globalValue: user[k] }),
  update: async (k, v) => { wrote.push([k, v]); if (v === undefined) delete user[k]; else user[k] = v; for (const w of windows) w.changed(); } };
const state = { focused: true };
const vscode = { workspace: { getConfiguration: () => cfg }, ConfigurationTarget: { Global: 1 },
  window: { state, showInformationMessage: (t) => told.push(t), showErrorMessage: (t) => told.push("error " + t), showWarningMessage: (t) => told.push("warning " + t) } };
const load = Module._load;
Module._load = (name, ...rest) => (name === "vscode" ? vscode : load(name, ...rest));
const { Shared, KEYS } = require(ext + "/shared.js");
const counted = [], mentat = (...a) => require("child_process").execFileSync(python, ["-m", "mentat", "config", ...a], { env: process.env });
const open = () => { const w = new Shared(() => [python, ["-m", "mentat"], process.env], (keys) => counted.push(...keys)); windows.push(w); return w; };
const until = async (ok) => { for (let i = 0; i < 100 && !ok(); i++) await new Promise((r) => setTimeout(r, 100)); if (!ok()) throw new Error("waited 10 s for " + ok); };
const end = (out) => { console.log(JSON.stringify(out)); process.exit(0); };
(async () => {
"""


def _node(js: str, home: Path, user: dict) -> dict:
    env = {**{k: v for k, v in os.environ.items() if k not in ("MENTAT_SETTINGS", "XDG_CONFIG_HOME")}, "HOME": str(home), "PYTHONPATH": str(ROOT / "src")}
    got = subprocess.run(["node", "-e", FAKE + js + "})().catch((e) => { console.error(e); process.exit(1); });", str(EXT), sys.executable, json.dumps(user)],
                         env=env, capture_output=True, text=True, timeout=60)
    assert got.returncode == 0, got.stderr
    return json.loads(got.stdout)


def _files(home: Path) -> dict:
    return {f.name: json.loads(f.read_text()) for f in (home / ".config/mentat").glob("*.json")}


def test_the_first_start_takes_over_vs_codes_values(tmp_path):
    (tmp_path / ".config/mentat").mkdir(parents=True)
    (tmp_path / ".config/mentat/access.json").write_text('{"allowed_commands": ["docker ps"], "read_folders": ["/x"]}')
    out = _node("const known = Shared.known(); await open().start(); end({ known, now: Shared.known(), user, told, counted });",
                tmp_path, {"model": "a:1b", "autoEdit": True, "allowCommands": "make, make test"})
    assert out["user"] == {"model": "a:1b", "autoEdit": True, "allowCommands": ["docker ps", "make", "make test"]}
    assert (out["known"], out["now"], out["counted"]) == (False, True, []) and len(out["told"]) == 1 and "allowCommands" in out["told"][0]
    files = _files(tmp_path)
    assert files["access.json"] == {"allowed_commands": ["docker ps", "make", "make test"], "read_folders": ["/x"]}
    assert files["settings.json"]["model"] == "a:1b" and files["settings.json"]["autoEdit"] is True


def test_later_the_file_wins_and_a_removed_command_stays_removed(tmp_path):
    js = """
    await open().start(); mentat("model", "b:2b"); mentat("autoEdit", "--reset"); mentat("allowCommands", "--remove", "make");
    windows.pop().dispose(); user.railStyle = "dots"; told.length = wrote.length = 0;
    const known = Shared.known(); await open().start(); end({ known, user, told, wrote });
    """
    out = _node(js, tmp_path, {"model": "a:1b", "autoEdit": True, "allowCommands": ["make"]})
    assert out["known"] and out["user"] == {"model": "b:2b"} and len(out["told"]) == 1
    assert sorted(k for k, _ in out["wrote"]) == ["allowCommands", "autoEdit", "model", "railStyle"]


def test_a_change_reaches_the_other_side_once(tmp_path):
    js = """
    const a = open(), b = open(); await a.start(); await b.start(); counted.length = wrote.length = 0;
    let runs = 0; for (const w of windows) { const run = w._run; w._run = function (what, v) { if (Object.keys(v).length) runs++; return run.call(this, what, v); }; }
    b._front = () => false;
    await cfg.update("autoEdit", true); await a.changed();
    const file = JSON.parse(mentat("save", "{}")).autoEdit;
    mentat("model", "b:2b"); await until(() => user.model === "b:2b" && counted.filter((k) => k === "model").length === 2);
    await new Promise((r) => setTimeout(r, 2500)); await a._queue; await b._queue;
    end({ file, wrote, counted: counted.sort(), told, runs });
    """
    out = _node(js, tmp_path, {})
    assert out["file"] is True and out["told"] == []
    assert out["counted"] == ["autoEdit", "autoEdit", "model", "model"]  # each window's mentat hears of each change
    assert {k for k, _ in out["wrote"]} == {"autoEdit", "model"} and out["runs"] == 1  # only the window in front saved it


def test_a_file_that_cannot_be_read_changes_nothing_in_vs_code(tmp_path):
    (tmp_path / ".config/mentat").mkdir(parents=True)
    (tmp_path / ".config/mentat/settings.json").write_text("{ broken")
    out = _node("""await open().start(); await cfg.update("autoEdit", true); await windows[0]._queue; end({ user, told });""", tmp_path, {"model": "a:1b"})
    assert out["user"] == {"model": "a:1b", "autoEdit": True} and all("can't read" in t for t in out["told"])  # said again with each change, until it is mended
    assert (tmp_path / ".config/mentat/settings.json").read_text() == "{ broken"


def test_a_failed_first_try_is_made_again_with_the_next_change(tmp_path):
    js = """
    const w = open(), run = w._run; w._run = async () => { throw new Error("mentat: error: unrecognized arguments: take-over"); };
    await w.start(); w._run = run; await cfg.update("autoEdit", true); await w.changed(); await w._queue; mentat("model", "b:2b");
    await until(() => user.model === "b:2b"); end({ user, told });
    """
    out = _node(js, tmp_path, {})
    assert out["user"] == {"autoEdit": True, "model": "b:2b"} and "mentat update" in out["told"][0]
    assert _files(tmp_path)["settings.json"]["autoEdit"] is True


def test_a_value_vs_code_refuses_is_not_sent_back_as_new(tmp_path):
    js = """
    await open().start(); const update = cfg.update; cfg.update = async () => { throw new Error("read-only"); };
    mentat("autoEdit", "off"); await until(() => told.some((t) => t.includes("read-only")));
    cfg.update = update; await cfg.update("railStyle", "dots"); await windows[0].changed(); end({ user, told });
    """
    out = _node(js, tmp_path, {"autoEdit": True})
    assert _files(tmp_path)["settings.json"]["autoEdit"] is False and out["user"] == {"railStyle": "dots"}


def test_a_bad_value_stops_only_itself(tmp_path):
    js = 'await open().start(); Object.assign(user, { historyKeep: "2 days", railStyle: "dots" }); await windows[0].changed(); end({ user, told });'
    out = _node(js, tmp_path, {"historyKeep": "7 days"})
    assert out["user"] == {"historyKeep": "7 days", "railStyle": "dots"} and "historyKeep" in out["told"][0]
    assert _files(tmp_path)["settings.json"]["railStyle"] == "dots"


@pytest.mark.skipif(sys.platform != "linux", reason="where VS Code keeps its file")
def test_a_remote_window_that_sees_no_values_finds_them_in_vs_codes_file(tmp_path):
    (tmp_path / ".config/Code/User").mkdir(parents=True)
    (tmp_path / ".config/Code/User/settings.json").write_text('{"mentat.model": "a:1b", "mentat.allowCommands": ["make"]}')
    assert _node("await open().start(); end({ user });", tmp_path, {})["user"] == {"model": "a:1b", "allowCommands": ["make"]}


def test_a_command_mentat_runs_cannot_change_them(tmp_path):
    env = workspace.command_env({**os.environ, "HOME": str(tmp_path), "MENTAT_SETTINGS": "off"})
    env["PYTHONPATH"] = str(ROOT / "src")
    got = subprocess.run([sys.executable, "-m", "mentat", "config", "autoEdit", "on"], env=env, capture_output=True, text=True)
    assert got.returncode == 1 and "do it yourself" in got.stdout + got.stderr
    assert _files(tmp_path) == {}


def test_both_sides_name_the_same_settings():
    out = subprocess.run(["node", "-e", f'const M=require("module"),l=M._load;M._load=(n,...r)=>n==="vscode"?{{}}:l(n,...r);console.log(JSON.stringify(require({json.dumps(str(EXT / "shared.js"))}).KEYS))'],
                         capture_output=True, text=True, check=True)
    assert set(json.loads(out.stdout)) == set(settings.TABLE) - {"webPort", "editor"}  # VS Code has no use for these
