"""Dev channel (`mentat try`): repacked vsix, VS Code profile registration, dev CLI settings."""

import json
import threading
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from mentat import cli, demo, devchannel, hardware, offline, system, vscode, vsix


@pytest.fixture(autouse=True)
def _online_with_tmp_dev_dir(tmp_path_factory, monkeypatch):
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setattr(offline, "is_on", lambda: False)
    monkeypatch.setattr(devchannel, "dev_dir", lambda: home / "dev")
    # never the real machine: with an NVIDIA GPU, detect() runs nvidia-smi through the subprocess.run the tests fake
    monkeypatch.setattr(cli, "detect", lambda: system.Machine("linux", None, None, 32.0))
    monkeypatch.setattr(hardware, "detect_gpu", lambda: (None, None))


def test_repack_vsix_gives_dev_identity_and_channel(tmp_path):
    out = devchannel.repack_vsix(vscode.bundled_vsix(), tmp_path / "dev.vsix",
                                 {"channel": "dev", "label": "PR 7", "cli": "/x/mentat"})
    with zipfile.ZipFile(out) as zf:
        pkg = json.loads(zf.read("extension/package.json"))
        manifest = zf.read("extension.vsixmanifest").decode()
        channel = json.loads(zf.read("extension/channel.json"))
        assert zf.read("extension/extension.js") == (Path(vscode.__file__).parents[2] / "vscode-extension/extension.js").read_bytes()
    assert pkg["name"] == devchannel.DEV_NAME and pkg["displayName"] == "mentat dev"
    assert f'Id="{devchannel.DEV_NAME}"' in manifest and 'Id="mentat-agent"' not in manifest
    assert channel["label"] == "PR 7"


def test_profile_registration_and_cli_setting(tmp_path):
    user = tmp_path / "User"
    assert not devchannel.profile_exists(user)
    devchannel.add_profile(user)
    devchannel.add_profile(user)  # idempotent
    data = json.loads((user / "globalStorage/storage.json").read_text())
    assert [p["name"] for p in data["userDataProfiles"]] == [devchannel.PROFILE]
    devchannel.set_profile_cli(user, Path("/dev/venv/bin/mentat"))
    s = json.loads((user / "profiles/mentat-dev/settings.json").read_text())
    assert s["mentat.command"] == "/dev/venv/bin/mentat"
    assert s["telemetry.telemetryLevel"] == "off"
    assert not (user / "settings.json").exists()  # prod settings untouched


def test_extension_reads_channel_and_uses_prod_cli_for_try():
    js = (Path(vscode.__file__).parents[2] / "vscode-extension/extension.js").read_text()
    assert 'path.join(__dirname, "channel.json")' in js
    assert 'cp.execFile(prodMentat(), ["try"' in js


def test_running_vscode_creates_profile_from_a_demo_window(tmp_path, monkeypatch):
    # A folder already open in prod only focuses that window and never makes the profile (the
    # "Profile 'mentat dev' not found" bug), so the profile window opens on the demo project.
    user = tmp_path / "User"
    opened = []
    monkeypatch.setattr(vscode, "vscode_running", lambda os_name: True)
    monkeypatch.setattr(devchannel, "open_window", lambda code, folder=None: (opened.append(folder), devchannel.add_profile(user)))
    assert devchannel.ensure_profile("code", user, "linux") is True
    folder = devchannel.dev_dir().parent / "mentat-dev-demo"
    assert opened == [str(folder)] and folder.name != demo.DEFAULT_PATH.name and (folder / "cart.py").is_file()
    assert "demo --reset" not in (folder / "TRY.md").read_text(encoding="utf-8")  # that resets ~/mentat-demo
    assert devchannel.profile_exists(user)
    assert devchannel.ensure_profile("code", user, "linux") is False  # already there: no new window
    assert len(opened) == 1


@pytest.mark.parametrize("arg, folder", [([], None), (["--open"], "demo"), (["--open", "/work/x"], "/work/x")])
def test_install_opens_the_demo_folder_or_the_given_one(tmp_path, monkeypatch, arg, folder):
    user, opened, seen = tmp_path / "User", [], []
    own = devchannel.dev_dir().parent / "mentat-dev-demo"
    own.mkdir()
    (own / "cart.py").write_text("mine")  # the user's own work is never overwritten
    monkeypatch.setattr(devchannel, "resolve", lambda ref: {"pr": 7, "title": "T", "sha": "abc"})
    monkeypatch.setattr(devchannel, "install_cli", lambda sha, log: tmp_path / "venv")
    monkeypatch.setattr(devchannel, "bundled_vsix_in", lambda venv: vscode.bundled_vsix())
    monkeypatch.setattr(devchannel, "code_user_dir", lambda os_name: user)
    monkeypatch.setattr(vscode, "find_code", lambda os_name: "code")
    monkeypatch.setattr(vscode, "vscode_running", lambda os_name: True)
    monkeypatch.setattr(devchannel, "open_window", lambda code, folder=None: (
        opened.append(folder), seen.append(devchannel.load_state().get("sha")), devchannel.add_profile(user)))
    monkeypatch.setattr(devchannel.subprocess, "run", lambda *a, **k: None)
    assert cli.main(["try", "7", *arg, "--json"]) == 0
    first = str(own)  # the window that makes the profile
    assert opened == [first] + ([first if folder == "demo" else folder] if folder else [])
    assert (own / "cart.py").read_text() == "mine"
    opened.clear()
    assert cli.main(["try", "7", *arg, "--json"]) == 0  # profile already there: only the asked-for window
    assert opened == ([first if folder == "demo" else folder] if folder else [])
    assert not opened or seen[-1] == "abc"  # state.json is written first: an open dev window reloads from it


