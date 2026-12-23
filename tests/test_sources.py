"""Model sources: Docker Hub first, then the Ollama library, then Hugging Face (src/mentat/sources.py)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mentat import cli, dockerhub, models, ollama, reviewer, sources
from mentat.system import Runner


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "CONFIG", tmp_path / "sources.json")
    monkeypatch.setattr(sources, "INSTALLED", tmp_path / "model-sources.json")
    monkeypatch.delenv("MENTAT_MODEL_SOURCES", raising=False)


def _fake(monkeypatch, *, up=("docker", "ollama", "hf"), docker_ok=True, pull_ok=True, tools_ok=True):
    """Every source reachable unless left out of `up`; records what each source was asked for."""
    log = []
    monkeypatch.setattr(sources, "_reachable", lambda s: s in up)
    monkeypatch.setattr(ollama, "has_model", lambda n: False)

    def docker_install(r, ref, family, name):
        log.append(("docker", ref, family, name))
        if not docker_ok:
            raise RuntimeError("checksum mismatch")
    monkeypatch.setattr(dockerhub, "install", docker_install)

    def pull(r, name, check=True):
        log.append(("pull", name))
        return pull_ok
    monkeypatch.setattr(ollama, "pull", pull)
    monkeypatch.setattr(dockerhub, "create", lambda r, name, text: log.append(("create", name, text.splitlines()[0])))
    monkeypatch.setattr(ollama, "tool_check", lambda m: (tools_ok, "calls tools correctly" if tools_ok else "no call"))
    return log


def _runner(log):
    r = Runner()
    r.run = lambda cmd, **kw: log.append(("run", *cmd))
    return r


def test_docker_is_tried_first():
    assert sources.enabled() == ["docker", "ollama", "hf"]
    c = sources.candidates("gemma4:12b")
    assert [x.source for x in c] == ["docker", "ollama", "hf"]
    assert c[0].ref.startswith("ai/gemma4:12b-q4_K_M@sha256:") and c[0].modelfile == "gemma4"


def test_docker_install_records_source(monkeypatch):
    log = _fake(monkeypatch)
    got = sources.install(_runner(log), "gemma4:12b", say=lambda s: None)
    assert got.source == "docker" and log[0][0] == "docker" and log[0][3] == "gemma4:12b"
    assert sources.installed_from("gemma4:12b")["source"] == "docker"


def test_falls_back_loudly_when_docker_fails(monkeypatch):
    log, said = _fake(monkeypatch, docker_ok=False), []
    got = sources.install(_runner(log), "gemma4:12b", say=said.append)
    assert got.source == "ollama" and ("pull", "gemma4:12b") in log
    assert any("falling back to ollama" in s for s in said)


def test_unreachable_docker_goes_to_ollama(monkeypatch):
    log = _fake(monkeypatch, up=("ollama", "hf"))
    assert sources.install(_runner(log), "qwen3:8b", say=lambda s: None).source == "ollama"
    assert not any(e[0] == "docker" for e in log)


def test_text_only_hf_copy_leaves_the_projector_out(monkeypatch, tmp_path):
    log = _fake(monkeypatch)
    weights, projector = tmp_path / "weights", tmp_path / "projector"
    weights.write_bytes(b"w" * 100)
    projector.write_bytes(b"p" * 10)
    monkeypatch.setattr(ollama, "api", lambda *a, **k: {"modelfile": f"# made by ollama\nFROM {projector}\nFROM {weights}\n"})
    assert sources.install(_runner(log), "qwen3.8:27b-q3", say=lambda s: None).source == "hf"
    assert ("create", "qwen3.8:27b-q3", f"FROM {weights}") in log


def test_text_only_never_falls_back_to_the_copy_with_vision(monkeypatch):
    log = _fake(monkeypatch)
    monkeypatch.setattr(ollama, "api", lambda *a, **k: {"modelfile": ""})
    assert sources.install(_runner(log), "qwen3.8:27b-q3", say=lambda s: None) is None
    assert not any(e[0] == "create" for e in log)


def test_failed_tool_check_removes_and_moves_on(monkeypatch):
    log, said = _fake(monkeypatch, tools_ok=False), []
    assert sources.install(_runner(log), "qwen3:8b", say=said.append) is None
    assert ("run", "ollama", "rm", "qwen3:8b") in log
    assert sum("tool-call check" in s for s in said) == 3


def test_hf_installs_under_the_ollama_name_with_renderer(monkeypatch):
    log = _fake(monkeypatch, up=("hf",))
    got = sources.install(_runner(log), "qwen3.5:9b", say=lambda s: None)
    assert got.source == "hf"
    assert ("create", "qwen3.5:9b", "FROM hf.co/unsloth/Qwen3.5-9B-GGUF:Q4_K_M") in log
    assert ("run", "ollama", "rm", "hf.co/unsloth/Qwen3.5-9B-GGUF:Q4_K_M") in log


def test_sources_can_be_turned_off(monkeypatch):
    assert sources.set_enabled("hf", False) == ["docker", "ollama"]
    assert json.loads(sources.CONFIG.read_text()) == {"off": ["hf"]}
    sources.set_enabled("docker", False)
    with pytest.raises(ValueError):
        sources.set_enabled("ollama", False)  # one must stay on
    assert sources.set_enabled("docker", True) == ["docker", "ollama"]
    log = _fake(monkeypatch, up=("hf",))
    assert sources.install(_runner(log), "qwen3:8b", say=lambda s: None) is None  # hf is off


def test_env_overrides_order(monkeypatch):
    monkeypatch.setenv("MENTAT_MODEL_SOURCES", "ollama,docker")
    assert [c.source for c in sources.candidates("qwen3:8b")] == ["ollama", "docker"]


def test_models_outside_the_catalog_skip_docker():
    assert [c.source for c in sources.candidates("phi4-mini:3.8b")] == ["ollama"]
    assert [c.source for c in sources.candidates("hf.co/x/y:Q4_K_M")] == ["hf"]


def test_not_in_ollama_library():
    assert [c.source for c in sources.candidates("nemotron-nano-9b-v2")] == ["docker", "hf"]


def test_only_forces_one_source(monkeypatch):
    log = _fake(monkeypatch)
    assert sources.install(_runner(log), "qwen3:8b", only="hf", say=lambda s: None).source == "hf"


def test_dry_run_prints_without_network(monkeypatch):
    monkeypatch.setattr(sources, "_reachable", lambda s: pytest.fail("no network in a dry run"))
    assert sources.install(Runner(dry_run=True), "qwen3:8b", say=lambda s: None).source == "docker"


def test_cli_download_model_uses_resolver(monkeypatch):
    log = _fake(monkeypatch, up=("ollama",))
    monkeypatch.setattr(Runner, "run", lambda self, cmd, **kw: log.append(("run", *cmd)))
    assert cli.download_model(Runner(), "qwen3:8b") == "qwen3:8b"
    assert cli.download_model(Runner(), "qwen3:8b", "docker") is None


# ---------- default models install without asking (#437) ----------

def _machine(monkeypatch, tmp_path, vram):
    from mentat.system import Machine
    monkeypatch.setattr(cli, "detect", lambda: Machine("linux", "GPU", vram, 32))
    monkeypatch.delenv("MENTAT_MODEL_ENSURE", raising=False)
    monkeypatch.setattr(cli.offline, "is_on", lambda: False)
    monkeypatch.setattr(cli.ollama, "running", lambda: True)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)  # the install lock
    monkeypatch.setattr(cli.vscode, "user_settings_path", lambda os_name: tmp_path / "none.json")


def test_default_models_follow_the_tier_and_the_panel_settings(monkeypatch, tmp_path):
    _machine(monkeypatch, tmp_path, 16)
    assert cli.default_models() == ["gemma4:12b", reviewer.PREFERRED[0]]
    assert cli.default_models(model="gemma4:12b")[0] == "gemma4:12b"
    assert cli.models_in_use(model="qwen3.5:9b")[0] == "qwen3.5:9b"
    assert cli.default_models(reviewer_setting="off") == ["gemma4:12b"]
    assert cli.default_models(reviewer_setting="gemma4:12b") == ["gemma4:12b"]
    _machine(monkeypatch, tmp_path, 8)
    assert cli.default_models() == ["qwen3:8b"]  # no reviewer under 12 GB, as in setup


def test_only_mentats_own_defaults_install_without_asking(monkeypatch, tmp_path):
    _machine(monkeypatch, tmp_path, 16)
    # a huge model or a typo in Settings never downloads silently: it goes through `mentat use` (asks)
    assert cli.default_models(model="llama3.1:405b", reviewer_setting="off") == []
    assert cli.default_models(model="gemma4:12b", reviewer_setting="qwen3:4bb") == ["gemma4:12b"]
    # another tier's model is not this machine's default: a 30B model on a small machine asks first
    _machine(monkeypatch, tmp_path, 8)
    big = cli.TIERS["large"].model
    assert cli.default_models(model=big, reviewer_setting="off") == []
    assert cli.default_models(model=cli.VISION["small"][0], reviewer_setting="off") == [cli.VISION["small"][0]]


def test_a_missing_model_that_is_not_a_default_is_asked_about_not_downloaded(monkeypatch, tmp_path, capsys):
    _machine(monkeypatch, tmp_path, 16)
    monkeypatch.setattr(cli.ollama, "local_models", lambda: [])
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
    monkeypatch.setattr(cli.ollama, "local_models", lambda: ["gemma4:12b", reviewer.PREFERRED[0], "x:1"])
    monkeypatch.setattr(cli, "download_model", lambda *a, **k: pytest.fail("nothing to download"))
    monkeypatch.setattr(sources, "_reachable", lambda s: pytest.fail("no network when all defaults are present"))
    assert cli.ensure_defaults(Runner()) == 0


def test_ensure_installs_only_missing_defaults_without_asking(monkeypatch, tmp_path, capsys):
    _machine(monkeypatch, tmp_path, 16)
    monkeypatch.setattr(cli.ollama, "local_models", lambda: ["gemma4:12b"])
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
    monkeypatch.setattr(cli.ollama, "local_models", lambda: ["gemma4:12b", "qwen3.5:9b"])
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
    monkeypatch.setattr(cli.ollama, "local_models", lambda: [])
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
def test_modelfiles_ship_with_package(family, tmp_path):
    text = dockerhub.modelfile(family, tmp_path / "my dir" / "m.gguf", tmp_path / "p.gguf")
    assert text.startswith("FROM ./m.gguf\nFROM ./p.gguf\n")  # beside the Modelfile: no paths to quote
    assert ("TEMPLATE" in text) or ("RENDERER" in text and "PARSER" in text)


def test_pinned_digest_mismatch_refuses(monkeypatch, tmp_path):
    monkeypatch.setattr(dockerhub, "token", lambda repo: "t")
    monkeypatch.setattr(dockerhub, "manifest", lambda repo, ref, tok: ({"layers": []}, "sha256:other"))
    with pytest.raises(RuntimeError, match="not the pinned"):
        dockerhub.install(Runner(), "ai/x:1b@sha256:pinned", "qwen3", "x:1b")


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
    assert dockerhub.token("ai/x") == "t" and seen["Authorization"].startswith("Basic ")


def test_main_reports_source(monkeypatch, capsys):
    log = _fake(monkeypatch, up=("ollama",))
    monkeypatch.setattr(Runner, "run", lambda self, cmd, **kw: log.append(("run", *cmd)))
    assert sources.main(["install", "qwen3:8b"]) == 0
    assert "source=ollama" in capsys.readouterr().out
    assert sources.main(["install", "qwen3:8b", "--only", "docker"]) == 1


def test_modelfiles_dir_has_no_orphans():
    used = {e["modelfile"] for e in sources.catalog().values() if e.get("modelfile")}
    shipped = {p.name.removesuffix(".Modelfile") for p in (Path(dockerhub.__file__).parent / "modelfiles").iterdir()}
    assert shipped == used


def test_tool_check_that_cannot_run_keeps_the_model(monkeypatch):
    log, said = _fake(monkeypatch), []
    monkeypatch.setattr(ollama, "tool_check", lambda m: (False, "request failed: timed out"))
    assert sources.install(_runner(log), "qwen3:8b", say=said.append).source == "docker"
    assert not any(e[:3] == ("run", "ollama", "rm") for e in log) and any("unchecked" in s for s in said)


def test_lost_projector_falls_back(monkeypatch):
    log = _fake(monkeypatch)
    monkeypatch.setattr(dockerhub, "install", lambda r, ref, family, name: True)  # came with a projector
    monkeypatch.setattr(sources, "_has_vision", lambda m: False)
    assert sources.install(_runner(log), "gemma4:12b", say=lambda s: None).source == "ollama"
    assert ("run", "ollama", "rm", "gemma4:12b") in log


def test_hf_copy_removed_even_if_create_fails(monkeypatch):
    log = _fake(monkeypatch, up=("hf",))

    def boom(r, name, text):
        raise RuntimeError("bad renderer")
    monkeypatch.setattr(dockerhub, "create", boom)
    assert sources.install(_runner(log), "qwen3:8b", say=lambda s: None) is None
    assert ("run", "ollama", "rm", "hf.co/Qwen/Qwen3-8B-GGUF:Q4_K_M") in log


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
