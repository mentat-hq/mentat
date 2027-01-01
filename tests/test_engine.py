"""Starting and stopping llama.cpp's server (docs/plans/llama-server.md)."""
import argparse
import hashlib
import http.client
import io
import json
import os
import signal
import socket
import stat
import subprocess
import sys

import pytest

from mentat import cli, dockerhub, engine, gpuqueue, hardware, llamacpp, llm, offline, sources, undostore
from fake_llama import Handler, serve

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
                 "qwen3.5-4b/n.gguf", "qwen3.5-9b/mmproj-only.gguf"):
        f = tmp_path / "models" / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.touch()
    yield d
    engine.stop()


def test_start_is_private_and_stop_ends_it(home, monkeypatch):
    monkeypatch.setenv("LLAMA_ARG_HOST", "0.0.0.0")
    monkeypatch.setenv("LLAMA_ARG_TOOLS", "all")
    assert "gemma4:12b, qwen3.5:4b" in engine.start()
    args, env = json.loads((home / "seen.json").read_text())
    assert env == ["LLAMA_API_KEY"] and args[args.index("--host") + 1] == "127.0.0.1"
    assert {"--offline", "--no-ui", "--api-key-file", "--no-context-shift"} <= set(args) and args[args.index("--models-max") + 1] == "2" and args[args.index("--cors-origins") + 1] == "localhost"
    assert not {"--tools", "--agent", "--props", "--media-path", "--api-key"} & set(args)
    key = (home / "key").read_text().strip()
    if sys.platform.startswith("linux"):
        assert engine.without_key() == ""  # it has the key, not only a variable of that name
    assert len(key) > 30 and key not in " ".join(args) and llamacpp.headers()["Authorization"] == f"Bearer {key}"
    assert all(stat.S_IMODE((home / f).stat().st_mode) == 0o600 for f in ("key", "models.ini", "server.log"))
    assert "already runs" in engine.start() and "  gemma4:12b  (loaded)" in engine.status()
    assert "\nllama.cpp: running on http" in engine.status()  # the page reads both lines (webengine.py)
    assert engine.stop() == "llama.cpp stopped" and not llamacpp.running()
    assert engine.stop() == "llama.cpp is not running"


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="reads /proc")
@pytest.mark.parametrize("answer, passed_on", [(401, True), (200, True), (503, True), (401, False)])
def test_doctor_sees_a_model_that_answers_without_the_key(home, monkeypatch, capsys, answer, passed_on):
    model = home / "model.py"
    model.parent.mkdir(exist_ok=True)
    model.write_text(f"""import http.server, sys
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response({answer}); self.end_headers()
s = http.server.HTTPServer(("127.0.0.1", int(sys.argv[2])), H)
print("up", flush=True)
s.serve_forever()""")
    (home / "key").write_text("made-up\n")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    router = subprocess.Popen(["sh", "-c", '"$0" "$1" --port "$2"; true', sys.executable, str(model), str(port)],
                              stdout=subprocess.PIPE, text=True, start_new_session=True,
                              env={**os.environ, **({"LLAMA_API_KEY": "made-up"} if passed_on else {})})
    try:
        assert router.stdout.readline() == "up\n"
        with monkeypatch.context() as m:
            m.setattr(engine, "_pid", lambda: router.pid)
            m.setattr(engine, "start", lambda: "runs")
            m.setattr(cli.enginebuild, "missing_libraries", lambda: "")
            fine = answer == 401 and passed_on
            assert engine.without_key() == ("" if fine else f"the model on port {port}" if passed_on else "the next model it loads")
            assert cli._doctor_engine(argparse.Namespace(speed=False)) == (0 if fine else 1)
        assert ("answers without mentat's key" in capsys.readouterr().out) != fine
    finally:
        os.killpg(router.pid, signal.SIGKILL)
        router.communicate()


