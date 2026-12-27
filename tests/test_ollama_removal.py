"""Removing Ollama (#706): asked first, refused until llama.cpp answers, and only Ollama's own files."""
import sys

import pytest

from mentat import cli, engine, offline, ollama_removal as rem
from mentat.system import Runner


@pytest.fixture
def pc(monkeypatch, tmp_path):
    """A computer in tmp_path where mentat had set up Ollama. Its commands are recorded; only `rm` really runs."""
    system = [tmp_path / "bin/ollama", tmp_path / "lib/ollama", tmp_path / "share/ollama", tmp_path / "ollama.service",
              tmp_path / "ollama.service.d", tmp_path / "wants"]
    for p in system[1:3] + system[4:5]:
        p.mkdir(parents=True)
    for p in (system[0], system[3], system[4] / "mentat.conf", system[2] / "blob"):
        p.parent.mkdir(exist_ok=True)
        p.write_text("x" * 5000)
    own = tmp_path / "home/.ollama"
    own.mkdir(parents=True)
    mine = tmp_path / "home/engine/model.gguf"  # mentat's own
    mine.parent.mkdir()
    mine.write_text("x")
    for name, value in {"PROGRAM": system[0], "SHARE": system[2], "UNIT": system[3], "SYSTEM": system, "OWN": [own, tmp_path / "gate"], "KEPT": tmp_path / "keep"}.items():
        monkeypatch.setattr(rem, name, value)
    monkeypatch.setattr(rem.ollama, "DROPIN", system[4] / "mentat.conf")
    monkeypatch.setattr(rem.shutil, "which", lambda name: str(system[0]) if system[0].exists() else None)
    monkeypatch.setattr(rem, "sudo_prefix", lambda: [])
    monkeypatch.setattr(rem, "_get", lambda path: {"models": [{"name": "old:7b", "size": 4_700_000_000}]} if path == "/api/tags" else {})
    monkeypatch.setattr(rem, "_models_elsewhere", lambda: "")
    monkeypatch.setattr(rem.gpuqueue, "jobs", lambda: ([], []))
    monkeypatch.delenv("SUDO_USER", raising=False)
    monkeypatch.setattr(cli, "models_in_use", lambda: ["gemma4:12b"])
    monkeypatch.setattr(engine, "complete", lambda m: True)
    monkeypatch.setattr(rem, "_still_runs", lambda: False)
    monkeypatch.setattr(rem, "_has", lambda *a: False)
    for name in ("RULES_PATH", "UNIT_PATH", "FLAG"):
        monkeypatch.setattr(offline, name, tmp_path / name)
    monkeypatch.setattr(offline, "was_enabled", lambda: False)
    monkeypatch.setattr(engine, "binary", lambda: mine)
    monkeypatch.setattr(engine, "start", lambda: "up")
    monkeypatch.setattr(engine, "check", lambda m: {"tok_s": 9, "tools": True})
    ran, real = [], Runner.run
    monkeypatch.setattr(Runner, "run", lambda self, cmd, **kw: (ran.append(cmd), real(self, cmd, **kw) if cmd[0] == "rm" else None)[1])
    monkeypatch.setattr(sys, "stdin", type("Tty", (), {"isatty": staticmethod(lambda: True)})())
    return type("Pc", (), {"system": system, "own": own, "mine": mine, "ran": ran})


def answer(monkeypatch, text):
    monkeypatch.setattr("builtins.input", lambda q: text)


def test_yes_removes_ollama_and_keeps_mentats_files(pc, monkeypatch, capsys):
    answer(monkeypatch, "y")
    monkeypatch.setattr(rem, "_size", lambda p: None if p == rem.SHARE else 1000)  # closed to this user: Ollama says
    assert cli.main(["uninstall", "--ollama"]) == 0
    out = capsys.readouterr().out
    assert "4.7 GB" in out and "old:7b" in out and "Other apps" in out and "Ollama removed" in out
    assert not any(p.exists() for p in [*pc.system, pc.own]) and pc.mine.exists()


@pytest.mark.parametrize("text", ["", "n"])
def test_no_is_the_default_and_is_not_asked_again(pc, monkeypatch, text):
    answer(monkeypatch, text)
    assert rem.offered()
    assert cli.main(["uninstall", "--ollama"]) == 0
    assert pc.ran == [] and pc.system[0].exists() and not rem.offered()


