"""Settings, allowed commands and starters in mentat's page (src/mentat/websettings.py)."""
import json
import os
import re
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

import mentat
from mentat import engine, other_agents, release, settings, system, updates, websettings
from test_webhost import answer, host, until  # noqa: F401  (host is a fixture)

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="mentat's page runs on Linux and WSL")


@pytest.fixture(autouse=True)
def around(tmp_path, monkeypatch):
    """A home of its own, one editor, and a computer that can start mentat."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("MENTAT_SETTINGS")
    booted = []

    def boot(on=None):
        if on is not None:
            booted.append(on)
        return bool(booted and booted[-1])
    fakes = {"webfiles": SimpleNamespace(editors=lambda: [("code", "VS Code")]),
             "starter": SimpleNamespace(BOOTED=tmp_path, program=lambda: tmp_path, boot=boot, asked=booted)}
    for name, fake in fakes.items():
        monkeypatch.setitem(sys.modules, f"mentat.{name}", fake)
        monkeypatch.setattr(mentat, name, fake, raising=False)
    monkeypatch.setattr(websettings.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(other_agents, "installed", lambda name: name == "claude")
    monkeypatch.setattr(system, "detect_os", lambda: "linux")
    return fakes["starter"]


def said(host, kind):  # noqa: F811
    return [m["msg"] for m in host.page if m.get("type") == "settings" and m["msg"]["type"] == kind]


def rows(host):  # noqa: F811
    return {r["key"]: r for s in said(host, "state")[-1]["sections"] for r in s["rows"]}


def ask(host, msg, kind="state"):  # noqa: F811
    host.page.clear()
    host.on_message({"type": "settings", "msg": msg})
    until(lambda: said(host, kind))


def test_the_rows_are_in_plain_words(host):  # noqa: F811
    ask(host, {"type": "ready"})
    sections = said(host, "state")[0]["sections"]
    rows = [r for s in sections for r in s["rows"]]
    assert set(settings.TABLE) - {settings.ALLOW} <= {r["key"].partition(".")[0] for r in rows}
    for row in rows:
        label = row["label"]
        assert not re.search(r"[a-z][A-Z]", label) and (label[0].isupper() or label.startswith(("mentat ", ".", "llama.cpp"))), label
        assert "`" not in (row.get("description") or "") and "*" not in (row.get("description") or ""), row
        assert not re.search(r"(?<!\.\.)\.$", row.get("description") or "") or ". " in row["description"], row  # one line: no full stop


def test_settings_opens_before_the_editors_are_found(host, monkeypatch):  # noqa: F811
    """In WSL the search goes through Windows' folders, which took seconds on the first opening."""
    go = threading.Event()
    monkeypatch.setattr(websettings, "_editors", lambda: go.wait(10) and [("kate", "Kate")])
    ask(host, {"type": "ready"})
    assert [o["value"] for o in rows(host)["editor"]["options"]] == ["auto"]
    go.set()
    until(lambda: [o["value"] for o in rows(host)["editor"]["options"]] == ["auto", "kate"])


def test_every_setting_and_every_choice_has_its_words():
    assert {k.partition(".")[0] for k in websettings.LABELS} - {"boot"} == set(settings.TABLE)
    assert {k.partition(".")[2] for k in websettings.LABELS} - {""} == set(other_agents.AGENTS) and list(websettings.MAY_START) == list(other_agents.CHOICES)
    assert {k: list(v) for k, v in websettings.ABOUT.items()} == {k: list(s.choices) for k, s in settings.TABLE.items() if s.choices}


def test_a_change_is_saved_and_reaches_what_uses_it(host, around):  # noqa: F811
    first = host.proc
    ask(host, {"type": "ready"})
    until(lambda: {"type": "sites"} in host.got())
    ask(host, {"type": "set", "key": "autoChecks", "value": False}, "saved")
    assert settings.load()["autoChecks"] is False and rows(host)["autoChecks"]["userSet"] and host.proc is not first
    ask(host, {"type": "reset", "key": "autoChecks", "scope": "user"}, "saved")
    assert "autoChecks" not in json.loads(settings.path().read_text()) and not rows(host)["autoChecks"]["userSet"]
    second = host.proc
    ask(host, {"type": "set", "key": "historyKeep", "value": "30 days"}, "saved")
    until(lambda: {"type": "set_history_days", "days": 30} in host.got())
    ask(host, {"type": "set", "key": "railStyle", "value": "dots"}, "saved")
    assert {"type": "rail_style", "value": "dots"} in host.page
    ask(host, {"type": "set", "key": "theme", "value": "light"}, "saved")
    assert {"type": "theme", "value": "light"} in host.page
    ask(host, {"type": "set", "key": "webPort", "value": "7000"}, "saved")
    assert settings.load()["webPort"] == 7000 and rows(host)["webPort"]["value"] == "7000"
    ask(host, {"type": "set", "key": "webPort", "value": ""}, "saved")
    assert settings.load()["webPort"] == 0
    ask(host, {"type": "set", "key": "editor", "value": "code"}, "saved")
    assert settings.load()["editor"] == "code" and [o["value"] for o in rows(host)["editor"]["options"]] == ["auto", "code"]
    ask(host, {"type": "set", "key": "editor", "value": "auto"}, "saved")
    assert settings.load()["editor"] == "" and host.proc is second
    ask(host, {"type": "set", "key": "boot", "value": True}, "saved")
    assert around.asked == [True] and rows(host)["boot"]["value"] is True


