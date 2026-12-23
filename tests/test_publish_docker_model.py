"""scripts/publish_docker_model.py: the image it builds is one mentat can install (nothing is pushed here)."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path

import pytest

from mentat import dockerhub

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "publish_docker_model.py"
FILES = {"Qwen-UD-Q3_K_XL.gguf": b"weights", "Qwen-UD-Q4_K_M.gguf": b"other", "mmproj-F16.gguf": b"vision"}
SHA = {n: hashlib.sha256(d).hexdigest() for n, d in FILES.items()}


@pytest.fixture
def publish(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("publish_docker_model", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sent = {}

    def req(url, method="GET", headers=None, data=None, timeout=0):
        if "/tree/" in url:
            return io.BytesIO(json.dumps([{"path": n, "size": len(d), "lfs": {"oid": SHA[n]}} for n, d in FILES.items()]).encode())
        if "/resolve/" in url:
            return io.BytesIO(FILES[url.rsplit("/", 1)[1]])
        if method == "HEAD":
            raise mod.urllib.error.HTTPError(url, 404, "no", {}, None)
        sent["manifest"] = json.loads(data)
        out = io.BytesIO()
        out.headers = {}
        return out

    monkeypatch.setattr(mod, "_req", req)
    monkeypatch.setattr(mod, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(mod, "login", lambda: ("me", "secret"))
    monkeypatch.setattr(mod, "token", lambda *a: "t")
    monkeypatch.setattr(mod, "push_blob", lambda repo, tok, data, digest, size: sent.setdefault("blobs", []).append(digest))
    (tmp_path / "doc").write_text("text")

    def run(*extra):
        mod.main(["--hf", "hf.co/unsloth/Qwen-GGUF:UD-Q3_K_XL", "--revision", "a" * 40, "--to", "me/qwen:q3-20261223",
                  "--license", str(tmp_path / "doc"), "--readme", str(tmp_path / "doc"),
                  "--expect-sha256", SHA["Qwen-UD-Q3_K_XL.gguf"], *extra])
        return sent
    return run


def names(manifest):
    return [layer["annotations"]["org.cncf.model.filepath"] for layer in dockerhub.gguf_layers(manifest)]


def test_the_vision_file_travels_with_the_model(publish):
    sent = publish("--vision", "mmproj-F16.gguf", "--expect-vision-sha256", SHA["mmproj-F16.gguf"])
    assert names(sent["manifest"]) == ["Qwen-UD-Q3_K_XL.gguf", "mmproj-F16.gguf"]
    assert {layer["digest"] for layer in sent["manifest"]["layers"]} <= set(sent["blobs"])


def test_without_vision_only_the_weights(publish):
    assert names(publish()["manifest"]) == ["Qwen-UD-Q3_K_XL.gguf"]


@pytest.mark.parametrize("sha", ["", "0" * 64])
def test_an_untested_vision_file_is_refused(publish, sha):
    with pytest.raises(SystemExit, match="is not the tested"):
        publish("--vision", "mmproj-F16.gguf", "--expect-vision-sha256", sha)
