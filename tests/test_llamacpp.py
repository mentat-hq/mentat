"""llama.cpp's server as the engine (docs/plans/llama-server.md)."""
import http.server
import json
import threading

import pytest

from mentat import llamacpp, ollama


@pytest.fixture
def engine(monkeypatch):
    """A llama-server stand-in: lists two models."""
    class Server(http.server.BaseHTTPRequestHandler):
        status = 200

        def log_message(self, *a):
            pass

        def _reply(self, body):
            self.send_response(self.status)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._reply(json.dumps({"data": [
                {"id": "gemma4-12b", "aliases": ["gemma4:12b"], "status": {"value": "loaded"}},
                {"id": "plain", "aliases": [], "status": {"value": "unloaded"}}]}).encode())

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("MENTAT_ENGINE", "llamacpp")
    monkeypatch.setenv("MENTAT_LLAMACPP_API", f"http://127.0.0.1:{srv.server_port}")
    yield Server
    srv.shutdown()
    srv.server_close()


def test_off_by_default_and_only_this_machine(monkeypatch, tmp_path):
    assert not llamacpp.on()
    conf = tmp_path / "engine"
    conf.write_text("llamacpp\n")
    monkeypatch.setattr(llamacpp, "CONFIG", conf)
    assert not llamacpp.on()  # MENTAT_ENGINE=ollama (conftest) wins over the file
    monkeypatch.delenv("MENTAT_ENGINE")
    assert llamacpp.on()
    conf.unlink()
    assert not llamacpp.on()
    for url in ("http://example.com:1", "http://127.0.0.1:1@example.com:80", "https://127.0.0.1:1", "http://127.0.0.1:x"):
        monkeypatch.setenv("MENTAT_LLAMACPP_API", url)
        assert llamacpp.api() == llamacpp.API


def test_model_names_and_loaded(engine):
    assert [m["name"] for m in llamacpp.models()] == ["gemma4:12b", "plain"]
    assert [m["loaded"] for m in llamacpp.models()] == [True, False]
    assert ollama.running()
