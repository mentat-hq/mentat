import importlib.util
import sys
from pathlib import Path

REMOTE = Path(__file__).resolve().parent.parent / "bench" / "remote"


def load():
    sys.path.insert(0, str(REMOTE))
    spec = importlib.util.spec_from_file_location("vast_image_under_test", REMOTE / "vast.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_env_override_wins(monkeypatch):
    vast = load()
    monkeypatch.setenv("MENTAT_BENCH_IMAGE", "x/y:z")
    assert vast.default_image() == "x/y:z"


def test_falls_back_to_ubuntu_when_hub_is_unreachable(monkeypatch):
    vast = load()
    monkeypatch.delenv("MENTAT_BENCH_IMAGE", raising=False)

    def boom(*a, **k):
        raise OSError("offline")
    monkeypatch.setattr("urllib.request.urlopen", boom)
    assert vast.default_image() == vast.BASE_IMAGE


def test_dockerfile_has_no_models_and_warms_bases():
    text = (REMOTE / "Dockerfile").read_text()
    assert "ollama pull" not in text and "ollama run" not in text
    assert "warm-" in text and "ollama.com/install.sh" in text