def test_preset_pins_memory_and_names(home):
    text = engine.preset(["gemma4:12b", "qwen3.5:4b"], hardware.pick(12))
    gemma, qwen = text.split("[gemma4-12b]")[1].split("[qwen3.5-4b]")
    for line in ("parallel = 1", "fit = off", "cache-ram = 2048", "ctx-checkpoints = 8", "n-gpu-layers = 999"):
        assert line in text.split("[gemma4-12b]")[0]
    assert "alias = gemma4:12b\n" in gemma and "ctx-size = 32768" in gemma and "spec-type = draft-mtp" in gemma
    assert "image-min-tokens = 512" in gemma and "image-max-tokens = 512" in gemma and "image" not in qwen
    assert "mmproj = " in gemma and "ctx-size = 32768" in qwen and "draft" not in qwen
    cpu = engine.preset([], hardware.pick(None))
    assert "n-gpu-layers = 0" in cpu and "n-gpu-layers-draft = 0" in cpu and "ctx-size = 16384" in cpu


def test_qwen_27b_reads_pictures_on_the_processor(home, tmp_path):
    """On a 16 GB GPU its vision part does not fit beside it: the server crashed on the first picture."""
    folder = tmp_path / "models" / "qwen3.8-27b-q3"
    folder.mkdir()
    for name in ("Qwen3.8-27B-UD-Q3_K_XL.gguf", "mmproj-F16.gguf"):
        (folder / name).touch()
    qwen = engine.preset(["qwen3.8:27b-q3"], hardware.pick(16)).split("[qwen3.8-27b-q3]")[1]
    assert "mmproj = " in qwen and "\nmmproj-offload = false\n" in qwen and "image-max-tokens = 512" in qwen
    assert "spec-type = ngram-mod,draft-mtp" in qwen and "model-draft" not in qwen  # its drafter is in the weights
    assert "spec-draft-n-max = 6" in qwen
    assert "mmproj-offload" not in engine.preset(["gemma4:12b"], hardware.pick(16))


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


def test_a_start_that_takes_too_long_says_so(home):
    server = home / "llama.cpp" / "b1" / "llama-server"
    server.write_text("#!/bin/sh\nexit 7\n")
    with pytest.raises(RuntimeError, match="didn't start: exit code 7$"):
        engine.start()
    server.write_text("#!/bin/sh\nexec sleep 60\n")
    with pytest.raises(RuntimeError, match=r"didn't start within 0\.2 seconds: it said nothing$"):
        engine.start(wait=0.2)
    server.write_text("#!/bin/sh\necho loading the model\nexec sleep 60\n")
    with pytest.raises(RuntimeError, match="didn't start within 1 seconds .its log: .*server.log.: loading the model$"):
        engine.start(wait=1)


def test_never_replaces_a_server_it_cant_reach_or_trusts_a_stranger(home, monkeypatch):
    engine.start()
    key = (home / "key").read_text()
    with monkeypatch.context() as m:
        m.setattr(llamacpp, "running", lambda: False)  # alive, but not answering
        with pytest.raises(RuntimeError, match="not answering"):
            engine.start()
    assert (home / "key").read_text() == key


@pytest.mark.parametrize("late", [False, True])
def test_two_mentats_on_one_computer_each_get_a_port(home, tmp_path, monkeypatch, late):
    """Two distros in WSL share one network, and so do two accounts. The second one said "another program answers"."""
    first = int(llamacpp.api().rsplit(":", 1)[1])
    monkeypatch.delenv("MENTAT_LLAMACPP_API")
    monkeypatch.setattr(llamacpp, "API", f"http://127.0.0.1:{first}")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        monkeypatch.setattr(engine, "PORTS", (first, s.getsockname()[1]))
    engine.start()
    theirs, key = engine._pid(), (home / "key").read_text()
    other = tmp_path / "other"
    other.mkdir()
    (home / "llama.cpp").rename(other / "llama.cpp")
    with monkeypatch.context() as m:
        m.setattr(engine, "DIR", other)
        m.setattr(llamacpp, "KEY_FILE", other / "key")
        m.setattr(engine, "_free", lambda port, real=engine._free, seen=[]: late and not seen and not seen.append(1) or real(port))
        assert not llm.running()  # an answer from the other one's server doesn't count
        assert f":{engine.PORTS[1]}: " in engine.start() and (other / "key").read_text() != key
        assert llm.running() and "already runs" in engine.start() and engine._pid() != theirs
        assert engine.stop() == "llama.cpp stopped"
        m.setattr(engine, "_free", lambda port: False)
        with pytest.raises(RuntimeError, match="every port"):
            engine.start()
    assert engine._pid() == theirs and llamacpp.running() and llamacpp.api().endswith(f":{first}")
    (home / "port").unlink()  # an engine from before mentat wrote it down
    assert "already runs" in engine.start() and engine.ours()