def test_update_offers_only_where_mentat_set_ollama_up(pc, monkeypatch):
    asked = []
    monkeypatch.setattr(cli, "ensure_defaults", lambda r, quiet=False: 0)
    monkeypatch.setattr(cli, "remove_ollama", lambda r, offer: asked.append(offer))
    cli._models_after_update(Runner())
    assert asked == [True]
    rem.ollama.DROPIN.unlink()
    cli._models_after_update(Runner())
    monkeypatch.setattr(cli, "ensure_defaults", lambda r, quiet=False: 1)  # the models didn't arrive
    cli._models_after_update(Runner())
    assert asked == [True]


def test_an_unattended_run_removes_nothing(pc, monkeypatch):
    monkeypatch.setattr(sys, "stdin", type("Pipe", (), {"isatty": staticmethod(lambda: False)})())
    assert cli.main(["uninstall", "--ollama"]) == 1 and pc.ran == []


def test_refuses_until_llamacpp_answers_or_while_in_use(pc, monkeypatch, capsys):
    def silent(model):
        raise RuntimeError("no answer")
    monkeypatch.setattr(engine, "check", silent)
    assert cli.main(["uninstall", "--ollama", "--yes"]) == 1 and "no answer" in capsys.readouterr().out
    monkeypatch.setattr(rem, "_get", lambda path: {"models": [{"name": "old:7b"}]})
    assert "loaded" in rem.blocked([])
    monkeypatch.setattr(rem, "_get", lambda path: None)
    monkeypatch.setattr(engine, "complete", lambda m: False)
    assert "Missing: gemma4:12b" in rem.blocked(["gemma4:12b"])
    monkeypatch.setattr(rem.gpuqueue, "jobs", lambda: ([], ["job"]))
    assert "GPU job" in rem.blocked([])
    monkeypatch.setenv("SUDO_USER", "me")
    assert "without sudo" in rem.blocked([])
    monkeypatch.setattr(rem.shutil, "which", lambda name: "/snap/bin/ollama")
    assert "/snap/bin/ollama" in rem.blocked([])
    assert pc.ran == []


def test_nothing_is_deleted_while_ollama_still_runs(pc, monkeypatch, capsys):
    monkeypatch.setattr(rem, "_still_runs", lambda: True)  # someone's own `ollama serve`
    assert cli.main(["uninstall", "--ollama", "--yes"]) == 1
    assert "nothing was deleted" in capsys.readouterr().out and pc.system[2].exists()
    assert "enable" in pc.ran[-1]  # its service is back on


def test_a_wrong_sudo_password_changes_nothing(pc, monkeypatch, capsys):
    monkeypatch.setattr(rem, "sudo_prefix", lambda: ["sudo"])
    monkeypatch.setattr(Runner, "run", lambda self, cmd, **kw: pc.ran.append(cmd) or type("R", (), {"returncode": 1})())
    assert cli.main(["uninstall", "--ollama", "--yes"]) == 1
    assert pc.ran == [["sudo", "-v"]] and "nothing was changed" in capsys.readouterr().out


def test_says_what_it_cannot_know_and_what_stays(pc, monkeypatch, capsys):
    monkeypatch.setattr(rem, "_get", lambda path: None)  # stopped
    monkeypatch.setattr(rem, "_size", lambda p: None if p == rem.SHARE else 1000)
    cli.main(["uninstall", "--ollama", "--dry-run"])
    assert "can't be listed" in (out := capsys.readouterr().out) and "or more" in out
    monkeypatch.setattr(rem, "_models_elsewhere", lambda: "/data/models")
    cli.main(["uninstall", "--ollama", "--dry-run"])
    assert "stay where they are: /data/models" in capsys.readouterr().out and pc.system[2].exists()


def test_a_second_run_finishes_a_removal_that_stopped_half_way(pc, monkeypatch):
    for p in pc.system:
        Runner().run(["rm", "-rf", str(p)])
    assert cli.main(["uninstall", "--ollama", "--yes"]) == 0 and not pc.own.exists()


def test_the_panel_can_ask_without_loading_a_model(pc, monkeypatch, capsys):
    monkeypatch.setattr(engine, "check", lambda m: pytest.fail("loaded a model"))
    assert cli.main(["uninstall", "--ollama", "--json"]) == 0
    assert '"ask": true' in capsys.readouterr().out and pc.ran == []
    cli.main(["uninstall", "--keep-ollama"])
    cli.main(["uninstall", "--ollama", "--json"])
    assert '"ask": false' in capsys.readouterr().out and pc.system[0].exists()
