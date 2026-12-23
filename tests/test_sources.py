"""The model list, its Docker Hub copies and the default models (sources.py, dockerhub.py)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mentat import cli, dockerhub, models, reviewer, sources
from mentat.system import Runner

TOKEN = dockerhub.token  # conftest replaces it: no test downloads


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "CONFIG", tmp_path / "sources.json")
    monkeypatch.delenv("MENTAT_MODEL_SOURCES", raising=False)


def test_sources_can_be_turned_off(monkeypatch):
    assert sources.set_enabled("hf", False) == ["docker", "ollama"]
    assert json.loads(sources.CONFIG.read_text()) == {"off": ["hf"]}
    sources.set_enabled("docker", False)
    with pytest.raises(ValueError):
        sources.set_enabled("ollama", False)  # one must stay on
    assert sources.set_enabled("docker", True) == ["docker", "ollama"]


# ---------- default models install without asking (#437) ----------

def _machine(monkeypatch, tmp_path, vram):
    from mentat.system import Machine
    monkeypatch.setattr(cli, "detect", lambda: Machine("linux", "GPU", vram, 32))
    monkeypatch.delenv("MENTAT_MODEL_ENSURE", raising=False)
    monkeypatch.setattr(cli.offline, "is_on", lambda: False)
    monkeypatch.setattr(cli.engine, "binary", lambda: "llama-server")
    monkeypatch.setattr(cli.engine, "complete", lambda m: True)  # weights, vision file and drafter
    monkeypatch.setattr(Path, "home", lambda: tmp_path)  # the install lock
    monkeypatch.setattr(cli.vscode, "user_settings_path", lambda os_name: tmp_path / "none.json")


def test_default_models_follow_the_tier_and_the_panel_settings(monkeypatch, tmp_path):
    _machine(monkeypatch, tmp_path, 16)
    assert cli.default_models() == ["qwen3.8:27b-q3", reviewer.PREFERRED[0]]
    assert cli.default_models(model="qwen3.8:27b-q3")[0] == "qwen3.8:27b-q3"
    assert cli.models_in_use(model="qwen3.5:9b")[0] == "qwen3.5:9b"
    assert cli.default_models(reviewer_setting="off") == ["qwen3.8:27b-q3"]
    assert cli.default_models(reviewer_setting="qwen3.8:27b-q3") == ["qwen3.8:27b-q3"]
    _machine(monkeypatch, tmp_path, 8)
    assert cli.default_models() == ["qwen3:8b"]  # no reviewer under 12 GB, as in setup


def test_only_mentats_own_defaults_install_without_asking(monkeypatch, tmp_path):
    _machine(monkeypatch, tmp_path, 16)
    # a huge model or a typo in Settings never downloads silently: it goes through `mentat use` (asks)
    assert cli.default_models(model="llama3.1:405b", reviewer_setting="off") == []
    assert cli.default_models(model="qwen3.8:27b-q3", reviewer_setting="qwen3:4bb") == ["qwen3.8:27b-q3"]
    # another tier's model is not this machine's default: a 30B model on a small machine asks first
    _machine(monkeypatch, tmp_path, 8)
    big = cli.TIERS["large"].model
    assert cli.default_models(model=big, reviewer_setting="off") == []
    assert cli.default_models(model=cli.VISION["small"][0], reviewer_setting="off") == [cli.VISION["small"][0]]


def test_a_missing_model_that_is_not_a_default_is_asked_about_not_downloaded(monkeypatch, tmp_path, capsys):
    _machine(monkeypatch, tmp_path, 16)
    monkeypatch.setattr(cli.llm, "local_models", lambda: [])
    monkeypatch.setattr(cli, "download_model", lambda *a, **k: pytest.fail("never without a yes"))
    assert cli.main(["models", "ensure", "--json", "--model", "llama3.1:405b", "--reviewer", "off"]) == 0
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1]) == {"missing": [], "ask": ["llama3.1:405b"]}
    assert cli.ensure_defaults(Runner(), model="llama3.1:405b", reviewer_setting="off") == 0
    assert "mentat use llama3.1:405b" in capsys.readouterr().out


def test_terminal_update_follows_the_panel_settings(monkeypatch, tmp_path):
    _machine(monkeypatch, tmp_path, 16)
    path = tmp_path / "settings.json"
    path.write_text('{\n  // comment\n  "mentat.model": "qwen3.5:9b",\n  "mentat.reviewer": "off",\n}\n')
    monkeypatch.setattr(cli.vscode, "user_settings_path", lambda os_name: path)
    assert cli.models_in_use() == ["qwen3.5:9b"]  # the reviewer is off in the panel, so none
    _machine(monkeypatch, tmp_path, 8)
    monkeypatch.setattr(cli.vscode, "user_settings_path", lambda os_name: path)
    assert cli.default_models() == ["qwen3.5:9b"]  # the small tier's vision model is a default there


def test_ensure_is_local_when_everything_is_present(monkeypatch, tmp_path):
    _machine(monkeypatch, tmp_path, 16)
    monkeypatch.setattr(cli.llm, "local_models", lambda: ["qwen3.8:27b-q3", reviewer.PREFERRED[0], "x:1"])
    monkeypatch.setattr(cli, "download_model", lambda *a, **k: pytest.fail("nothing to download"))
    assert cli.ensure_defaults(Runner()) == 0


def test_ensure_installs_only_missing_defaults_without_asking(monkeypatch, tmp_path, capsys):
    _machine(monkeypatch, tmp_path, 16)
    monkeypatch.setattr(cli.llm, "local_models", lambda: ["qwen3.8:27b-q3"])
    got = []
    monkeypatch.setattr(cli, "download_model", lambda r, m, source="auto": got.append(m) or m)
    assert cli.main(["models", "ensure", "--check", "--json"]) == 0
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1]) == {"missing": [reviewer.PREFERRED[0]], "ask": []}
    assert got == []
    assert cli.main(["models", "ensure", "--reviewer", "auto"]) == 0
    assert got == [reviewer.PREFERRED[0]]
    monkeypatch.setattr(cli, "download_model", lambda *a, **k: None)
    assert cli.main(["models", "ensure"]) == 1


def test_fresh_machine_update_installs_the_missing_default_reviewer(monkeypatch, tmp_path):
    """The person's second machine (Dec 19): 16 GB GPU, setup left gemma4:12b + qwen3.5:9b, no reviewer.
    `mentat update` (the re-exec'd new CLI runs `update --ext-only`) installs nemotron without asking."""
    _machine(monkeypatch, tmp_path, 16)
    path = tmp_path / "settings.json"
    path.write_text('{"mentat.model": "gemma4:12b"}')
    monkeypatch.setattr(cli.vscode, "user_settings_path", lambda os_name: path)
    monkeypatch.setattr(cli.llm, "local_models", lambda: ["gemma4:12b", "qwen3.5:9b"])
    vsix = tmp_path / "m.vsix"
    vsix.write_text("x")
    monkeypatch.setattr(cli.vscode, "bundled_vsix", lambda: vsix)
    got = []
    monkeypatch.setattr(cli, "download_model", lambda r, m, source="auto": got.append(m) or m)
    for code in (None, "/usr/bin/code"):  # with VS Code, and a terminal-only machine
        got.clear()
        monkeypatch.setattr(cli.vscode, "find_code", lambda os_name, c=code: c)
        monkeypatch.setattr(cli.vscode, "install_extension", lambda *a, **k: None)
        monkeypatch.setattr(cli.vscode, "merge_json_file", lambda *a, **k: None)
        assert cli.main(["update", "--ext-only"]) == 0
        assert got == ["nemotron-3-nano:4b"]


def test_ensure_never_downloads_in_sandboxes_or_offline(monkeypatch, tmp_path):
    _machine(monkeypatch, tmp_path, 16)
    monkeypatch.setattr(cli, "download_model", lambda *a, **k: pytest.fail("no download"))
    monkeypatch.setattr(cli.llm, "local_models", lambda: [])
    monkeypatch.setenv("MENTAT_MODEL_ENSURE", "off")
    assert cli.ensure_defaults(Runner()) == 0
    monkeypatch.delenv("MENTAT_MODEL_ENSURE")
    monkeypatch.setattr(cli.offline, "is_on", lambda: True)
    assert cli.ensure_defaults(Runner()) == 0


def test_cli_sources_command(capsys):
    assert cli.main(["sources", "off", "hf"]) == 0
    out = capsys.readouterr().out
    assert "hf      off" in out and "docker  on" in out


# ---------- catalog ----------

def test_every_model_mentat_installs_is_in_the_catalog():
    cat = sources.catalog()
    used = {t.model for t in models.TIERS.values()} | {m for m, _ in models.VISION.values()} | {reviewer.PREFERRED[0]}
    for m in used:
        assert m in cat, f"{m} has no entry in model_sources.json"
        assert cat[m].get("docker"), f"{m} has no Docker Hub copy"


def test_catalog_entries_are_well_formed():
    for name, e in sources.catalog().items():
        assert e.get("docker") or e.get("hf") or e.get("ollama", True), name
        if e.get("docker"):
            repo, tag, _ = dockerhub.parse_ref(e["docker"])
            assert "/" in repo and tag, name
            assert e.get("modelfile"), f"{name}: a Docker copy needs Ollama's renderer"
        if e.get("hf"):
            assert e["hf"].startswith("hf.co/") and ":" in e["hf"], name
        if e.get("modelfile"):
            assert "RENDERER" in dockerhub.modelfile_text(e["modelfile"]) or "TEMPLATE" in dockerhub.modelfile_text(e["modelfile"])


# ---------- Docker Hub ----------

def test_parse_ref():
    assert dockerhub.parse_ref("ai/qwen3:8b@sha256:ab") == ("ai/qwen3", "8b", "sha256:ab")
    assert dockerhub.parse_ref("ai/qwen3") == ("ai/qwen3", "latest", "")


def test_gguf_layers_weights_then_projector():
    def layer(path, digest):
        return {"mediaType": "application/vnd.cncf.model.weight.v1.raw", "digest": digest, "size": 1,
                "annotations": {"org.cncf.model.filepath": path}}
    man = {"layers": [layer("mmproj-F16.gguf", "sha256:pp"), layer("m-Q4_K_M.gguf", "sha256:ww"),
                      {"mediaType": "application/vnd.docker.ai.license", "digest": "sha256:ll", "size": 1}]}
    assert [l["digest"] for l in dockerhub.gguf_layers(man)] == ["sha256:ww", "sha256:pp"]
    assert dockerhub.gguf_layer(man)["digest"] == "sha256:ww"
    with pytest.raises(RuntimeError):
        dockerhub.gguf_layers({"layers": []})


@pytest.mark.parametrize("family", ["qwen3", "qwen3-coder", "gemma4", "qwen3.5", "nemotron-3-nano", "ornith", "qwen3.8"])
def test_modelfiles_ship_with_package(family):
    text = dockerhub.modelfile_text(family)
    assert ("TEMPLATE" in text) or ("RENDERER" in text and "PARSER" in text)


def test_token_uses_credentials_when_set(monkeypatch):
    seen = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"token": "t"}'

    def urlopen(req, timeout=0):
        seen.update(req.headers)
        return Resp()
    monkeypatch.setattr(dockerhub.urllib.request, "urlopen", urlopen)
    monkeypatch.setenv("DOCKERHUB_USERNAME", "u")
    monkeypatch.setenv("DOCKERHUB_TOKEN", "s")
    assert TOKEN("ai/x") == "t" and seen["Authorization"].startswith("Basic ")