def test_a_stranger_on_the_port_gets_no_chat_and_no_key(home, monkeypatch):
    """mentat talks only to its own engine."""
    got = []

    class Stranger(Handler):
        def do_GET(self):  # noqa: N802
            got.append((self.path, self.headers["Authorization"]))
            super().do_GET()

        def do_POST(self):  # noqa: N802
            got.append((self.path, self.headers["Authorization"]))
            self.send_error(500)

    srv = serve(monkeypatch, Stranger)
    monkeypatch.delenv("MENTAT_LLAMACPP_API")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        monkeypatch.setattr(engine, "PORTS", (s.getsockname()[1],))
    home.mkdir(exist_ok=True)
    for name, text in (("port", srv.server_port), ("key", "secret"), ("pid", 2**22 + 1)):
        (home / name).write_text(f"{text}\n")
    try:
        assert llamacpp.running() and not engine.up() and "not running" in engine.status()
        assert "Authorization" not in llamacpp.headers() and not any(m["loaded"] for m in engine.models())
        monkeypatch.setenv("HOME", str(home))
        (home / ".local/share/mentat").mkdir(parents=True)
        (home / ".local/share/mentat/engine").symlink_to(home)
        assert not gpuqueue.engine()["up"]
        with pytest.raises(RuntimeError, match="HTTP 501"):  # mentat's own, started again on another port
            llm.chat(llm.body("gemma4:12b", [{"role": "user", "content": "hi"}], 8192), 10)
        assert {path for path, _ in got} == {"/health"} and not any(key for _, key in got)
        waited = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=10)  # opened before the engine moved
        with pytest.raises(RuntimeError, match="HTTP 501"):
            list(llm._send(waited, "/v1/chat/completions", b"{}", []))
        assert {path for path, _ in got} == {"/health"}
        assert engine.up() and gpuqueue._llamacpp("/models")["data"]
    finally:
        srv.shutdown()


def test_stop_leaves_a_reused_pid_alone(home):
    (home / "pid").write_text(str(os.getpid()))
    assert engine.stop() == "llama.cpp is not running"


def test_cli_and_an_old_choice_of_ollama(home, monkeypatch, capsys):
    assert cli.main(["engine"]) == 0 and "not running" in capsys.readouterr().out
    assert cli.main(["engine", "stop", "ollama"]) == 2
    llamacpp.CONFIG.write_text("ollama\n")  # a machine that once went back to Ollama
    engine.start()
    assert not llamacpp.CONFIG.exists()