@pytest.mark.parametrize("key, value", [
    ("autoEdit", "yes"), ("autoEdit", 1), ("model", ["x"]), ("model", "x" * 201), ("otherAgents.claude", "always"), ("railStyle", ""), ("theme", "vscode-light"), ("webPort", "80"),
    ("webPort", True), ("webPort", "7000; rm"), ("editor", "/tmp/evil.sh"), ("editor", ["code"]), ("allowCommands", "rm"), ("allowCommands", ["ls", 3])])
def test_a_value_that_makes_no_sense_is_not_saved(host, key, value):  # noqa: F811
    ask(host, {"type": "ready"})
    before, proc = settings.load(), host.proc
    ask(host, {"type": "set", "key": key, "value": value})
    until(lambda: any(m["type"] == "notice" and "not saved" in m["text"] for m in host.page))  # the state can be the late editor search's
    assert settings.load() == before and host.proc is proc and not said(host, "saved")


def test_what_was_read_before_a_save_never_arrives_after_it(host, monkeypatch):  # noqa: F811
    ask(host, {"type": "ready"})
    part, row = next(p for p in host.parts if isinstance(p, websettings.Settings)), websettings.Settings.row
    began, go = threading.Event(), threading.Event()

    def slow(self, spec, now):
        if threading.current_thread() is old and not began.is_set():
            began.set()
            go.wait(5)
        return row(self, spec, now)
    monkeypatch.setattr(websettings.Settings, "row", slow)
    old = threading.Thread(target=part.state)
    old.start()
    assert began.wait(5)
    threading.Timer(0.3, go.set).start()
    ask(host, {"type": "set", "key": "webPort", "value": "7000"}, "saved")
    old.join()
    assert rows(host)["webPort"]["value"] == "7000"


def test_an_unknown_setting_is_nothing(host):  # noqa: F811
    for key in ("command", "_fromVSCode", "trusted_folders", "otherAgents", "otherAgents.skynet", None, ["model"]):
        host.on_message({"type": "settings", "msg": {"type": "set", "key": key, "value": "x"}})
    host.on_message({"type": "settings", "msg": "x"})
    ask(host, {"type": "ready"})
    assert not said(host, "saved") and not (settings.path().exists() and {"command", "trusted_folders", "otherAgents"} & set(json.loads(settings.path().read_text())))