def test_modelfiles_dir_has_no_orphans():
    used = {e["modelfile"] for e in sources.catalog().values() if e.get("modelfile")}
    shipped = {p.name.removesuffix(".Modelfile") for p in (Path(dockerhub.__file__).parent / "modelfiles").iterdir()}
    assert shipped == used


def test_env_typo_is_an_error(monkeypatch):
    monkeypatch.setenv("MENTAT_MODEL_SOURCES", "dokcer,ollama")
    with pytest.raises(ValueError, match="dokcer"):
        sources.enabled()


def test_manifest_digest_is_hash_of_bytes(monkeypatch):
    import hashlib
    raw = b'{"layers": []}'

    class Resp:
        headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return raw
    monkeypatch.setattr(dockerhub, "_get", lambda *a, **k: Resp())
    assert dockerhub.manifest("ai/x", "1b", "t")[1] == "sha256:" + hashlib.sha256(raw).hexdigest()


def test_availability_strict_ignores_pending_rehost():
    import importlib.util
    spec = importlib.util.spec_from_file_location("ms", Path(__file__).parent.parent / "scripts" / "model_sources.py")
    ms = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ms)
    ok = {"ok": True, "tag": "ai/x:1b", "gb": 1.0}
    rows = {"a": {"uses": "", "docker": {"ok": False, "why": "re-host pending", "pending": True}, "ollama": ok, "hf": ok},
            "b": {"uses": "", "docker": {**ok, "drift": "moved"}, "ollama": ok, "hf": ok},
            "c": {"uses": "", "docker": {"ok": False, "why": "HTTP 401"}, "ollama": ok, "hf": ok}}
    bad = ms.problems(rows)
    assert len(bad) == 2 and bad[0].startswith("b:") and bad[1].startswith("c:")
    assert "re-host pending" in ms.markdown(rows)


def test_settings_page_lists_the_same_sources():
    """The Settings row (vscode-extension/settings/panel.js) and sources.py share one store and one order."""
    import re
    js = (Path(__file__).parent.parent / "vscode-extension" / "settings" / "panel.js").read_text()
    block = js[js.index("const MODEL_SOURCES = ["):js.index("];", js.index("const MODEL_SOURCES = ["))]
    assert re.findall(r'value: "([a-z]+)"', block) == list(sources.SOURCES)
    assert '".config", "mentat", "sources.json"' in js and sources.CONFIG.name == "sources.json"