def test_models_are_listed_unloaded_and_removed(home, monkeypatch, capsys):
    folder = home.parent / "models" / "gemma4-12b"
    (folder / "notes.txt").write_text("mine")
    gone = []
    monkeypatch.setattr(llamacpp, "models", lambda timeout=3: [{"name": "gemma4:12b", "loaded": not gone}])
    monkeypatch.setattr(llamacpp, "unload", gone.append)
    assert cli.main(["engine", "models", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == [{"name": "gemma4:12b", "bytes": 0, "loaded": True, "files": {}},
                                                   {"name": "qwen3.5:4b", "bytes": 0, "loaded": False, "files": {}}]
    assert engine.unload("qwen3.5:4b").endswith("not loaded") and gone == []
    assert cli.main(["engine", "remove", "gemma4:12b"]) == 0 and gone == ["gemma4:12b"]
    assert [f.name for f in folder.iterdir()] == ["notes.txt"]  # only the model's files, never someone else's
    for args in (["remove"], ["remove", "../engine"], ["stop", "gemma4:12b"]):
        assert cli.main(["engine", *args]) in (1, 2), args
    assert (home / "llama.cpp").is_dir()


def test_files_of_a_dropped_model_can_only_be_deleted(home, monkeypatch, capsys):
    folder = home.parent / "models" / "ornith-9b"
    folder.mkdir()
    (folder / "w.gguf").write_bytes(b"x")
    (folder / "sha256.json").write_text('{"w.gguf": "1"}')
    assert "ornith:9b" not in llm.local_models() and [m["name"] for m in engine.unused()] == ["ornith:9b"]
    monkeypatch.setattr(cli.settings, "save", lambda changes: pytest.fail("mentat can't run it"))
    assert cli.main(["use", "ornith:9b"]) == 1 and "no longer has ornith:9b" in capsys.readouterr().out
    assert cli.main(["models"]) == 0 and "No longer used" in (said := capsys.readouterr().out) and "ornith:9b  0.0 GB" in said
    assert cli.main(["engine", "remove", "ornith:9b"]) == 0 and not folder.exists() and engine.unused() == []


def test_a_model_that_answers_stays_on_the_gpu(home, monkeypatch, capsys):
    """Another window's reply: the server says which of its slots work."""
    asked, gone, answer = [], [], []

    class Server(Handler):
        def do_GET(self):  # noqa: N802
            if not self.path.startswith("/slots"):
                return super().do_GET()
            asked.append(self.path)
            self.json(*answer)
    srv = serve(monkeypatch, Server)
    monkeypatch.setattr(engine, "models", lambda: [{"name": "gemma4:12b", "loaded": True}])
    monkeypatch.setattr(llamacpp, "unload", gone.append)
    try:
        answer[:] = [[{"id": 0, "is_processing": True}]]
        assert cli.main(["engine", "unload"]) == 1 and gone == []
        assert "in use" in capsys.readouterr().out and asked == ["/slots?model=gemma4%3A12b&autoload=false"]
        assert cli.main(["engine", "unload", "--force"]) == 0 and gone == ["gemma4:12b"]
        answer[:] = [[{"id": 0, "is_processing": False}]]
        assert cli.main(["engine", "unload"]) == 0 and len(gone) == 2
        answer[:] = [{"error": {"message": "no slots"}}, 501]  # a server that can't say
        assert cli.main(["engine", "unload"]) == 0 and len(gone) == 3
        assert cli.main(["engine", "stop", "--force"]) == 2
    finally:
        srv.shutdown()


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
    with pytest.raises(RuntimeError, match="not the copy"):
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
    monkeypatch.delenv("MENTAT_SETTINGS")
    got = []
    monkeypatch.setattr(engine, "get", lambda m: got.append(m) or f"{m}: downloaded")
    assert cli.main(["models", "ensure"]) == 0 and got == ["gemma4:12b", "qwen3.5:9b"]  # gemma was never checked
    folder = home.parent / "models" / "gemma4-12b"
    (folder / "sha256.json").write_text(json.dumps({f.name: "x" for f in folder.glob("*.gguf")}))
    got.clear()
    assert cli.main(["models", "ensure"]) == 0 and got == ["qwen3.5:9b"]  # gemma is on disk, though no server runs
    assert cli.main(["use", "gemma4:12b"]) == 0 and cli.settings.load()["model"] == "gemma4:12b"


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
    assert "removed" in engine.remove("qwen3.5:4b")
    assert "/models?reload=1" in (home / "paths").read_text() and "qwen3.5" not in (home / "models.ini").read_text()
    (home / "deaf").touch()
    assert "engine stop" in engine.refresh()


def test_doctor_checks_llamacpp(home, monkeypatch, capsys):
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")
    monkeypatch.setattr(cli.ollama, "installed", lambda: pytest.fail("Ollama isn't needed"))
    monkeypatch.setattr(engine, "check", lambda m: {"tok_s": 69.0, "tools": True})
    args = cli.build_parser().parse_args(["doctor", "--speed"])
    assert cli._doctor_engine(args) == 0
    out = capsys.readouterr().out
    assert "llama.cpp started" in out and "69.0 tokens/sec" in out and "calls tools correctly" in out
    monkeypatch.setattr(engine, "binary", lambda: None)
    assert cli._doctor_engine(args) == 1 and "mentat setup" in capsys.readouterr().out


def test_setup_on_llamacpp_never_touches_ollama(home, monkeypatch, capsys):
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")
    for name in ("api", "installed"):
        monkeypatch.setattr(cli.ollama, name, lambda *a, **k: pytest.fail("Ollama isn't needed"))
    assert cli.main(["setup", "--dry-run", "--tier", "medium"]) == 0
    assert "[1/5] llama.cpp" in capsys.readouterr().out


def test_callers_find_models_and_restart_a_dead_server(home, monkeypatch):
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")
    for name in ("api", "installed"):
        monkeypatch.setattr(cli.ollama, name, lambda *a: pytest.fail("Ollama isn't needed"))
    assert llm.local_models() == ["gemma4:12b", "qwen3.5:4b"] and llm.engine_name() == "llama.cpp"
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
    monkeypatch.setattr(cli.ollama, "installed", lambda: False)
    monkeypatch.setattr(cli, "detect", lambda: cli.Machine("linux", None, None, 16))
    assert offline.is_on()  # Ollama's rule was on: it still counts
    with pytest.raises(RuntimeError, match="offline"):
        engine.get("gemma4:12b")
    monkeypatch.setattr(offline, "was_enabled", lambda: False)
    monkeypatch.setattr(offline, "remove_rule", lambda r: pytest.fail("no old rule, so nothing needs sudo"))
    assert cli.main(["offline", "on"]) == 0 and offline.is_on()
    assert cli.main(["offline", "off"]) == 0 and not offline.is_on()
    assert cli.main(["offline", "on"]) == 0 and offline.is_on() and "downloads no models" in capsys.readouterr().out
    run = cli.Runner(dry_run=False)
    assert cli.fresh_reset(run, "qwen3.5:4b") is True and llm.local_models() == ["gemma4:12b"]
    engine.start()
    assert cli.main(["uninstall", "--yes"]) == 0 and not llamacpp.running()
    assert not home.exists() and not llamacpp.CONFIG.exists()
    assert (tmp_path / "models" / "gemma4-12b").exists()  # only `--models` deletes those


def test_uninstall_takes_the_program_and_asks_before_what_is_yours(home, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli.ollama, "installed", lambda: False)
    monkeypatch.setattr(offline, "turn_off", lambda r, keep: None)
    share, tool, asked = home.parent, tmp_path / "tools" / "mentat", []
    (share / "sessions").mkdir(parents=True, exist_ok=True)
    (share / "sessions" / "a.json").write_text("{}")
    mine = tmp_path / "settings"
    mine.mkdir(), (mine / "rules.md").write_text("mine")
    monkeypatch.setattr(cli.settings, "folder", lambda: mine)
    tool.mkdir(parents=True)
    (tool / "uv-receipt.toml").write_text("")
    monkeypatch.setattr(cli.sys, "prefix", str(tool))
    ran, real = [], subprocess.run
    monkeypatch.setattr(cli.subprocess, "run", lambda cmd, **kw: ran.append(cmd[1:]) or subprocess.CompletedProcess(cmd, 0, "", "")
                        if cmd[1:3] == ["tool", "uninstall"] else real(cmd, **kw))
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda q: asked.append(q) or ("y" if len(asked) == 1 else ""))
    assert cli.main(["uninstall"]) == 0 and ran == [["tool", "uninstall", "mentat"]]
    assert len(asked) == 4 and (mine / "rules.md").exists() and (share / "sessions" / "a.json").exists() and (tmp_path / "models" / "gemma4-12b").exists()
    assert "your settings and rules" in (said := capsys.readouterr().out) and "your chats" in said
    assert cli.main(["uninstall", "--yes", "--chats", "--models"]) == 0 and mine.exists()  # a second time does no harm
    assert cli.main(["uninstall", "--yes", "--settings"]) == 0 and not mine.exists() and "your settings" not in capsys.readouterr().out.split("Done.")[-1]
    assert not (share / "sessions").exists() and not (tmp_path / "models" / "gemma4-12b").exists()


@pytest.mark.parametrize("on, words, after", [("flag", [], True), ("rule", [], True), ("", [], False), ("flag", ["--settings"], False), ("rule", ["--settings"], False)])
def test_uninstall_keeps_offline_mode_with_the_settings(home, monkeypatch, tmp_path, on, words, after):
    monkeypatch.setattr(cli.ollama, "installed", lambda: False)
    monkeypatch.setattr(cli, "detect", lambda: cli.Machine("linux", None, None, 16))
    monkeypatch.setattr(cli.settings, "folder", lambda: tmp_path / "settings")
    rule = [on == "rule"]  # Ollama's old firewall rule goes in every case
    monkeypatch.setattr(offline, "RULES_PATH", tmp_path / "none.nft")
    monkeypatch.setattr(offline, "was_enabled", lambda: rule[0])
    monkeypatch.setattr(offline, "remove_rule", lambda r: rule.__setitem__(0, False))
    if on == "flag":
        assert cli.main(["offline", "on"]) == 0
    assert cli.main(["uninstall", "--yes", "--dry-run", *words]) == 0 and offline.FLAG.exists() is (on == "flag")
    rule[0] = on == "rule"
    assert cli.main(["uninstall", "--yes", *words]) == 0
    assert offline.is_on() is after and rule == [False]


def test_offline_mode_from_ollama_survives_the_move(monkeypatch, tmp_path):
    monkeypatch.setattr(offline, "FLAG", tmp_path / "offline")  # an older mentat set the firewall rule, not the flag
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")
    monkeypatch.setattr(offline, "was_enabled", lambda: True)
    assert offline.is_on()
    monkeypatch.setattr(offline, "was_enabled", lambda: False)
    assert not offline.is_on()


@pytest.mark.parametrize("sudo_works", [True, False])
def test_offline_off_takes_the_old_ollama_rule_away(monkeypatch, tmp_path, capsys, sudo_works):
    rule, unit = tmp_path / "offline.nft", tmp_path / "mentat-offline.service"
    rule.write_text("")
    unit.write_text("")
    monkeypatch.setattr(offline, "RULES_PATH", rule)
    monkeypatch.setattr(offline, "UNIT_PATH", unit)
    monkeypatch.setattr(offline, "was_enabled", unit.exists)
    monkeypatch.setattr(cli, "detect", lambda: cli.Machine("linux", None, None, 16))

    def run(self, cmd, **kw):
        if sudo_works and "rm" in cmd:
            for path in cmd[cmd.index("-f") + 1:]:
                os.unlink(path)
    monkeypatch.setattr(cli.Runner, "run", run)
    assert cli.main(["offline", "off"]) == (0 if sudo_works else 1)
    assert offline.is_on() is not sudo_works and ("still on" in capsys.readouterr().out) is not sudo_works


def test_uninstall_takes_mentats_ollama_settings_along(home, monkeypatch, tmp_path, capsys):
    dropin, gone = tmp_path / "mentat.conf", []
    dropin.write_text("")
    monkeypatch.setattr(cli.ollama, "DROPIN", dropin)
    monkeypatch.setattr(cli.ollama, "installed", lambda: True)
    monkeypatch.setattr(cli.ollama, "remove_config", lambda r: gone.append(1))
    monkeypatch.setattr(offline, "turn_off", lambda r, keep: None)
    assert cli.main(["uninstall", "--yes"]) == 0 and gone == [1]
    assert "run `mentat uninstall --ollama` first" in capsys.readouterr().out


def test_uninstall_goes_on_after_a_part_that_fails(home, monkeypatch, tmp_path, capsys):
    """An answer that runs, a wrong sudo password or a file of someone else's must not leave half of mentat behind."""
    dropin, mine, chats = tmp_path / "mentat.conf", tmp_path / "settings", home.parent / "sessions"
    dropin.write_text("")
    mine.mkdir()
    chats.mkdir()
    monkeypatch.setattr(cli.ollama, "DROPIN", dropin)
    monkeypatch.setattr(cli.ollama, "installed", lambda: False)
    monkeypatch.setattr(cli.ollama, "sudo_prefix", lambda: ["false"])
    monkeypatch.setattr(cli.settings, "folder", lambda: mine)
    monkeypatch.setattr(offline, "turn_off", lambda r, keep: None)
    monkeypatch.setattr(llamacpp, "busy", lambda name: True)
    engine.start()
    assert cli.main(["uninstall", "--yes", "--models", "--chats", "--settings"]) == 1
    said = capsys.readouterr().out
    assert not engine.files("gemma4:12b") and not llamacpp.running() and not chats.exists() and not mine.exists() and not home.exists()
    assert f"sudo rm -f {dropin}" in said and "Done." not in said
    dropin.unlink()
    chats.mkdir()
    with monkeypatch.context() as m:
        m.setattr(cli.shutil, "rmtree", lambda *a, **k: (_ for _ in ()).throw(PermissionError("not yours")))
        assert cli.main(["uninstall", "--yes", "--chats"]) == 1
    assert "not yours" in (said := capsys.readouterr().out) and f"your chats ({home.parent})" in said
    assert cli.main(["uninstall", "--yes", "--chats"]) == 0 and "Done." in capsys.readouterr().out


def test_uninstall_keeps_a_model_that_a_server_of_theirs_answers_with(home, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli.ollama, "installed", lambda: False)
    monkeypatch.setattr(offline, "turn_off", lambda r, keep: None)
    monkeypatch.setattr(engine, "ours", lambda: True)
    monkeypatch.setattr(llamacpp, "models", lambda *a, **k: [{"name": n, "loaded": True} for n in ("gemma4:12b", "their-own")])
    monkeypatch.setattr(llamacpp, "busy", lambda name: True)
    assert cli.main(["uninstall", "--yes", "--models"]) == 1
    said = capsys.readouterr().out
    assert "gemma4:12b" in said and "their-own" not in said and f"the models ({engine.MODELS})" in said
    assert engine.files("gemma4:12b") and not engine.files("qwen3.5:4b")


@pytest.mark.parametrize("uv", ["/bin/false", "/gone/uv"])
def test_uninstall_says_when_the_command_itself_stays(home, monkeypatch, tmp_path, capsys, uv):
    monkeypatch.setattr(cli.ollama, "installed", lambda: False)
    monkeypatch.setattr(offline, "turn_off", lambda r, keep: None)
    monkeypatch.setattr(cli.release, "uv", lambda: uv)
    tool = tmp_path / "tools" / "mentat"
    tool.mkdir(parents=True)
    (tool / "uv-receipt.toml").write_text("")
    monkeypatch.setattr(cli.sys, "prefix", str(tool))
    assert cli.main(["uninstall", "--yes"]) == 1
    assert "uv tool uninstall mentat" in (said := capsys.readouterr().out) and "Done." not in said


def test_uninstall_takes_undo_copies_with_the_chats(home, monkeypatch, capsys):
    monkeypatch.setattr(cli.ollama, "installed", lambda: False)
    monkeypatch.setattr(offline, "turn_off", lambda r, keep: None)
    undo = home.parent / undostore.folder().name
    undo.mkdir()
    (undo / "a.db").write_text("")
    assert cli.main(["uninstall", "--yes"]) == 0 and (undo / "a.db").exists()
    assert "Still here:" in (said := capsys.readouterr().out) and f"your chats ({home.parent})" in said.split("Still here:")[-1]
    assert cli.main(["uninstall", "--yes", "--dry-run", "--chats"]) == 0 and (undo / "a.db").exists()
    assert "your chats" not in capsys.readouterr().out.split("Done.")[-1]
    assert cli.main(["uninstall", "--yes", "--chats"]) == 0 and not undo.exists()
    assert "your chats" not in capsys.readouterr().out.split("Done.")[-1]


def test_doctor_names_a_model_that_is_only_half_there(home, monkeypatch, capsys):
    args = cli.build_parser().parse_args(["doctor"])
    folder = home.parent / "models" / "gemma4-12b"
    (folder / "sha256.json").write_text(json.dumps({f.name: "x" for f in folder.glob("*.gguf")}))
    assert cli._doctor_engine(args) == 0
    said = capsys.readouterr().out
    assert "mentat engine get qwen3.5:4b" in said and "engine get gemma4:12b" not in said
    (folder / "mmproj-F16.gguf").unlink()
    cli._doctor_engine(args)
    assert "mentat engine get gemma4:12b" in capsys.readouterr().out


def test_a_named_port_that_another_account_listens_on_gets_no_chat(home, monkeypatch):
    srv = serve(monkeypatch, Handler)
    try:
        assert engine.ours() and "Authorization" in llamacpp.headers()
        with monkeypatch.context() as m:   # as if the listener were someone else's
            m.setattr(engine.os, "getuid", lambda: 54321)
            m.setattr(engine, "_ROOT", 54322, raising=False)
            assert not engine.ours() and "Authorization" not in llamacpp.headers()
            with pytest.raises(RuntimeError, match="another account"):
                engine.start()
    finally:
        srv.shutdown()
        srv.server_close()
    monkeypatch.setenv("MENTAT_LLAMACPP_API", "http://example.com:80")   # not this computer: mentat's own port counts, with its check
    assert not engine.ours()