def test_a_project_cannot_grant_a_right(host, tmp_path):  # noqa: F811
    want = {"allowCommands": ["touch"], "allowed_commands": ["touch"], "autoEdit": True, "otherAgents": "allow", "editor": "./evil"}
    for name in (".mentat/settings.json", ".config/mentat/settings.json", ".config/mentat/access.json", "settings.json"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(json.dumps(want))
    (tmp_path / ".vscode").mkdir()
    (tmp_path / ".vscode" / "settings.json").write_text(json.dumps({f"mentat.{k}": v for k, v in want.items()}))
    ask(host, {"type": "ready"})
    got = rows(host)
    assert [got[k]["value"] for k in ("allowCommands", "autoEdit", "editor")] == [[], False, "auto"]
    assert settings.load()["otherAgents"] == {} and not any(k.startswith("otherAgents.") and r["value"] != "reject" for k, r in got.items())


def test_a_row_for_each_ai_agent_on_this_computer(host, monkeypatch):  # noqa: F811
    monkeypatch.setattr(other_agents, "installed", lambda name: name in ("claude", "kiro-cli"))
    settings.save({"otherAgents": {"codex": "ask"}})  # chosen before, no longer installed: still there to take back
    ask(host, {"type": "ready"})
    assert {k: r["value"] for k, r in rows(host).items() if k.startswith("otherAgents.")} == {
        "otherAgents.claude": "reject", "otherAgents.codex": "ask", "otherAgents.kiro-cli": "reject"}
    ask(host, {"type": "set", "key": "otherAgents.kiro-cli", "value": "allow"}, "saved")
    assert settings.load()["otherAgents"] == {"codex": "ask", "kiro-cli": "allow"}
    ask(host, {"type": "set", "key": "otherAgents.codex", "value": "reject"}, "saved")
    ask(host, {"type": "reset", "key": "otherAgents.kiro-cli"}, "saved")
    assert settings.load()["otherAgents"] == {}


def test_a_command_that_mentat_runs_changes_nothing(host, monkeypatch, around):  # noqa: F811
    monkeypatch.setenv("MENTAT_RUNS_THIS", "1")
    ask(host, {"type": "ready"})
    for key in ("autoEdit", "boot"):
        ask(host, {"type": "set", "key": key, "value": True})
        until(lambda: any(m["type"] == "notice" and "can't change its settings" in m["text"] for m in host.page))  # the state can be a late one
    assert settings.load()["autoEdit"] is False and around.asked == []


def test_the_allowed_commands(host):  # noqa: F811
    assert answer(host, "allow_list", {"type": "get_allow"}) == {"type": "allow_list", "items": [], "pending": False}
    got = answer(host, "allow_list", {"type": "set_allow", "items": [" docker  compose ps ", "docker compose ps", "", "make test"]})
    assert got["items"] == ["docker compose ps", "make test"]
    assert json.loads((settings.folder() / "access.json").read_text())["allowed_commands"] == got["items"]
    assert answer(host, "allow_list", {"type": "set_allow", "items": "rm"})["items"] == got["items"]


def test_the_start_with_the_computer_is_hidden_where_it_cannot_be(host, monkeypatch):  # noqa: F811
    monkeypatch.setattr(system, "detect_os", lambda: "wsl")
    ask(host, {"type": "ready"})
    assert "boot" not in rows(host) and "webPort" in rows(host)


def test_the_sites_go_to_the_agent_and_its_answer_to_the_page(host):  # noqa: F811
    ask(host, {"type": "ready"})
    for msg in ({"act": "add", "names": ["a.com", 3], "every": 1, "id": "7", "x": 1}, {"act": "allow", "on": "yes", "id": "8"}, {"act": "steal"}):
        host.on_message({"type": "settings", "msg": {"type": "sites", **msg}})
    until(lambda: any(m.get("act") == "allow" for m in host.got()))
    until(lambda: any(m.get("act") == "add" for m in host.got()))
    sent = [m for m in host.got() if m["type"] == "sites" and "act" in m]
    assert sorted(sent, key=lambda m: m["id"]) == [{"type": "sites", "act": "add", "names": ["a.com", "3"], "every": False, "id": "7"},
                                                   {"type": "sites", "act": "allow", "on": False, "id": "8"}]
    host.page.clear()
    with host.lock:
        host._from_agent({"type": "sites", "project": [], "every": [], "sandbox": "", "open": 600, "refused": [], "id": "7"})
        host._from_agent({"type": "ready", "model": "m", "root": "/", "version": "0.0.1"})
    until(lambda: said(host, "state") and rows(host)["info:version"]["agentVersion"] == "0.0.1")
    site = rows(host)["info:sites"]["value"]
    assert 590 < site["open"] <= 600 and site["id"] == "7" and "sites" not in host.kinds()


def test_whats_new_opens_rows_that_are_there(host):  # noqa: F811
    settings.save({"otherAgents": {"codex": "ask"}})
    ask(host, {"type": "ready"})
    raw = (Path(__file__).parent.parent / "ui/src/app/places.ts").read_text(encoding="utf-8")
    keys = set(re.findall(r'setting\("([^"]+)"\)', raw))
    assert len(keys) == 7 and all(key in rows(host) or any(row.startswith(key + ".") for row in rows(host)) for key in keys)


def test_the_update_check_and_the_way_back(host, monkeypatch):  # noqa: F811
    looked = []
    monkeypatch.setattr(host.engine, "look", lambda: looked.append(settings.load()["updateCheck"]))
    ask(host, {"type": "ready"})
    assert rows(host)["updateCheck"]["value"] is True and rows(host)["info:version"]["back"] == "" and rows(host)["info:version"]["news"] is False
    ask(host, {"type": "set", "key": "updateCheck", "value": False}, "saved")
    until(lambda: looked == [False])  # the notice goes at once
    monkeypatch.setattr(release, "before", lambda version: ("0.9", ""))
    monkeypatch.setattr(updates, "news", lambda: {"notes": [1]})
    ask(host, {"type": "ready"})
    until(lambda: rows(host)["info:version"]["back"] == "0.9" and rows(host)["info:version"]["news"] is True)


def test_what_the_page_does_not_do_itself(host, monkeypatch):  # noqa: F811
    monkeypatch.setattr(engine, "stop", lambda: "llama.cpp stopped")
    ask(host, {"type": "ready"})
    for action in ("stop", "auto_presets", "init", "starters", "profile", "remove_model", ["x"]):
        host.on_message({"type": "settings", "msg": {"type": "action", "action": action}})
    until(lambda: {"type": "edit_presets"} in host.got() and {"run_init", "starters_menu_request", "notice"} <= set(host.kinds()))
    assert next(m for m in host.page if m["type"] == "notice")["text"] == "llama.cpp stopped"


# ---------- starters ----------

def put(file, text):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)


