"""What the command line was told or found is kept: the model picked in setup, the pinned llama.cpp, --read-dir, --context."""
import json
import time
import types

import pytest

from mentat import cli, engine, enginebuild, llm, settings, windows
from mentat.orchestrator import Orchestrator
from mentat.system import Machine, Runner

PINNED = enginebuild.BUILD


@pytest.fixture
def pc(monkeypatch):
    """A PC with a 16 GB card; downloads are only noted down."""
    it = types.SimpleNamespace(os="linux", got=[], forwarded=[])
    monkeypatch.delenv("MENTAT_SETTINGS")
    monkeypatch.setattr(cli, "detect", lambda: Machine(it.os, "GPU", 16.0, 32.0))
    monkeypatch.setattr(cli.enginebuild, "system_libraries", lambda r: None)
    monkeypatch.setattr(cli, "download_model", lambda r, model: it.got.append(model) or model)
    monkeypatch.setattr(cli, "install_self", lambda r, source=None: True)
    for name, reply in (("install", "installed"), ("start", ""), ("check", {"tok_s": 50, "tools": True})):
        monkeypatch.setattr(engine, name, lambda *a, reply=reply: reply)
    monkeypatch.setattr(windows, "setup", lambda r, source, forward, *a, **k: it.forwarded.append(forward) or 0)
    return it


def setup(*words) -> int:
    return cli.main(["setup", "--yes", *words])


@pytest.mark.parametrize("words, model", [(["--tier", "small"], "qwen3.5:4b"), (["--model", "gemma4:12b"], "gemma4:12b")])
def test_the_model_picked_in_setup_is_the_one_in_use(pc, words, model):
    assert setup(*words) == 0
    assert pc.got == [model] == cli.models_in_use() and settings.load()["model"] == model
    assert cli.default_models() == []  # nothing left to download by itself


def test_setup_without_a_pick_saves_none_and_keeps_an_earlier_one(pc):
    assert setup() == 0 and settings.load()["model"] == ""
    settings.save({"model": "gemma4:12b"})
    pc.got.clear()
    assert setup() == 0 and settings.load()["model"] == "gemma4:12b" and pc.got == ["gemma4:12b"]
    assert setup("--tier", "small", "--dry-run") == 0 and settings.load()["model"] == "gemma4:12b"


@pytest.mark.parametrize("words, model", [([], ""), (["--tier", "small"], "qwen3.5:4b"), (["--tier", "small", "--model", "gemma4:12b"], "gemma4:12b")])
def test_from_windows_only_a_pick_is_kept(pc, words, model):
    pc.os = "windows"
    assert setup(*words) == 0
    pc.os = "wsl"
    assert cli.main(["setup", "--from-windows", *pc.forwarded[0]]) == 0
    assert settings.load()["model"] == model


@pytest.mark.parametrize("error, said", [(RuntimeError("no room"), "Setup stopped: no room\n"), (KeyError("x"), "Setup stopped: KeyError: 'x'\n")])
def test_setup_that_breaks_says_what_to_do_next(pc, monkeypatch, capsys, error, said):
    def breaks(*a):
        raise error
    monkeypatch.setattr(cli, "setup_linux", breaks)
    assert cli.main(["setup", "--yes"]) == 1
    out = capsys.readouterr().out
    assert said in out and "Run setup again." in out


def test_setup_names_the_context_the_card_gives_the_picked_model(pc, capsys):
    assert setup("--tier", "small") == 0  # 16k is what that model gets on the small cards
    out = capsys.readouterr().out
    assert out.count("32k context") == 2 and "16k" not in out


@pytest.fixture
def builds(monkeypatch, tmp_path):
    """mentat's engine folder with an older build in it. The pinned one comes with install()."""
    monkeypatch.setattr(engine, "DIR", tmp_path / "engine")
    monkeypatch.delenv("MENTAT_MODEL_ENSURE")
    monkeypatch.delenv("MENTAT_LLAMACPP_API")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(cli, "_missing", lambda models: [])
    monkeypatch.setattr(cli, "_sandbox", lambda r, asked: 0)
    monkeypatch.setattr(cli.ollama_removal, "offered", lambda: False)

    def add(build):
        exe = engine.DIR / "llama.cpp" / build / "llama-server"
        exe.parent.mkdir(parents=True)
        exe.write_text("#!/bin/sh\n")
        exe.chmod(0o755)
        return str(exe)
    monkeypatch.setattr(engine, "install", lambda: add(PINNED) and f"llama.cpp {PINNED} installed")
    return types.SimpleNamespace(add=add, old=add("b1"))


