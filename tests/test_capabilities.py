"""src/mentat/capabilities.json is the CLI/VS Code parity registry (issue 415).

Anything a user can do in the CLI must also be possible in the VS Code UI, and the other way round. Each row lists
the CLI side and the UI side of one capability. A row missing a side needs `exempt` (cli-only, ui-only or backlog)
and a reason. This test fails when a row lacks a side without that, when an exemption is inconsistent, when a
CLI subcommand/flag, slash command, package.json command/setting or panel event is claimed by no row, or when a row
claims something that no longer exists. Add the row first, then the code. `backlog` rows are known gaps: the list
only shrinks. Like test_events.py it checks names, not behaviour.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
ROWS = json.loads((ROOT / "src" / "mentat" / "capabilities.json").read_text())["capabilities"]
# panel events that are plumbing, not something a user does
PLUMBING = {"queue", "webview_ready", "details", "details_act", "details_show", "draft", "worker_event", "chats", "sides", "settings", "access_status", "quit", "open_file", "open_output",
            "run_in_terminal", "hosts", "panel_focus", "here", "show_chat"}
KEYS = {"key:Ctrl-C", "key:y/N prompt"}  # terminal keys: named, not discoverable
# Known gaps (issue 415). Closing one removes its row's `exempt`; nothing may be added here.
BACKLOG = {"chat-context-window", "chat-sampling", "chat-hardware", "doctor", "offline",
           "demo", "loops", "rules", "history-manage", "steer-retry-edit", "workers", "attach", "hosts", "starters",
           "context-page"}
EMPTY_SIDE = {"cli-only": "ui", "ui-only": "cli"}


def cli_surfaces() -> set[str]:
    from mentat import cli, commands
    out = {c for c, _a, _d in commands.COMMANDS}
    parser = cli.build_parser()
    out |= {o for a in parser._actions for o in a.option_strings if o.startswith("--") and o != "--help"}
    for act in parser._actions:
        if not isinstance(act, argparse._SubParsersAction):
            continue
        for name, sp in act.choices.items():
            if name == cli.CHAT:
                name = "chat"
            out.add(name)
            for a in sp._actions:
                if a.help == argparse.SUPPRESS:
                    continue
                out |= {f"{name} {o}" for o in a.option_strings if o.startswith("--") and o != "--help"}
    return out


def ui_surfaces() -> set[str]:
    ext = ROOT / "vscode-extension"
    pkg = json.loads((ext / "package.json").read_text())["contributes"]
    out = {"command:" + c["command"] for c in pkg["commands"]}
    out |= {"setting:" + k for k in pkg["configuration"]["properties"]}
    # Settings page rows that show or change something outside VS Code settings (`info: "x"` in SECTIONS).
    out |= {"settings:" + k for k in re.findall(r'\binfo: "([a-z_]+)"', (ext / "settings" / "panel.js").read_text())}
    types = set(re.findall(r'msg\.type === "([a-z_]+)"', (ext / "extension.js").read_text()))
    src = (ROOT / "src" / "mentat" / "agent.py").read_text()
    body = src[src.index("def json_repl"):].split("\ndef ", 1)[0]
    types |= set(re.findall(r'\bkind == "([a-z_]+)"', body))
    for tup in re.findall(r"\bkind in \(([^)]*)\)", body):
        types |= set(re.findall(r'"([a-z_]+)"', tup))
    return out | {"event:" + t for t in types - PLUMBING}



def _claims(side: str) -> list[str]:
    return [c for row in ROWS for c in row[side] if not c.startswith("key:")]  # duplicates across rows are fine


def _match(claim: str, surfaces: set[str]) -> set[str]:
    return {claim} & surfaces


def test_rows_have_both_sides_or_a_reasoned_exemption():
    ids = [r["id"] for r in ROWS]
    assert len(ids) == len(set(ids)), "duplicate row id"
    backlog = set()
    for r in ROWS:
        ex = r.get("exempt")
        if ex is None:
            assert r["cli"] and r["ui"], f"{r['id']}: missing a side; fill both or add exempt + reason"
            continue
        assert ex in {*EMPTY_SIDE, "backlog"}, f"{r['id']}: exempt must be cli-only, ui-only or backlog"
        assert str(r.get("reason", "")).strip(), f"{r['id']}: an exemption needs a reason"
        if ex == "backlog":
            backlog.add(r["id"])
            assert (not r["cli"]) != (not r["ui"]), f"{r['id']}: backlog means exactly one side is empty"
        else:
            empty = EMPTY_SIDE[ex]
            other = "ui" if empty == "cli" else "cli"
            assert not r[empty] and r[other], f"{r['id']}: {ex} means the {empty} side is empty and the {other} is not"
    assert backlog <= BACKLOG, f"new backlog rows {sorted(backlog - BACKLOG)}: build both sides instead (the backlog only shrinks)"


def test_keys_and_plumbing_are_known():
    for r in ROWS:
        for c in r["cli"] + r["ui"]:
            assert not c.startswith("key:") or c in KEYS, f"{r['id']}: unknown key claim {c}"
    code = "".join(f.read_text() for f in [ROOT / "vscode-extension" / "extension.js", ROOT / "src" / "mentat" / "agent.py"])
    stale = sorted(t for t in PLUMBING if f'"{t}"' not in code)
    assert not stale, f"PLUMBING lists names that no longer exist: {stale}"


def test_every_cli_surface_is_claimed():
    claimed = set()
    for c in _claims("cli"):
        claimed |= _match(c, cli_surfaces())
    missing = sorted(cli_surfaces() - claimed)
    assert not missing, f"CLI things no row in capabilities.json claims: {missing}"


def test_every_ui_surface_is_claimed():
    claimed = set()
    for c in _claims("ui"):
        claimed |= _match(c, ui_surfaces())
    missing = sorted(ui_surfaces() - claimed)
    assert not missing, (f"UI things no row in capabilities.json claims: {missing}. Add a row (CLI side and UI side), "
                         "or, if it is not something a user does, add it to PLUMBING in this test")


def test_no_row_claims_something_that_is_gone():
    for side, surfaces in (("cli", cli_surfaces()), ("ui", ui_surfaces())):
        for c in _claims(side):
            assert _match(c, surfaces), f"capabilities.json claims {side} '{c}' but it does not exist (renamed or removed?)"
