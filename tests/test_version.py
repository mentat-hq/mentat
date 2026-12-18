"""mentat has one version: package.json is the source, the Python side copies it (build_vsix.py --bump)."""
import importlib.util
import json
from pathlib import Path

import mentat
from mentat import version as version_mod

ROOT = Path(__file__).resolve().parent.parent


def _build_vsix():
    spec = importlib.util.spec_from_file_location("build_vsix", ROOT / "scripts" / "build_vsix.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_one_version_everywhere():
    ext = json.loads((ROOT / "vscode-extension" / "package.json").read_text())["version"]
    copies = _build_vsix().version_copies()
    assert set(copies) == {"pyproject.toml", "src/mentat/__init__.py", "uv.lock"}
    off = {f: v for f, v in copies.items() if v != ext}
    assert not off, f"versions differ from package.json {ext}: {off}; run `python3 scripts/build_vsix.py --sync`"
    assert mentat.__version__ == ext


def test_sync_rewrites_only_the_version(tmp_path, monkeypatch):
    mod = _build_vsix()
    files = {"pyproject.toml": '[project]\nname = "mentat"\nversion = "0.1.0"\n',
             "__init__.py": '"""x"""\n\n__version__ = "0.1.0"\n',
             "uv.lock": 'version = 1\n\n[[package]]\nname = "mentat"\nversion = "0.1.0"\nsource = { editable = "." }\n'}
    for name, text in files.items():
        (tmp_path / name).write_text(text)
    monkeypatch.setattr(mod, "VERSION_COPIES", [(tmp_path / n, pat) for n, (_, pat) in zip(files, mod.VERSION_COPIES)])
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    assert mod.sync_versions("0.2.7") == "0.2.7"
    for name, text in files.items():
        assert (tmp_path / name).read_text() == text.replace('version = "0.1.0"', 'version = "0.2.7"').replace(
            '__version__ = "0.1.0"', '__version__ = "0.2.7"')
    assert (tmp_path / "uv.lock").read_text().startswith("version = 1\n")


def test_model_is_told_its_version(monkeypatch):
    monkeypatch.delenv("MENTAT_EXT_VERSION", raising=False)
    note = version_mod.version_note()
    assert f"mentat {mentat.__version__}" in note and "share this one version" in note
    monkeypatch.setenv("MENTAT_EXT_VERSION", mentat.__version__)
    assert "share this one version" in version_mod.version_note()
    monkeypatch.setenv("MENTAT_EXT_VERSION", "9.9.9")
    note = version_mod.version_note()
    assert "9.9.9" in note and mentat.__version__ in note and "Update mentat" in note
    assert version_mod.versions() == {"version": mentat.__version__, "ext_version": "9.9.9"}


def test_version_in_worker_and_orchestrator_prompts(tmp_path, monkeypatch):
    import io
    from mentat import agent
    from mentat.orchestrator import ORCHESTRATOR_SYSTEM
    monkeypatch.delenv("MENTAT_EXT_VERSION", raising=False)
    a = agent.Agent(tmp_path, "m", ui=agent.JsonUI(out=io.StringIO()), enable_mcp=False)
    assert f"You are mentat {mentat.__version__}" in a.messages[0]["content"]
    assert "{version_note}" in ORCHESTRATOR_SYSTEM