def test_an_update_brings_the_pinned_llama_cpp(builds, monkeypatch, capsys):
    assert engine.binary() == builds.old and engine.behind()
    monkeypatch.setenv("MENTAT_MODEL_ENSURE", "off")  # the panel's Update: its reloaded window does this part
    cli._models_after_update(Runner())
    assert engine.binary() == builds.old
    monkeypatch.delenv("MENTAT_MODEL_ENSURE")
    capsys.readouterr()
    assert cli.main(["models", "ensure", "--check", "--json"]) == 0 and engine.binary() == builds.old
    assert json.loads(capsys.readouterr().out) == {"missing": [f"llama.cpp {PINNED}"], "ask": []}
    cli._models_after_update(Runner())
    assert PINNED in engine.binary() and not engine.behind() and PINNED in capsys.readouterr().out
    assert cli.main(["models", "ensure", "--check", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["missing"] == []


def test_without_internet_the_older_llama_cpp_stays(builds, monkeypatch, capsys):
    def no_net():
        raise OSError("no network")
    monkeypatch.setattr(engine, "install", no_net)
    cli._models_after_update(Runner())
    assert engine.binary() == builds.old and "the older one stays: no network" in capsys.readouterr().out
    wanted = [f"llama.cpp {PINNED}"]
    assert cli.can_wait(wanted) == (True, True)  # the page's next start leaves it: mentat works with the older one
    now = time.time()
    monkeypatch.setattr(cli.time, "time", lambda: now + cli.AGAIN)
    assert cli.can_wait(wanted) == (False, True) and cli.can_wait(["llama.cpp b2"]) == (False, False)
    assert cli.can_wait([*wanted, "gemma4:12b"]) == (False, False)  # it can't answer without that one
    monkeypatch.setattr(engine, "install", lambda: builds.add(PINNED))
    cli._models_after_update(Runner())
    assert cli.can_wait(wanted) == (False, False)  # it came, so nothing is noted any more


def test_a_llama_server_of_the_persons_own_is_left_alone(builds, monkeypatch):
    monkeypatch.setenv("MENTAT_LLAMA_SERVER", builds.old)
    assert engine.binary() == builds.old and not engine.behind()
    monkeypatch.delenv("MENTAT_LLAMA_SERVER")
    monkeypatch.setenv("MENTAT_LLAMACPP_API", "http://127.0.0.1:9")  # a server they started themselves
    assert not engine.behind()
    monkeypatch.delenv("MENTAT_LLAMACPP_API")
    monkeypatch.setattr(engine, "DIR", engine.DIR / "none")
    monkeypatch.setattr(engine.shutil, "which", lambda name: "/usr/bin/llama-server")
    assert engine.binary() == "/usr/bin/llama-server" and not engine.behind()


@pytest.mark.parametrize("broken", ["", "distro", "internet"])
def test_doctor_on_windows_fails_when_a_check_fails(pc, monkeypatch, capsys, broken):
    pc.os = "windows"
    monkeypatch.setattr(windows, "DISTRO", "Ubuntu")
    monkeypatch.setattr(windows, "select_distro", lambda: None)
    monkeypatch.setattr(windows, "distros", lambda: [] if broken == "distro" else ["Ubuntu"])
    monkeypatch.setattr(windows, "wsl_probe", lambda: "timed out" if broken == "internet" else "")
    assert cli.main(["doctor"]) == int(bool(broken))
    assert "wsl -d Ubuntu -- ~/.local/bin/mentat doctor" in capsys.readouterr().out


@pytest.mark.parametrize("flags", [["--json"], ["--once", "hi"]])
def test_read_dir_and_context_reach_the_workers(tmp_path, monkeypatch, flags):
    project, etl, seen = tmp_path / "shop", tmp_path / "etl", []
    project.mkdir()
    etl.mkdir()
    (etl / "load.sql").write_text("SELECT 1")

    def note(orch):
        worker = orch._spawn_worker()
        seen.append((worker.context, worker.call("read_file", {"path": str(etl / "load.sql")}), orch.ui.access.read_folders()))
        return ""
    monkeypatch.setattr(engine, "start", lambda: None)
    monkeypatch.setattr(llm, "local_models", lambda: [])
    monkeypatch.setattr(cli.agent, "json_repl", lambda a, orchestrator: note(orchestrator) or 0)
    monkeypatch.setattr(Orchestrator, "run", lambda self, task: note(self))
    args = ["agent", "--dir", str(project), "--orchestrator", "--read-dir", str(etl), "--context", "9000", *flags]
    assert cli.main(args) == 0
    [(context, text, folders)] = seen
    assert context == 9000 and "SELECT 1" in text and etl in folders
