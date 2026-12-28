"""The list of commands allowed from a card, and taking one back, on the page and in the terminal chat."""
import io
import json

import pytest

from mentat import agent, allowed, commands
from mentat.access import Access
from mentat.ssh import SSHManager

PREFIX = {"kind": "prefix", "rule": "docker restart"}


@pytest.fixture
def chat(tmp_path):
    said = io.StringIO()
    ui = agent.JsonUI(out=said)
    ui.said = said
    a = agent.Agent(tmp_path, "m", ui=ui, attribution=False)
    assert a.ssh.session_rules is ui.ssh_rules                          # what the list shows is what the SSH part goes by
    ui.access = a.access = Access(tmp_path, home=tmp_path / "home")
    cfg = tmp_path / "ssh_config"
    cfg.write_text("Host loki\n  HostName 192.0.2.243\nHost thor\n  HostName 192.0.2.244\n")
    a.ssh = SSHManager(config_path=cfg, rules_path=tmp_path / "hosts.json", local_hosts={"desk"}, session_rules=ui.ssh_rules)
    return a


def asks(a, host, command="docker restart web"):
    return a.ssh.decide(host, "exec", command)["action"] == "ask"


def send(a, *messages):
    before = len(a.ui.said.getvalue())
    agent.json_repl(a, inp=io.StringIO("".join(json.dumps(m) + "\n" for m in (*messages, {"type": "quit"}))))
    return [json.loads(x) for x in a.ui.said.getvalue()[before:].splitlines()]


def test_the_page_lists_an_ssh_command_with_its_host_and_takes_it_back(chat):
    for host in ("loki", "thor"):
        chat.ssh.remember_rule(host, "chat", PREFIX)
    agent.remember(chat.ui, "chat", PREFIX)
    assert not asks(chat, "loki")
    listed = [m for m in send(chat, {"type": "list_rules"}) if m["type"] == "rules"][0]["rules"]
    here, loki, thor = [{"scope": "chat", **PREFIX}, {"scope": "chat", "host": "loki", **PREFIX}, {"scope": "chat", "host": "thor", **PREFIX}]
    assert listed == [here, loki, thor]
    listed = [m for m in send(chat, {"type": "revoke_rule", **loki}, {"type": "list_rules"}) if m["type"] == "rules"][0]["rules"]
    assert listed == [here, thor]                                      # the same command here and on the other host stays
    assert asks(chat, "loki") and not asks(chat, "thor")
    send(chat, {"type": "revoke_rule", **here})
    assert allowed.rows(chat.ui, chat.access) == [thor]


def test_the_terminal_chat_lists_and_takes_back_by_the_number_it_showed(chat):
    def say(line):
        return commands.answer(chat, line, None, None)
    assert say("/allowed") == "no command was allowed from a card yet" and "/allowed first" in say("/allowed remove 1")
    agent.remember(chat.ui, "chat", {"kind": "exact", "rule": "make\n\x1b[2Jall"})
    chat.ssh.remember_rule("loki", "chat", PREFIX)
    agent.remember(chat.ui, "project", {"kind": "prefix", "rule": "npm test"})
    assert say("/allowed").splitlines() == ["1. make [2Jall · this chat", "2. docker restart ... · on loki · this chat",
                                            "3. npm test ... · this project", "Take one back: /allowed remove 1"]
    assert "taken back" in say("/allowed remove 1")
    assert say("/allowed remove 2") == "taken back, it asks again: docker restart ... · on loki · this chat"   # still its number
    assert asks(chat, "loki") and "already taken back" in say("/allowed remove 2")
    assert "no such line" in say("/allowed remove 9") and "/allowed lists them" in say("/allowed 3")
    assert "taken back" in say("/allowed remove 3") and not chat.access.command_rules()


def test_a_command_allowed_in_every_project_is_taken_back(chat):
    chat.access.store.parent.mkdir(parents=True, exist_ok=True)
    chat.access.store.write_text(json.dumps({"allowed_commands": ["make"]}))
    chat.ui.allow = ["make"]
    row = {"scope": "global", "kind": "prefix", "rule": "make"}
    assert allowed.rows(chat.ui, chat.access) == [row]
    allowed.remove(chat.ui, chat.access, row)
    assert not allowed.rows(chat.ui, chat.access) and chat.ui.allow == []
