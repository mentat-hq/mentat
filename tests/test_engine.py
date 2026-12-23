"""Starting and stopping llama.cpp's server (docs/plans/llama-server.md)."""
import hashlib
import io
import json
import os
import socket
import stat
import sys

import pytest

from mentat import cli, dockerhub, engine, gpuqueue, hardware, llamacpp, llm, offline, reviewer, sources

STUB = f"""#!{sys.executable}
import http.server, json, os, sys
a = sys.argv
json.dump([a, sorted(k for k in os.environ if k.startswith(("LLAMA_", "MENTAT_")))], open("seen.json", "w"))
if os.path.exists("broken"):
    sys.exit("error: no such device")
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if os.path.exists("deaf") and "reload" in self.path:
            return self.send_error(500)
        open("paths", "a").write(self.path + "\\n")
        self.send_response(200); self.end_headers()
        self.wfile.write(b'{{"data": [{{"id": "gemma4-12b", "aliases": ["gemma4:12b"]}}]}}')
http.server.HTTPServer(("127.0.0.1", int(a[a.index("--port") + 1])), H).serve_forever()
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    d = tmp_path / "engine"
    monkeypatch.setattr(engine, "DIR", d)
    monkeypatch.setattr(gpuqueue, "LOCK", str(tmp_path / "no-lock"))  # not this machine's real GPU queue
    monkeypatch.setattr(engine, "MODELS", tmp_path / "models")
    monkeypatch.setattr(llamacpp, "KEY_FILE", d / "key")
    monkeypatch.setattr(llamacpp, "CONFIG", tmp_path / "choice")
    monkeypatch.setattr(offline, "FLAG", tmp_path / "offline")
    monkeypatch.setenv("MENTAT_LLAMACPP_API", f"http://127.0.0.1:{port}")
    server = d / "llama.cpp" / "b1" / "llama-server"
    server.parent.mkdir(parents=True)
    server.write_text(STUB)
    server.chmod(0o755)
    for name in ("gemma4-12b/gemma-4-12b-it-Q4_K_M.gguf", "gemma4-12b/mtp-gemma.gguf", "gemma4-12b/mmproj-F16.gguf",
                 "nemotron-3-nano-4b/n.gguf", "ornith-9b/mmproj-only.gguf"):
        f = tmp_path / "models" / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.touch()
    yield d
    engine.stop()


def test_start_is_private_and_stop_ends_it(home, monkeypatch):
    monkeypatch.setenv("LLAMA_ARG_HOST", "0.0.0.0")
    monkeypatch.setenv("LLAMA_ARG_TOOLS", "all")
    assert "gemma4:12b, nemotron-3-nano:4b" in engine.start()
    args, env = json.loads((home / "seen.json").read_text())
    assert env == [] and args[args.index("--host") + 1] == "127.0.0.1"
    assert {"--offline", "--no-ui", "--api-key-file"} <= set(args) and args[args.index("--cors-origins") + 1] == "localhost"
    assert not {"--tools", "--agent", "--props", "--media-path", "--api-key"} & set(args)
    key = (home / "key").read_text().strip()
    assert len(key) > 30 and key not in " ".join(args) and llamacpp.headers()["Authorization"] == f"Bearer {key}"
    assert all(stat.S_IMODE((home / f).stat().st_mode) == 0o600 for f in ("key", "models.ini", "server.log"))
    assert "already runs" in engine.start() and "  gemma4:12b  (loaded)" in engine.status()
    assert "\nllama.cpp: running on http" in engine.status()  # the panel reads both lines (vscode-extension/engine.js)
    assert engine.stop() == "llama.cpp stopped" and not llamacpp.running()
    assert engine.stop() == "llama.cpp is not running"


def test_preset_pins_memory_and_names(home):
    text = engine.preset(["gemma4:12b", "nemotron-3-nano:4b"], hardware.pick(16))
    gemma, reviewer = text.split("[gemma4-12b]")[1].split("[nemotron-3-nano-4b]")
    for line in ("parallel = 1", "fit = off", "cache-ram = 2048", "ctx-checkpoints = 8", "n-gpu-layers = 999"):
        assert line in text.split("[gemma4-12b]")[0]
    assert "alias = gemma4:12b\n" in gemma and "ctx-size = 32768" in gemma and "spec-type = draft-mtp" in gemma
    assert "image-min-tokens = 512" in gemma and "image-max-tokens = 512" in gemma and "image" not in reviewer
    assert "mmproj = " in gemma and "ctx-size = 16384" in reviewer and "draft" not in reviewer
    cpu = engine.preset([], hardware.pick(None))
    assert "n-gpu-layers = 0" in cpu and "n-gpu-layers-draft = 0" in cpu and "ctx-size = 16384" in cpu


def test_says_what_is_wrong(home, monkeypatch, tmp_path):
    (home / "broken").touch()
    with pytest.raises(RuntimeError, match="no such device"):
        engine.start()
    monkeypatch.setattr(engine, "MODELS", tmp_path / "none")
    with pytest.raises(RuntimeError, match="no model files"):
        engine.start()
    monkeypatch.setenv("MENTAT_LLAMA_SERVER", str(tmp_path / "gone"))
    with pytest.raises(RuntimeError, match="llama-server not found"):
        engine.start()


def test_never_replaces_a_server_it_cant_reach_or_trusts_a_stranger(home, monkeypatch):
    engine.start()
    key = (home / "key").read_text()
    with monkeypatch.context() as m:
        m.setattr(llamacpp, "running", lambda: False)  # alive, but not answering
        with pytest.raises(RuntimeError, match="not answering"):
            engine.start()
    assert (home / "key").read_text() == key
    with monkeypatch.context() as m:
        m.setattr(llamacpp, "API", llamacpp.api())
        m.delenv("MENTAT_LLAMACPP_API")
        m.setattr(engine, "_pid", lambda: 0)
        with pytest.raises(RuntimeError, match="another program"):
            engine.start()


def test_stop_leaves_a_reused_pid_alone(home):
    (home / "pid").write_text(str(os.getpid()))
    assert engine.stop() == "llama.cpp is not running"


def test_use_and_cli(home, monkeypatch, capsys):
    monkeypatch.delenv("MENTAT_ENGINE")
    assert cli.main(["engine", "use", "llamacpp"]) == 0 and llamacpp.on()
    assert cli.main(["engine"]) == 0 and "not running" in capsys.readouterr().out
    assert cli.main(["engine", "use"]) == 2 and cli.main(["engine", "stop", "ollama"]) == 2
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")
    assert "wins" in engine.use("ollama")


def test_models_are_listed_unloaded_and_removed(home, monkeypatch, capsys):
    folder = home.parent / "models" / "gemma4-12b"
    (folder / "notes.txt").write_text("mine")
    gone = []
    monkeypatch.setattr(llamacpp, "models", lambda timeout=3: [{"name": "gemma4:12b", "loaded": not gone}])
    monkeypatch.setattr(llamacpp, "unload", gone.append)
    assert cli.main(["engine", "models", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == [{"name": "gemma4:12b", "bytes": 0, "loaded": True, "files": {}},
                                                   {"name": "nemotron-3-nano:4b", "bytes": 0, "loaded": False, "files": {}}]
    assert engine.unload("nemotron-3-nano:4b").endswith("not loaded") and gone == []
    assert cli.main(["engine", "remove", "gemma4:12b"]) == 0 and gone == ["gemma4:12b"]
    assert [f.name for f in folder.iterdir()] == ["notes.txt"]  # only the model's files, never someone else's
    for args in (["remove"], ["remove", "../engine"], ["use"], ["use", "x"], ["stop", "gemma4:12b"]):
        assert cli.main(["engine", *args]) in (1, 2), args
    assert (home / "llama.cpp").is_dir()


def test_get_downloads_only_what_is_missing(home, monkeypatch, capsys):
    folder, data = home.parent / "models" / "gemma4-12b", b"vision"

    def layer(name, blob):
        return {"digest": "sha256:" + hashlib.sha256(blob).hexdigest(), "size": len(blob),
                "annotations": {"org.cncf.model.filepath": name}}
    ref = {k: dockerhub.parse_ref(sources.catalog()["gemma4:12b"][k]) for k in ("docker", "drafter")}
    images = {ref["docker"][2]: [layer("gemma-4-12b-it-Q4_K_M.gguf", b""), layer("../../mmproj-F16.gguf", data)],
              ref["drafter"][2]: [layer("mtp-gemma.gguf", b""), layer("mmproj-F16.gguf", b"another")]}
    monkeypatch.setattr(dockerhub, "token", lambda repo: "t")
    monkeypatch.setattr(dockerhub, "manifest", lambda repo, r, tok: ({"layers": images[r]}, r))
    monkeypatch.setattr(dockerhub, "_get", lambda url, *a, **k: io.BytesIO(data))
    monkeypatch.setattr(offline, "is_on", lambda: False)
    assert cli.main(["engine", "get", "gemma4:12b"]) == 0
    assert "downloaded mmproj-F16.gguf" in capsys.readouterr().out
    vision = folder / "mmproj-F16.gguf"
    assert vision.read_bytes() == data and not list(home.parent.rglob("*.part"))
    assert engine.checksums("gemma4:12b")["mmproj-F16.gguf"] == hashlib.sha256(data).hexdigest()
    assert engine.get("gemma4:12b").endswith("nothing missing")
    vision.write_bytes(b"VISION")
    (folder / "sha256.json").unlink()  # the right size but other content, put there by hand
    assert engine.get("gemma4:12b").endswith("downloaded mmproj-F16.gguf") and vision.read_bytes() == data
    vision.unlink()
    monkeypatch.setattr(dockerhub, "_get", lambda url, *a, **k: io.BytesIO(b"tamper"))
    assert cli.main(["engine", "get", "gemma4:12b"]) == 1 and "checksum" in capsys.readouterr().out.lower()
    assert not vision.exists() and not list(home.parent.rglob("*.part"))
    monkeypatch.setattr(dockerhub, "manifest", lambda repo, r, tok: ({"layers": images[r]}, "sha256:other"))
    with pytest.raises(RuntimeError, match="pinned"):
        engine.get("gemma4:12b")
    monkeypatch.setattr(offline, "is_on", lambda: True)
    for name in ("gemma4:12b", "no-such:1b", "../x"):
        with pytest.raises(RuntimeError):
            engine.get(name)


def test_use_and_ensure_get_models_for_llamacpp(home, monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")
    monkeypatch.delenv("MENTAT_MODEL_ENSURE")
    monkeypatch.setattr(offline, "is_on", lambda: False)
    monkeypatch.setattr(cli.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(cli, "models_in_use", lambda *a: ["gemma4:12b", "qwen3.5:9b"])
    monkeypatch.setattr(cli, "mentat_defaults", lambda *a: {"gemma4:12b", "qwen3.5:9b"})
    settings, got = tmp_path / "settings.json", []
    monkeypatch.setattr(cli.vscode, "user_settings_path", lambda os_name: settings)
    monkeypatch.setattr(engine, "get", lambda m: got.append(m) or f"{m}: downloaded")
    assert cli.main(["models", "ensure"]) == 0 and got == ["gemma4:12b", "qwen3.5:9b"]  # gemma was never checked
    folder = home.parent / "models" / "gemma4-12b"
    (folder / "sha256.json").write_text(json.dumps({f.name: "x" for f in folder.glob("*.gguf")}))
    got.clear()
    assert cli.main(["models", "ensure"]) == 0 and got == ["qwen3.5:9b"]  # gemma is on disk, though no server runs
    assert cli.main(["use", "gemma4:12b"]) == 0 and "gemma4:12b" in settings.read_text()


def test_downloading_a_model_brings_the_engine(home, monkeypatch, capsys):
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")
    folder, got = home.parent / "models" / "gemma4-12b", []
    (folder / "sha256.json").write_text(json.dumps({f.name: "x" for f in folder.glob("*.gguf")}))
    assert cli._missing(["gemma4:12b"]) == []
    monkeypatch.setattr(engine, "binary", lambda: None)
    monkeypatch.setattr(engine, "install", lambda: got.append("engine") or "installed")
    assert cli._missing(["gemma4:12b"]) == ["gemma4:12b"]  # the panel's start-up check fetches both
    assert cli.download_model(cli.Runner(dry_run=False), "gemma4:12b") == "gemma4:12b" and got == ["engine"]


def test_a_failed_check_keeps_a_model_that_works(home, monkeypatch, capsys):
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")
    def no_internet(*a):
        raise OSError("no internet")
    monkeypatch.setattr(engine, "_wanted", no_internet)
    monkeypatch.setattr(offline, "is_on", lambda: False)
    run = cli.Runner(dry_run=False)
    assert cli.download_model(run, "gemma4:12b") == "gemma4:12b" and "no internet" in capsys.readouterr().out
    assert cli.download_model(run, "qwen3.5:9b") is None
    folder = home.parent / "models" / "gemma4-12b"
    (folder / "sha256.json").write_text(json.dumps({f.name: "x" for f in folder.glob("*.gguf")}))
    assert engine.complete("gemma4:12b") and cli.download_model(run, "gemma4:12b") == "gemma4:12b"
    assert "already downloaded" in capsys.readouterr().out
    (folder / "mmproj-F16.gguf").unlink()
    assert not engine.complete("gemma4:12b")


def test_refresh_tells_a_running_server(home):
    assert engine.refresh() == "" and not (home / "models.ini").exists()  # nothing runs, nothing to tell
    engine.start()
    assert "removed" in engine.remove("nemotron-3-nano:4b")
    assert "/models?reload=1" in (home / "paths").read_text() and "nemotron" not in (home / "models.ini").read_text()
    (home / "deaf").touch()
    assert "engine stop" in engine.refresh()


def test_doctor_checks_llamacpp(home, monkeypatch, capsys):
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")
    monkeypatch.setattr(cli.ollama, "installed", lambda: pytest.fail("Ollama isn't needed"))
    monkeypatch.setattr(engine, "check", lambda m: {"tok_s": 69.0, "tools": True})
    args = cli.build_parser().parse_args(["doctor", "--speed"])
    assert cli._doctor_llamacpp(args) == 0
    out = capsys.readouterr().out
    assert "llama.cpp started" in out and "69.0 tokens/sec" in out and "calls tools correctly" in out
    monkeypatch.setattr(engine, "binary", lambda: None)
    assert cli._doctor_llamacpp(args) == 1 and "mentat setup" in capsys.readouterr().out


def test_setup_on_llamacpp_never_touches_ollama(home, monkeypatch, capsys):
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")
    for name in ("install", "configure", "warm_check"):
        monkeypatch.setattr(cli.ollama, name, lambda *a, **k: pytest.fail("Ollama isn't needed"))
    assert cli.main(["setup", "--dry-run", "--tier", "medium", "--skip-vscode"]) == 0
    assert "[1/4] llama.cpp" in capsys.readouterr().out


def test_callers_find_models_and_restart_a_dead_server(home, monkeypatch):
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")
    for name in ("local_models", "running", "read_dropin"):
        monkeypatch.setattr(cli.ollama, name, lambda *a: pytest.fail("Ollama isn't needed"))
    assert llm.local_models() == ["gemma4:12b", "nemotron-3-nano:4b"] and llm.engine_name() == "llama.cpp"
    assert reviewer.pick("gemma4:12b", llm.local_models(), "auto") == "nemotron-3-nano:4b"
    assert cli._dropin_context() == hardware.detect().context
    engine.start()

    def crash():
        os.kill(engine._pid(), 9)
        os.wait()
    crash()
    assert not llamacpp.running() and llm.running() and llamacpp.running() and (home / "server.log.1").exists()
    crash()
    with pytest.raises(RuntimeError, match="HTTP 501"):  # the stub can't chat, but it was started again and asked
        llm.chat(llm.body("gemma4:12b", [{"role": "user", "content": "hi"}], 8192), 10)
    assert llamacpp.running()
    engine.stop()
    assert not llm.running()  # stopped on purpose: a run that waits doesn't start it behind the person's back
    engine.start()
    crash()
    monkeypatch.setattr(engine, "binary", lambda: None)
    with pytest.raises(RuntimeError, match="not found"):  # said at once, not after a three-minute wait
        llm.running()


def test_offline_uninstall_and_fresh_without_ollama(home, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(offline, "RULES_PATH", tmp_path / "none.nft")
    monkeypatch.setattr(offline, "was_enabled", lambda: True)
    engine.use("llamacpp")
    monkeypatch.delenv("MENTAT_ENGINE", raising=False)
    monkeypatch.setattr(offline, "_rule_on", lambda: pytest.fail("needs sudo"))
    monkeypatch.setattr(cli.ollama, "installed", lambda: False)
    monkeypatch.setattr(cli, "detect", lambda: cli.Machine("linux", None, None, 16))
    assert llamacpp.on() and offline.is_on()  # Ollama's rule was on: the choice moves along
    with pytest.raises(RuntimeError, match="offline"):
        engine.get("gemma4:12b")
    monkeypatch.setattr(offline, "was_enabled", lambda: False)
    assert "offline on" in engine.use("ollama") and offline.is_on()  # one flag for both engines
    engine.use("llamacpp")
    assert cli.main(["offline", "off"]) == 0 and not offline.is_on()
    assert cli.main(["offline", "on"]) == 0 and offline.is_on() and "downloads no models" in capsys.readouterr().out
    run = cli.Runner(dry_run=False)
    assert cli.fresh_reset(run, "nemotron-3-nano:4b") is True and llm.local_models() == ["gemma4:12b"]
    engine.start()
    assert cli.main(["uninstall", "--yes"]) == 0 and not llamacpp.running()
    assert not home.exists() and not llamacpp.CONFIG.exists()
    assert (tmp_path / "models" / "gemma4-12b").exists()  # only `--models` deletes those


def test_offline_mode_from_ollama_survives_the_move(monkeypatch, tmp_path):
    monkeypatch.setattr(offline, "FLAG", tmp_path / "offline")  # an older mentat set the firewall rule, not the flag
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")
    monkeypatch.setattr(offline, "was_enabled", lambda: True)
    assert offline.is_on()
    monkeypatch.setattr(offline, "was_enabled", lambda: False)
    assert not offline.is_on()
