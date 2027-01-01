"""src/mentat/capabilities.json is the parity registry of the CLI and the page (issue 415).

Anything a user can do in the CLI must also be possible on the page, and the other way round. Each row lists
the CLI side and the UI side of one capability. A row missing a side needs `exempt` (cli-only, ui-only or backlog)
and a reason. This test fails when a row lacks a side without that, when an exemption is inconsistent, when a
CLI subcommand/flag, slash command, setting or message of the page is claimed by no row, or when a row
claims something that no longer exists. Add the row first, then the code. `backlog` rows are known gaps: the list
only shrinks. Like test_events.py it checks names, not behaviour.
"""
import argparse
import functools
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
ROWS = json.loads((ROOT / "src" / "mentat" / "capabilities.json").read_text())["capabilities"]
# messages of the page that are plumbing, not something a user does
PLUMBING = {"queue", "webview_ready", "seen", "draft", "project_leave", "hosts", "here", "open_link"}
KEYS = {"key:Ctrl-C", "key:y/N prompt"}  # terminal keys: named, not discoverable
# Known gaps (issue 415). Closing one removes its row's `exempt`; nothing may be added here.
BACKLOG = {"chat-context-window", "chat-sampling", "chat-hardware", "doctor",
           "demo", "loops", "rules", "history-manage", "steer-retry-edit", "workers", "attach", "hosts", "starters",
           "context-page"}
EMPTY_SIDE = {"cli-only": "ui", "ui-only": "cli"}


@functools.cache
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


@functools.cache
def ui_surfaces() -> set[str]:
    """What the page can ask for: the settings, the rows about mentat itself, and each message that webhost.py takes from it."""
    from mentat import settings, webhost
    from mentat.websettings import SECTIONS
    out = {"setting:" + k for k in settings.TABLE}
    out |= {"settings:" + (row.get("info") or row["action"]) for _, _, rows in SECTIONS for row in rows if "info" in row or row.get("control") == "prs"}
    return out | {"event:" + t for t in _messages(webhost) - PLUMBING}


def _messages(webhost) -> set[str]:
    src = Path(webhost.__file__).read_text()
    types = set(webhost.PLAIN)
    for part in (webhost.Projects, webhost.Settings, webhost.Engine, webhost.Drops, webhost.Files):
        types |= part.KINDS
    for name in ("on_message", "_from_page"):
        body = re.search(rf"\n    def {name}\b.*?(?=\n    def |\n\n\n)", src, re.S).group()
        types |= set(re.findall(r'\bkind == "([a-z_]+)"', body))
        for several in re.findall(r"\bkind in [({]([^)}]*)[)}]", body):
            types |= set(re.findall(r'"([a-z_]+)"', several))
    return types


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
    from mentat import webhost
    stale = sorted(PLUMBING - _messages(webhost))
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