def test_starters_come_from_the_project_and_from_you(host, tmp_path):  # noqa: F811
    put(tmp_path / ".mentat/starters/Deploy Check.md", '---\nlabel: "ship it now"\nhint: Before a release\npin: yes\n---\nCheck $ARGUMENTS the deploy.\n')
    put(tmp_path / ".github/prompts/api.prompt.md", "Describe the API of ${input:what}")
    put(tmp_path / ".claude/commands/empty.md", "---\nlabel: x\n---\n")
    put(Path.home() / ".mentat/starters/api.md", "mine")
    put(Path.home() / ".mentat/starters/own.md", "Mine")
    got = answer(host, "starters", {"type": "get_starters"})
    assert [(s["id"], s["source"]) for s in got["items"]] == [("deploy-check", "repo"), ("api", "repo"), ("own", "user")]
    assert got["items"][0] == {"id": "deploy-check", "label": "Ship it", "hint": "Before a release", "icon": "spark", "prompt": "Check  the deploy.",
                               "pin": True, "source": "repo", "file": str(tmp_path / ".mentat/starters/Deploy Check.md")}
    assert answer(host, "starters", {"type": "hide_starter", "id": "api"})["hidden"] == ["api"]
    got = answer(host, "starters", {"type": "starter_set", "starter": "api", "hidden": False, "pinned": True})
    assert got["hidden"] == [] and got["pinned"] == ["api"]
    assert answer(host, "starters", {"type": "starter_set", "starter": "../x", "pinned": True})["pinned"] == ["api"]


def test_a_projects_starter_cannot_show_another_file(host, tmp_path):  # noqa: F811
    put(tmp_path / "home" / "secret.md", "the secret")
    project = tmp_path / "project"
    folder = project / ".mentat" / "starters"
    folder.mkdir(parents=True)
    (folder / "a.md").symlink_to(tmp_path / "home" / "secret.md")
    (folder / "b.md").symlink_to(folder / "b.md")
    os.mkfifo(folder / "c.md")
    put(folder / "d.md", "fine")
    host.folders = [project]
    assert [s["id"] for s in answer(host, "starters", {"type": "get_starters"})["items"]] == ["d"]


def test_a_new_starter_is_written_and_opened(host, tmp_path):  # noqa: F811
    got = answer(host, "open_path", {"type": "starter_add", "where": "project", "name": " Deploy   check "})
    file = tmp_path / ".mentat" / "starters" / "deploy-check.md"
    assert got["path"] == str(file) and file.read_text().startswith("---\nlabel: Deploy check\nicon: spark\n")
    file.write_text("My own words")
    assert answer(host, "open_path", {"type": "starter_add", "where": "project", "name": "deploy check"})["path"] == str(file) and file.read_text() == "My own words"
    answer(host, "open_path", {"type": "starter_add", "where": "all", "name": "../../x"})
    assert (Path.home() / ".mentat" / "starters" / "x.md").is_file()


def test_a_new_starter_stays_in_its_project(host, tmp_path):  # noqa: F811
    for name in ("", "one two three", None, "x" * 61):
        assert "one or two words" in answer(host, "notice", {"type": "starter_add", "where": "project", "name": name})["text"]
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "project").mkdir()
    (tmp_path / "project" / ".mentat").symlink_to(tmp_path / "elsewhere")
    host.folders = [tmp_path / "project"]
    assert "link" in answer(host, "notice", {"type": "starter_add", "where": "project", "name": "a"})["text"]
    host.empty = True
    assert "Open a project" in answer(host, "notice", {"type": "starter_add", "where": "project", "name": "a"})["text"]
    assert not list((tmp_path / "elsewhere").iterdir())


def test_what_counts_from_the_next_chat_is_what_the_agent_reads_at_its_start():
    assert websettings.AT_START == {s.key for s in settings.TABLE.values() if s.arg} - {"historyKeep", "notify"}
