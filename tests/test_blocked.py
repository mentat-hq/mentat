"""The lines for blocked sites (blocked.py): what they say, and that a press trusts only what was really blocked."""
import types

import pytest

from mentat import access as access_mod, blocked, commands, netgate, sites


def make(tmp_path):
    said = []
    return types.SimpleNamespace(access=access_mod.Access(tmp_path / "p"), emit=said.append, said=said)


@pytest.fixture
def ui(tmp_path, monkeypatch):
    monkeypatch.delenv("MENTAT_RUNS_THIS", raising=False)
    (tmp_path / "p").mkdir()
    ui = make(tmp_path)
    yield ui
    if t := blocked.of(ui).timer:
        t.cancel()


def end(ui, *names, **event):
    blocked.add(ui, list(names))
    return blocked.ends(ui, {"type": "done", "text": "x", **event}).get("blocked")


def press(ui, act="trust", n=1):
    blocked.message(ui, ui.access, {"id": f"{blocked.of(ui).word}-{n}", "act": act})
    return ui.said[-1]["sites"][0]


def test_the_lines_follow_the_switch_and_a_press(ui):
    assert end(ui) is None
    row = end(ui, "grafana.corp:3000")["sites"][0]
    assert row == {"id": f"{blocked.of(ui).word}-1", "site": "grafana.corp:3000", "trusted": False, "undo": False, "why": "trusting is off"}
    assert press(ui)["why"] == "trusting is off" and not sites.trusted(ui.access) and not blocked.of(ui).timer
    sites.allow(ui.access, True)
    blocked.again(ui)
    assert ui.said[-1]["sites"][0]["why"] == "" and 599 <= blocked.of(ui).timer.interval <= 602  # said again when the switch ends
    assert press(ui)["undo"] and sites.trusted(ui.access) == ["grafana.corp:3000"]
    sites.allow(ui.access, False)
    assert press(ui, "undo")["why"] == "trusting is off" and sites.trusted(ui.access) == []  # taking it back works while the switch is off


@pytest.mark.parametrize("name, why", [("gitlab.com", "name a repository"), ("webhook.site", "can't be trusted"), ("169.254.169.254:80", "can't be trusted"),
                                       ("xn--80ak6aa92e.com", "check the name"), ("8.8.8.8", "check the name"), ("[2a00:1450:4001::200e]", "check the name"),
                                       ("a" * 60 + ".corp.example", "check the name"), ("evil.github.io", "check the name"), ("b.s3.amazonaws.com", "c"), ("x.ngrok-free.app", "check the name")])
def test_a_site_that_no_line_can_trust(ui, name, why):
    sites.allow(ui.access, True)
    assert end(ui, name)["sites"][0]["why"].startswith(why)
    press(ui)
    assert not sites.trusted(ui.access)


@pytest.mark.parametrize("msg", [{}, {"id": "WORD-9", "act": "trust"}, {"id": 1, "act": "trust"}, {"id": "WORD-1", "act": "x"}, {"id": [], "act": "trust"}, {"id": "WORD--1", "act": "trust"},
                                 {"id": "WORD-1", "act": "undo"}, {"id": "a.corp", "act": "trust"}, {"id": "WORD-1\n", "act": "trust"}])
def test_a_press_that_names_no_line_does_nothing(ui, msg):
    sites.allow(ui.access, True)
    end(ui, "a.corp")
    blocked.message(ui, ui.access, {k: v.replace("WORD", blocked.of(ui).word) if isinstance(v, str) else v for k, v in msg.items()})
    assert not sites.trusted(ui.access)


def test_an_old_line_never_means_a_new_site(ui, tmp_path):
    sites.allow(ui.access, True)
    old = end(ui, "grafana.corp")["sites"][0]["id"]
    after = make(tmp_path)  # mentat started again
    end(after, "evil.example")
    blocked.message(after, after.access, {"id": old, "act": "trust"})
    assert not sites.trusted(after.access) and after.said == [{"type": "blocked", "sites": [{"id": old, "trusted": False, "undo": False, "why": blocked.CHECK}]}]


def test_three_lines_and_a_number(ui):
    shown = end(ui, *(f"h{i}.corp" for i in range(5)))
    assert len(shown["sites"]) == 3 and shown["more"] == 2
    assert end(ui) is None  # said once
    for _ in range(90):
        end(ui, "a.corp")
    assert len(blocked.of(ui).lines) == 60 and max(blocked.of(ui).lines) == 93


def test_a_stop_with_nothing_running_keeps_them(ui):
    assert end(ui, "a.corp", type="cancelled", idle=True) is None
    assert end(ui)["sites"][0]["site"] == "a.corp"


def test_settings_move_the_lines_and_an_error_ends_them(ui):
    end(ui, "a.corp")
    blocked.message(ui, ui.access, {"type": "sites", "act": "allow", "on": True})
    assert [x["type"] for x in ui.said] == ["sites", "blocked"] and ui.said[-1]["sites"][0]["why"] == ""
    assert end(ui, "b.corp", type="error") is None and end(ui) is None


def test_a_port_that_the_gate_refuses_is_not_trusted(ui):
    sites.allow(ui.access, True)
    sites.change(ui.access, "git.corp", True)
    assert not end(ui, "git.corp:22")["sites"][0]["trusted"] and end(ui, "git.corp")["sites"][0]["trusted"]


def test_the_gate_names_what_it_refused(ui):
    import socket
    with socket.create_server(("127.0.0.1", 0)) as s:
        gate = netgate.Gate(s, lambda: [])
        for host in ("[2a00:1450::e]:443", "a.corp:443", "a.corp:443"):
            with socket.create_connection(s.getsockname()) as c:
                c.sendall(f"CONNECT {host} HTTP/1.1\r\n\r\n".encode())
                assert b"403" in c.recv(999)
        assert gate.since() == ["[2a00:1450::e]:443", "a.corp:443"] and gate.since() == []
        gate.close()


def test_trust_in_the_terminal(ui):
    def say(line):
        return commands.answer(types.SimpleNamespace(ui=ui), line, None, None)
    assert say("/trust") == "no site was blocked"
    blocked.add(ui, ["a.corp", "gitlab.com"])  # also where no line came under the answer
    assert say("/trust") == "1. Blocked a.corp · trusting is off\n2. Blocked gitlab.com · name a repository\nTrust sites for 10 minutes: /trust on"
    assert "is off" in say("/trust 1") and "is off" in say("/trust b.corp")
    assert "10 minutes" in say("/trust on")
    assert "1. Blocked a.corp · /trust 1" in say("/trust")
    assert say("/trust 1").endswith("a.corp") and "name a repository" in say("/trust 2") and "no such line" in say("/trust 7")
    assert say("/trust").startswith("1. Trusted a.corp") and say("/trust b.corp").endswith("b.corp")
    end(ui, "c.corp")
    assert say("/trust").startswith("3. Blocked c.corp") and "is off" in say("/trust off")


def test_a_command_of_mentat_cannot_trust(ui, monkeypatch):
    sites.allow(ui.access, True)
    end(ui, "a.corp")
    monkeypatch.setenv("MENTAT_RUNS_THIS", "1")
    assert "not trusted" in commands.answer(types.SimpleNamespace(ui=ui), "/trust 1", None, None)
    assert not sites.trusted(ui.access)
