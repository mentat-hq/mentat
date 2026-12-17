"""Dev channel (`mentat try`): repacked vsix, VS Code profile registration, dev CLI settings."""

import json
import zipfile
from pathlib import Path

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
