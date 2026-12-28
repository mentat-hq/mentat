"""`mentat update --back` works when the rest of mentat is broken, with a real wheel and the real uv."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from mentat import release, start


def test_every_other_command_only_passes_on(monkeypatch):
    monkeypatch.setitem(sys.modules, "mentat.cli", None)  # broken
    for words in ([], ["update"], ["update", "--back", "--dry-run"], ["doctor"]):
        monkeypatch.setattr(sys, "argv", ["mentat", *words])
        with pytest.raises(ImportError):
            start.main()


@pytest.fixture
def broken(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "mentat.cli", None)
    monkeypatch.setattr(sys, "argv", ["mentat", "update", "--back"])
    monkeypatch.setattr("mentat.__version__", "0.2.10")
    monkeypatch.setattr(release, "OLDEST", "0.2.8")
    monkeypatch.setenv("MENTAT_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("HOME", str(tmp_path))
    put = []
    monkeypatch.setattr(release, "published", lambda version, sha256: "a" * 64)
    monkeypatch.setattr(release, "put", lambda *a: put.append(a))
    monkeypatch.setattr(release, "settle", lambda was: 0 if was == "0.2.10" else 1)
    return put


def test_back_from_a_mentat_whose_commands_are_broken(broken, capsys):
    assert start.main() == 1 and not broken and "doesn't know of a version before it" in capsys.readouterr().out
    release.replaced("0.2.9", "0.2.10")
    assert start.main() == 0 and broken == [("0.2.9", "a" * 64, "0.2.10")]


def test_back_asks_nobody_in_offline_mode(broken, tmp_path, capsys):
    release.replaced("0.2.9", "0.2.10")
    (tmp_path / ".config/mentat").mkdir(parents=True)
    (tmp_path / ".config/mentat/offline").touch()
    assert start.main() == 1 and not broken and "offline mode is on" in capsys.readouterr().out


def test_an_install_that_fails_is_said_without_a_traceback(broken, monkeypatch, capsys):
    release.replaced("0.2.9", "0.2.10")
    monkeypatch.setattr(release, "put", lambda *a: (_ for _ in ()).throw(RuntimeError("no internet")))
    assert start.main() == 1 and "[fail] no internet" in capsys.readouterr().out


UV = shutil.which("uv")
SAYS = "import sys\ndef main():\n    print('mentat {v}' if sys.argv[1:] == ['--version'] else ' '.join(sys.argv[1:]))\n"


def build(at: Path, version: str, files: dict[str, str]) -> Path:
    """A wheel by hand: no build tools, no internet."""
    name = at / f"mentat-{version}-py3-none-any.whl"
    info = f"mentat-{version}.dist-info"
    with zipfile.ZipFile(name, "w") as z:
        for file, text in {**files, f"{info}/METADATA": f"Metadata-Version: 2.1\nName: mentat\nVersion: {version}\n",
                           f"{info}/WHEEL": "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
                           f"{info}/entry_points.txt": "[console_scripts]\nmentat = mentat.start:main\n"}.items():
            z.writestr(file, text)
        z.writestr(f"{info}/RECORD", "".join(f"{n},,\n" for n in [*z.namelist(), f"{info}/RECORD"]))
    return name


@pytest.mark.skipif(not UV or not sys.platform.startswith("linux"), reason="needs uv")
def test_the_real_way_back(tmp_path):
    source, home, folder = Path(start.__file__).parent, tmp_path / "home", tmp_path / "home/.cache/mentat/release"
    folder.mkdir(parents=True)
    own = {f"mentat/{n}.py": (source / f"{n}.py").read_text() for n in ("start", "release", "version")}
    build(folder, "0.2.2000", {"mentat/__init__.py": "", "mentat/start.py": SAYS.format(v="0.2.2000")})
    new = build(tmp_path, "0.2.2001", {**own, "mentat/__init__.py": "__version__ = '0.2.2001'\n", "mentat/cli.py": "raise ValueError('broken')\n"})
    env = {"HOME": str(home), "PATH": f"{home}/.local/bin:{Path(UV).parent}:/usr/bin:/bin", "UV_TOOL_DIR": f"{home}/tools", "UV_TOOL_BIN_DIR": f"{home}/.local/bin",
           "UV_PYTHON": sys.executable, "UV_PYTHON_DOWNLOADS": "never", "UV_OFFLINE": "1"}
    run = lambda *cmd: subprocess.run(cmd, env=env, capture_output=True, text=True, cwd=tmp_path)
    assert (did := run(UV, "tool", "install", str(new))).returncode == 0, did.stderr
    (folder / "before.json").write_text(json.dumps({"now": "0.2.2001", "back": "0.2.2000", "sha256": hashlib.sha256((folder / "mentat-0.2.2000-py3-none-any.whl").read_bytes()).hexdigest()}))
    assert "ValueError: broken" in run("mentat", "--version").stderr
    did = run("mentat", "update", "--back")
    assert did.returncode == 0 and "This mentat is broken (ValueError: broken)" in did.stdout and "update --ext-only" in did.stdout, did.stdout + did.stderr
    assert run("mentat", "--version").stdout == "mentat 0.2.2000\n"
    assert json.loads((folder / "before.json").read_text()) == {"left": "0.2.2001"}
    assert sorted(os.listdir(folder)) == ["before.json", "lock", "mentat-0.2.2000-py3-none-any.whl"]
