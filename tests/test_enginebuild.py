"""Installing the pinned llama.cpp build (src/mentat/enginebuild.py)."""
import hashlib
import io
import sys
import tarfile

import pytest

from mentat import cli, engine, enginebuild, offline


def _tar(**files) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for name, text in files.items():
            info = tarfile.TarInfo(name.replace("__", "/").replace("_", "-"))
            info.size, info.mode = len(text), 0o755
            tar.addfile(info, io.BytesIO(text.encode()))
    return out.getvalue()


@pytest.fixture
def release(tmp_path, monkeypatch):
    """A two-archive CUDA release; `set(text, sha)` changes the server script in it."""
    monkeypatch.setattr(engine, "DIR", tmp_path / "engine")
    monkeypatch.setattr(offline, "is_on", lambda: False)
    monkeypatch.setattr(enginebuild, "kind", lambda: "cuda")
    blobs = {}

    def put(text, bad_sha=False):
        blobs.update(a=_tar(top__llama_server=text, top__lib=""), b=_tar(cudart__libcuda=""))
        monkeypatch.setitem(enginebuild.ARCHIVES, "cuda", [
            (n, "0" * 64 if bad_sha else hashlib.sha256(b).hexdigest(), len(b)) for n, b in blobs.items()])
    monkeypatch.setattr(enginebuild.urllib.request, "urlopen",
                        lambda url, timeout, context: io.BytesIO(blobs[url.rsplit("/", 1)[1]]))
    return put


OK = "#!/bin/sh\necho '  CUDA0: some card'\n"


@pytest.mark.skipif(sys.platform != "linux", reason="Linux builds")
def test_install_once_and_replace_a_broken_one(release, tmp_path, capsys):
    release(OK)
    assert cli.main(["engine", "install"]) == 0 and "installed (cuda)" in capsys.readouterr().out
    server = tmp_path / "engine" / "llama.cpp" / enginebuild.BUILD / "llama-server"
    assert engine.binary() == str(server) and (server.parent / "libcuda").exists()
    assert "already" in engine.install()
    server.write_text("#!/bin/sh\nexit 1\n")
    assert "installed" in engine.install() and server.read_text() == OK
    assert [p.name for p in server.parent.parent.iterdir()] == [enginebuild.BUILD]  # no leftovers


@pytest.mark.skipif(sys.platform != "linux", reason="Linux builds")
def test_a_bad_download_or_build_changes_nothing(release, tmp_path):
    for text, bad_sha, why in ((OK, True, "checksum"), ("#!/bin/sh\necho 'loaded CUDA backend' >&2\n", False, "GPU"),
                               ("#!/bin/sh\necho 'libssl.so.3: not found' >&2; exit 127\n", False, "libssl")):
        release(text, bad_sha)
        with pytest.raises(RuntimeError, match=why):
            engine.install()
        assert not list((tmp_path / "engine" / "llama.cpp").iterdir())
        assert not list((tmp_path / "engine").glob(".new*"))


@pytest.mark.skipif(sys.platform != "linux", reason="Linux builds")
def test_kind_follows_the_card(monkeypatch):
    monkeypatch.setattr(enginebuild.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(enginebuild.system, "detect_gpu", lambda: ("RTX", 16.0))
    assert enginebuild.kind() == "cuda"
    monkeypatch.setattr(enginebuild.system, "detect_gpu", lambda: (None, None))
    monkeypatch.setattr(enginebuild.Path, "glob", lambda self, pat: [])
    assert enginebuild.kind() == "cpu"
    monkeypatch.setattr(enginebuild.platform, "machine", lambda: "aarch64")
    with pytest.raises(RuntimeError, match="x86-64"):
        enginebuild.kind()


@pytest.mark.skipif(sys.platform != "linux", reason="Linux builds")
def test_a_card_without_a_vulkan_driver_gets_the_cpu_build(release, monkeypatch):
    release(OK)
    for what in ("vulkan", "cpu"):
        monkeypatch.setitem(enginebuild.ARCHIVES, what, enginebuild.ARCHIVES["cuda"])
    monkeypatch.setattr(enginebuild, "kind", lambda: "vulkan")
    assert "installed (cpu)" in engine.install()


def test_the_pins_are_for_this_build():
    for archives in enginebuild.ARCHIVES.values():
        for name, sha, _ in archives:
            assert enginebuild.BUILD in name and len(sha) == 64


def test_system_libraries_are_installed_only_when_missing(monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(enginebuild, "sudo_prefix", lambda: ["sudo"])
    monkeypatch.setattr(enginebuild.shutil, "which", lambda name: name == "apt-get")
    run = type("R", (), {"run": lambda self, cmd, check=True, **said: ran.append(cmd)})()
    monkeypatch.setattr(enginebuild.ctypes, "CDLL", lambda name: None)
    enginebuild.system_libraries(run)
    assert ran == []

    def missing(name):
        raise OSError(name)
    monkeypatch.setattr(enginebuild.ctypes, "CDLL", missing)
    enginebuild.system_libraries(run)
    assert ran[1:] == [["sudo", "apt-get", "install", "-y", "libgomp1", "libstdc++6"]] and "update" in ran[0]
    assert cli._doctor_engine(None) == 1 and "sudo apt-get install libgomp1" in capsys.readouterr().out


def test_missing_libraries_stop_the_install_before_the_download(monkeypatch, tmp_path):
    monkeypatch.setattr(enginebuild, "missing_libraries", lambda: "llama.cpp needs libgomp.so.1")
    monkeypatch.setattr(enginebuild, "fetch", lambda *a: pytest.fail("downloaded"))
    with pytest.raises(RuntimeError, match="libgomp"):
        enginebuild.install(tmp_path / "e", "cpu")