@pytest.mark.parametrize("enabled, on", [(0, True), (1, False)])
def test_offline_is_seen_without_root(tmp_path, monkeypatch, enabled, on):
    monkeypatch.undo()  # the real is_on, not the fixture's
    monkeypatch.setattr(offline, "FLAG", tmp_path / "offline")
    monkeypatch.setattr(offline.subprocess, "run", lambda cmd, **k: SimpleNamespace(  # sudo wants a password
        returncode=enabled if cmd[0] == "systemctl" else 1, stderr="", stdout=""))
    assert offline.is_on() is on


def test_offline_mode_makes_no_call(monkeypatch, capsys):
    def boom(*a, **k):
        raise AssertionError("network or process call while offline")
    monkeypatch.setattr(offline, "is_on", lambda: True)
    monkeypatch.setattr(devchannel, "_api", boom)
    monkeypatch.setattr(devchannel.subprocess, "run", boom)
    monkeypatch.setattr(devchannel.subprocess, "Popen", boom)
    monkeypatch.setattr(devchannel.urllib.request, "urlopen", boom)
    for argv in (["try", "--list", "--json"], ["try", "7", "--json"], ["try", "main", "--open", "--json"]):
        assert cli.main(argv) == 1
        out = json.loads(capsys.readouterr().out)
        assert out == {"error": "offline mode is on; run 'mentat offline off' first", "offline": True}
    monkeypatch.setattr(cli.sys, "prefix", str(devchannel.dev_dir() / "abc" / "venv"))  # Update in the dev window
    assert cli.main(["update"]) == 1
    assert "offline mode is on" in capsys.readouterr().out
    assert cli.main(["try", "--status", "--json"]) == 0


def test_profile_that_never_appears_gives_a_clear_error(tmp_path, monkeypatch):
    import pytest
    monkeypatch.setattr(vscode, "vscode_running", lambda os_name: True)
    monkeypatch.setattr(devchannel, "open_window", lambda code, folder=None: None)
    with pytest.raises(RuntimeError, match="did not create the profile"):
        devchannel.ensure_profile("code", tmp_path / "User", "linux", wait_s=0.5)


def test_closed_vscode_registers_profile_directly(tmp_path, monkeypatch):
    monkeypatch.setattr(vscode, "vscode_running", lambda os_name: False)
    monkeypatch.setattr(devchannel, "open_window", lambda code, folder=None: (_ for _ in ()).throw(AssertionError("no window")))
    assert devchannel.ensure_profile("code", tmp_path / "User", "linux") is False
    assert devchannel.profile_exists(tmp_path / "User")


def _fake_api(pulls, single=None, ci="pass"):
    def api(path):
        if path.startswith(f"repos/{devchannel.REPO}/pulls?"):
            return pulls
        if "/check-runs" in path:
            return {"check_runs": [{"status": "completed", "conclusion": "success" if ci == "pass" else "failure", "started_at": "x"}]}
        if "/pulls/" in path:
            return single
        raise AssertionError(path)
    return api


PULL = {"number": 7, "title": "T", "head": {"sha": "abc", "ref": "claude/t"}, "draft": False, "updated_at": "2026-12-19T10:00:00Z"}


def test_list_prs_gives_branch_update_time_and_ci(monkeypatch):
    monkeypatch.setattr(devchannel, "_api", _fake_api([PULL]))
    assert devchannel.list_prs() == [{"number": 7, "title": "T", "sha": "abc", "branch": "claude/t", "draft": False,
                                      "updated": "2026-12-19T10:00:00Z", "ci": "pass"}]


def test_merged_or_closed_pr_is_refused_at_install(monkeypatch):
    monkeypatch.setattr(devchannel, "_api", _fake_api([], {**PULL, "state": "closed", "merged_at": "2026-12-19"}))
    with pytest.raises(RuntimeError, match="PR 7 is merged"):
        devchannel.resolve("7")
    monkeypatch.setattr(devchannel, "_api", _fake_api([], {**PULL, "state": "closed", "merged_at": None}))
    with pytest.raises(RuntimeError, match="PR 7 is closed"):
        devchannel.resolve("7")


def test_current_pr_reports_merged_and_new_commits(monkeypatch):
    monkeypatch.setattr(devchannel, "load_state", lambda: {"label": "PR 7", "pr": 7, "sha": "old"})
    monkeypatch.setattr(devchannel, "_api", _fake_api([], {**PULL, "state": "closed", "merged_at": "x"}))
    assert devchannel.current_with_status([])["status"] == "merged"
    cur = devchannel.current_with_status([{"number": 7, "sha": "new"}])
    assert (cur["status"], cur["head"], cur["sha"]) == ("open", "new", "old")
    monkeypatch.setattr(devchannel, "load_state", lambda: {"label": "main"})
    assert devchannel.current_with_status([]) == {"label": "main"}


def test_vsix_build_is_atomic_under_concurrent_readers(tmp_path):
    ext_dir = Path(vscode.__file__).parents[2] / "vscode-extension"
    out = tmp_path / "mentat-agent.vsix"
    vsix.build(ext_dir, out, "0.1.0")

    errors: list[BaseException] = []
    barrier = threading.Barrier(8)

    def writer():
        try:
            barrier.wait(timeout=10)
            for i in range(20):
                vsix.build(ext_dir, out, f"0.1.{i}")
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    def reader():
        try:
            barrier.wait(timeout=10)
            for _ in range(20):
                with zipfile.ZipFile(out) as zf:
                    assert zf.testzip() is None
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=writer) for _ in range(4)] + [
        threading.Thread(target=reader) for _ in range(4)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
        assert not t.is_alive()

    assert errors == []
    assert [p.name for p in tmp_path.iterdir()] == ["mentat-agent.vsix"]
