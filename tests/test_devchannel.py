"""Dev channel (`mentat try`): repacked vsix, VS Code profile registration, dev CLI settings."""

import json
import zipfile
from pathlib import Path

import pytest

from mentat import devchannel, vscode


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


def test_running_vscode_creates_profile_from_an_empty_window(tmp_path, monkeypatch):
    # A folder already open in prod only focuses that window and never makes the profile (the
    # "Profile 'mentat dev' not found" bug), so the profile window must open with no folder.
    user = tmp_path / "User"
    opened = []
    monkeypatch.setattr(vscode, "vscode_running", lambda os_name: True)
    monkeypatch.setattr(devchannel, "open_window", lambda code, folder=None: (opened.append(folder), devchannel.add_profile(user)))
    assert devchannel.ensure_profile("code", user, "linux") is True
    assert opened == [None]
    assert devchannel.profile_exists(user)
    assert devchannel.ensure_profile("code", user, "linux") is False  # already there: no new window
    assert opened == [None]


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
